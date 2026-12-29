"""Publication search: honest labels, caching, failures and access rules."""

import asyncio
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from app.analysis import readiness
from app.assistant import memory, tools
from app.core.config import settings
from app.database.session import Base
from app.models.user import User
from app.models.workspace import SourceCacheEntry
from app.research import openalex, patents
from app.services import source_cache
from app.services.source_cache import SourceError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from test_support import FakeModel, call, conversation, say, share, text, venture


def work(
    n, title, kind="article", source_type="journal", version="publishedVersion", **extra
):
    return {
        "id": f"https://openalex.org/W{n}",
        "doi": f"https://doi.org/10.1000/{n}",
        "title": title,
        "publication_year": 2023,
        "publication_date": "2023-05-01",
        "type": kind,
        "cited_by_count": 40 + n,
        "is_retracted": False,
        "authorships": [{"author": {"display_name": f"Author {i}"}} for i in range(6)],
        "primary_location": {
            "landing_page_url": f"https://doi.org/10.1000/{n}",
            "version": version,
            "source": {"display_name": "Journal of Tests", "type": source_type},
        },
        **extra,
    }


REPLY = {
    "meta": {"count": 1234},
    "results": [
        work(1, "Point-of-care tuberculosis diagnostics"),
        work(
            2,
            "A rapid test, preprint",
            kind="preprint",
            source_type="repository",
            version="submittedVersion",
        ),
        work(3, "Retracted study", is_retracted=True),
        work(4, "A conference result", kind="article", source_type="conference"),
    ],
}


def test_results_keep_identifiers_and_label_how_each_was_published(db_session, use_map):
    seen = use_map(openalex=REPLY)
    found = openalex.search(db_session, "point of care tuberculosis", from_year=2020)
    assert [p.title for p in found.publications] == [
        "Point-of-care tuberculosis diagnostics",
        "A rapid test, preprint",
        "A conference result",
    ]  # the retracted study is dropped
    journal, preprint, conference = found.publications
    assert (
        journal.kind == "journal publication"
        and "not checked here" in journal.peer_review_note
    )
    assert (
        preprint.kind == "preprint or repository copy"
        and "Not peer reviewed" in preprint.peer_review_note
    )
    assert conference.kind == "conference paper"
    assert journal.doi == "https://doi.org/10.1000/1" and journal.year == 2023
    assert journal.authors == [f"Author {i}" for i in range(5)]  # capped at five
    assert found.total_matches == 1234 and found.license_note.endswith("(CC0).")
    params = seen.of("openalex")[0]
    assert params["search"] == "point of care tuberculosis"
    assert (
        "is_retracted:false" in params["filter"]
        and "from_publication_date:2020-01-01" in params["filter"]
    )
    assert "api_key" not in params


def test_the_optional_key_is_sent_only_when_configured(
    db_session, use_map, monkeypatch
):
    seen = use_map(openalex=REPLY)
    monkeypatch.setattr(settings, "openalex_api_key", "free-key-123")
    openalex.search(db_session, "tuberculosis tests")
    assert seen.of("openalex")[0]["api_key"] == "free-key-123"
    saved = str(db_session.scalars(select(SourceCacheEntry)).one().payload)
    assert "free-key-123" not in saved  # never written to the cache


def test_repeated_searches_come_from_the_cache_and_an_outage_serves_a_stale_copy(
    db_session, use_map
):
    seen = use_map(openalex=REPLY)
    openalex.search(db_session, "tuberculosis tests")
    assert openalex.search(db_session, "tuberculosis tests").from_cache
    assert len(seen.of("openalex")) == 1
    entry = db_session.scalars(select(SourceCacheEntry)).one()
    entry.expires_at = entry.fetched_at
    db_session.commit()

    def down(request):
        raise httpx.ConnectError("offline")

    use_map(openalex=down)
    stale = openalex.search(db_session, "tuberculosis tests")
    assert stale.stale and stale.from_cache and len(stale.publications) == 3


def test_failures_have_a_kind_and_the_exhausted_allowance_is_explained(
    db_session, use_map
):
    for script, kind in (
        (lambda r: httpx.Response(429), "quota"),
        (lambda r: httpx.Response(402), "quota"),
        (lambda r: httpx.Response(500), "provider_error"),
        (lambda r: httpx.Response(200, json={"oops": 1}), "provider_error"),
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError("x")), "offline"),
    ):
        source_cache._health.clear()
        use_map(openalex=script)
        try:
            openalex.search(db_session, "tuberculosis tests")
        except SourceError as exc:
            assert exc.kind == kind and exc.message
            if kind == "quota":
                assert "OPENALEX_API_KEY" in exc.message
        else:
            raise AssertionError(f"{kind} was not raised")
    assert not db_session.scalars(select(SourceCacheEntry)).all()


def test_too_short_a_query_is_refused_and_nothing_is_sent(db_session, use_map):
    seen = use_map(openalex=REPLY)
    try:
        openalex.search(db_session, "  ab ")
    except SourceError as exc:
        assert exc.kind == "bad_request"
    assert not seen


def test_the_description_names_each_work_and_its_kind_and_never_overclaims(
    db_session, use_map
):
    use_map(openalex=REPLY)
    text_out = openalex.describe(openalex.search(db_session, "tuberculosis tests"))
    assert "1,234 OpenAlex records match" in text_out
    assert (
        "preprint or repository copy" in text_out and "journal publication" in text_out
    )
    assert "Author 0, Author 1, Author 2 et al." in text_out
    assert "not a systematic review" in text_out and "patentable" in text_out
    use_map(openalex={"meta": {"count": 0}, "results": []})
    assert "does not show the topic has no research" in openalex.describe(
        openalex.search(db_session, "zzzz qqqq")
    )


# --- the assistant tool and the REST endpoint ----------------------------------------------------


def test_the_assistant_tool_returns_real_records_and_stores_them_as_retrieved_evidence(
    client, db_session, use_map
):
    use_map(openalex=REPLY)
    sid = uuid.UUID(venture(client))
    ctx = tools.ToolContext(
        db=db_session,
        startup_id=sid,
        user=db_session.scalar(select(User)),
        can_write=True,
    )
    result = asyncio.run(
        tools.execute(ctx, "search_publications", {"query": "tuberculosis tests"})
    )
    assert result.status == "ok" and "A rapid test, preprint" in result.output.summary
    fact = next(
        f
        for f in memory.current_facts(db_session, sid)
        if f.key == "publication_evidence"
    )
    assert fact.provenance == "retrieved"
    assert "not a systematic review" in result.output.evidence[0]


def test_an_outage_reaches_the_assistant_as_a_plain_statement_not_an_invention(
    client, db_session, use_map
):
    def down(request):
        raise httpx.ConnectError("offline")

    use_map(openalex=down)
    sid = uuid.UUID(venture(client))
    ctx = tools.ToolContext(
        db=db_session,
        startup_id=sid,
        user=db_session.scalar(select(User)),
        can_write=True,
    )
    result = asyncio.run(
        tools.execute(ctx, "search_publications", {"query": "tuberculosis tests"})
    )
    assert result.status == "ok" and "do not invent any" in result.output.summary
    assert not [
        f
        for f in memory.current_facts(db_session, sid)
        if f.key == "publication_evidence"
    ]


def test_a_research_turn_can_use_the_publication_tool(client, use_model, use_map):
    use_map(openalex=REPLY)
    use_model(
        FakeModel(
            routes=[["research"]],
            rounds=[
                [
                    call(
                        "search_publications",
                        query="point of care tuberculosis diagnostics",
                    )
                ],
                [
                    text(
                        "OpenAlex lists a journal paper and a preprint; the preprint is not peer reviewed."
                    )
                ],
            ],
        )
    )
    sid = venture(client)
    events = say(
        client,
        conversation(client, sid),
        "find research on point of care TB diagnostics",
    )
    record = next(e for e in events if e["type"] == "tool")["call"]
    assert record["name"] == "search_publications" and record["status"] == "ok"
    assert events[-1]["type"] == "done"


def test_the_endpoint_follows_the_venture_sharing_rules(
    make_user_client, anonymous_client, use_map
):
    owner = make_user_client("owner@example.com")
    viewer = make_user_client("viewer@example.com")
    stranger = make_user_client("stranger@example.com")
    use_map(openalex=REPLY)
    sid = venture(owner)
    share(owner, sid, "viewer@example.com", "viewer")
    path = f"/api/v1/startups/{sid}/research/publications"
    ok = owner.get(path, params={"q": "tuberculosis tests"})
    assert ok.status_code == 200 and len(ok.json()["publications"]) == 3
    assert viewer.get(path, params={"q": "tuberculosis tests"}).status_code == 403
    assert stranger.get(path, params={"q": "tuberculosis tests"}).status_code == 404
    assert (
        anonymous_client.get(path, params={"q": "tuberculosis tests"}).status_code
        == 401
    )
    assert owner.get(path, params={"q": "ab"}).status_code == 422


def test_the_endpoint_reports_a_used_up_allowance_as_429(client, use_map):
    use_map(openalex=lambda r: httpx.Response(429))
    sid = venture(client)
    response = client.get(
        f"/api/v1/startups/{sid}/research/publications",
        params={"q": "tuberculosis tests"},
    )
    assert response.status_code == 429 and response.json()["detail"]["kind"] == "quota"


CROSSREF = {
    "message": {
        "total-results": 2,
        "items": [
            {
                "DOI": "10.5555/abc",
                "title": ["Rapid tests in clinics"],
                "type": "posted-content",
                "issued": {"date-parts": [[2025, 3, 1]]},
                "author": [{"given": "A", "family": "Rao"}],
                "container-title": [],
                "is-referenced-by-count": 4,
            },
            {"DOI": "10.5555/untitled", "type": "journal-article"},
        ],
    }
}


def test_crossref_answers_when_openalex_cannot_and_says_so(db_session, use_map):
    seen = use_map(openalex=lambda r: httpx.Response(429), crossref=CROSSREF)
    found = openalex.search(db_session, "tuberculosis tests")
    assert found.source == "Crossref" and found.total_matches == 2
    [only] = found.publications  # the untitled record is not filled in
    assert only.kind == "preprint or repository copy" and only.openalex_id == ""
    assert only.doi == "https://doi.org/10.5555/abc" and only.authors == ["A Rao"]
    assert "Crossref" in openalex.describe(found)
    assert "mailto" not in seen.of("crossref")[0]


def test_an_empty_answer_is_not_a_failure_and_does_not_fall_back(db_session, use_map):
    seen = use_map(openalex={"meta": {"count": 0}, "results": []}, crossref=CROSSREF)
    found = openalex.search(db_session, "tuberculosis tests")
    assert found.publications == [] and found.source == "OpenAlex"
    assert not seen.of("crossref")


def test_a_service_that_keeps_failing_is_left_alone_and_tried_again_later(
    db_session, use_map, monkeypatch
):
    seen = use_map(openalex=lambda r: httpx.Response(500))
    for n in range(5):
        with pytest.raises(SourceError) as failure:
            openalex.search(db_session, f"topic number {n}")
        assert failure.value.kind == "provider_error"
    assert len(seen.of("openalex")) == 3  # then paused
    assert "not being asked again" in failure.value.message
    # Once the pause has passed it is asked again, and a success clears the record.
    source_cache._health["openalex"] = (3, 0.0, "provider_error")
    use_map(openalex=REPLY)
    assert openalex.search(db_session, "tuberculosis tests").publications
    assert "openalex" not in source_cache._health


def test_identical_searches_made_together_reach_the_service_once(tmp_path, use_map):
    calls = []

    def slow(request):
        calls.append(1)
        time.sleep(0.2)
        return httpx.Response(200, json=REPLY)

    use_map(openalex=slow)
    engine = create_engine(f"sqlite:///{tmp_path / 'together.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)

    def ask(_):
        with sessions() as db:
            return openalex.search(db, "tuberculosis tests").from_cache

    with ThreadPoolExecutor(3) as pool:
        assert sorted(pool.map(ask, range(3))) == [False, True, True]
    assert len(calls) == 1


# --- patent documents ---------------------------------------------------------------------------


def patent(number, country, code, title="Filter bottle"):
    return {
        "id": number,
        "source": "PAT",
        "title": title,
        "pubYear": "2012",
        "affiliation": "ACME",
        "authorList": {"author": [{"fullName": "A KUMAR"}]},
        "patentDetails": {
            "countryCode": country,
            "country": country,
            "typeCode": code,
            "typeDescription": "Reexamination Certificate",
            "application": {"applicationNumber": "X1", "applicationDate": "2011-08-14"},
        },
    }


PATENTS = {
    "hitCount": 100,
    "resultList": {
        "result": [
            patent("EP1", "EP", "A1"),
            patent("US2", "US", "B2"),
            patent("CN3U", "CN", "U"),
            patent("GB4", "GB", "A"),
            {"id": "123", "source": "MED", "title": "A journal paper"},
        ]
    },
}


@pytest.mark.parametrize(
    ("country", "code", "stage"),
    [
        ("US", "A", "granted"),
        ("US", "A1", "application"),
        ("US", "B1", "granted"),
        ("WO", "A2", "application"),
        ("RU", "C1", "granted"),
        ("CN", "Y", "utility_model"),
        ("CA", "A1", "not_stated"),
        ("GB", "A", "not_stated"),
        ("EP", "", "not_stated"),
    ],
)
def test_a_patent_stage_comes_from_its_code(country, code, stage):
    assert patents.stage_of(country, code) == stage


def test_patent_results_are_labelled_and_papers_are_left_out(client, use_map):
    seen = use_map(patents=PATENTS)
    sid = venture(client)
    path = f"/api/v1/startups/{sid}/research/patents"
    found = client.get(path, params={"q": 'water "filter" OR TITLE:x'}).json()
    assert seen.of("patents")[0]["query"] == "(water filter or title x) AND (SRC:PAT)"
    assert [(d["number"], d["stage"]) for d in found["documents"]] == [
        ("EP1", "application"),
        ("US2", "granted"),
        ("CN3U", "utility_model"),
        ("GB4", "not_stated"),
    ]
    assert found["documents"][0]["url"].endswith("pn%3DEP1")
    assert "do not show that an idea is new, patentable" in found["limitations"]
    again = client.get(path, params={"q": "WATER filter or title x"}).json()
    assert again["from_cache"] and len(seen.of("patents")) == 1


def test_patent_search_failures_invent_nothing_and_point_elsewhere(client, use_map):
    use_map(patents=lambda request: httpx.Response(503))
    sid = venture(client)
    path = f"/api/v1/startups/{sid}/research/patents"
    failed = client.get(path, params={"q": "filter bottle"})
    assert failed.status_code == 502
    assert "Nothing was searched" in failed.json()["detail"]["message"]
    links = failed.json()["detail"]["search_elsewhere"]
    assert links[0]["url"].startswith("https://worldwide.espacenet.com/")


# --- technology readiness -------------------------------------------------------------------------


def claim(*met, links=()):
    return {"met": list(met), "links": list(links)}


def test_readiness_needs_evidence_at_every_level_up_to_the_one_claimed():
    paper = ["https://example.org/paper"]
    doc = readiness.Readiness(
        levels={
            1: claim(True, True, links=paper),
            2: claim(True, True, links=paper),
            3: claim(True, True),
            5: claim(True, True, links=paper),
        }
    )
    result = readiness.assess(doc, {})
    assert (result["supported_level"], result["claimed_level"]) == (2, 3)
    assert result["next"]["level"] == 3
    assert result["next"]["missing"][0].startswith("Evidence attached to this level")
    assert readiness.assess(doc, {3: 1})["supported_level"] == 3
    assert "not an official certification" in result["note"]
    assert readiness.assess(readiness.Readiness(), {})["supported_level"] == 0


def test_readiness_is_saved_versioned_and_counts_attached_files(
    client, make_user_client
):
    sid = venture(client)
    path = f"/api/v1/startups/{sid}/research/readiness"
    body = {"technology": "Filter", "levels": {"1": claim(True, True)}}
    assert client.put(path, json=body).json()["assessment"]["supported_level"] == 0
    evidence = f"/api/v1/startups/{sid}/evidence"
    added = client.post(evidence, content=b"%PDF-1", headers={"X-Filename": "a.pdf"})
    details = {"record": "readiness", "record_ref": "1"}
    client.put(f"{evidence}/{added.json()['id']}", json=details)
    view = client.get(path).json()
    assert view["assessment"]["supported_level"] == 1 and view["saved"]["version"] == 1
    for bad in ({"levels": {"10": claim(True)}}, {"levels": {"1": claim(links=["x"])}}):
        assert client.put(path, json=bad).status_code == 422
    viewer = make_user_client("viewer@example.com")
    share(client, sid, "viewer@example.com", "viewer")
    assert viewer.get(path).status_code == 200
    assert viewer.put(path, json=body).status_code == 403


# ---- subject ------------------------------------------------------------------------------

BENCH = "A covered bench. Its solar roof charges a battery, so people can charge a phone."
MIXED = {
    "meta": {"count": 4},
    "results": [
        work(1, "Smart charging of electric vehicles at public charging stations"),
        work(2, "Bench blasting with coupling charge"),
        work(3, "Charging infrastructure planning"),
        work(4, "Solar powered table for charging cellphones"),
    ],
}


def test_a_phone_charging_venture_is_not_shown_vehicle_charging(db_session, use_map):
    seen = use_map(openalex=MIXED)
    found = openalex.search(db_session, "solar charging bench", about=BENCH)
    assert [p.title for p in found.publications] == [
        "Solar powered table for charging cellphones",
        "Charging infrastructure planning",
    ]
    assert "electric vehicles" in found.set_aside[0].reason and len(found.set_aside) == 2
    assert found.publications[0].mentions == ["charging", "solar"]
    # What the venture is stays here; only the search words are sent.
    assert "phone" not in str(seen)


def test_a_vehicle_charging_venture_or_question_keeps_them(db_session, use_map):
    use_map(openalex=MIXED)
    for query, about in (
        ("charging stations", "Charging points for electric vehicles"),
        ("electric vehicle charging", BENCH),
    ):
        found = openalex.search(db_session, query, about=about)
        assert any("electric vehicles" in p.title for p in found.publications)
