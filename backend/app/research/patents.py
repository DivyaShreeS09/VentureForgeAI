"""Patent documents from Europe PMC, which republishes abstracts supplied by the European
Patent Office. Only the search words are sent; no key or contact address is needed.

The stage of a document (application, granted patent, utility model) is read from its country
and kind code. Where a code is ambiguous the stage is reported as not stated. Nothing here says
whether an idea is new, patentable or free to use.
"""

import re
from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import quote, quote_plus

import httpx
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.research import relevance
from app.research.relevance import SetAside
from app.services import source_cache
from app.services.source_cache import SourceError

Stage = Literal["application", "granted", "utility_model", "not_stated"]
STAGES: dict[Stage, str] = {
    "application": "Published application: not a granted patent",
    "granted": "Granted patent: whether it is still in force is not checked here",
    "utility_model": "Utility model: usually registered with little or no examination",
    "not_stated": "Patent document: its stage could not be determined from its code",
}
# Offices whose plain "A" documents are applications. In the US "A" was a granted patent until
# 2001; elsewhere it varies, so it is left undetermined.
_A_IS_APPLICATION = {"AU", "CN", "DE", "EP", "IN", "JP", "KR", "WO"}
LIMITATIONS = (
    "This source covers mainly life sciences, health, food and chemistry, so finding nothing "
    "does not mean nothing exists. Results match words, not claims. They do not show that an "
    "idea is new, patentable or free to use; ask a registered patent professional."
)


class PatentDocument(BaseModel):
    number: str
    title: str
    stage: Stage
    stage_note: str
    kind_code: str = ""
    country: str = ""
    year: str = ""
    application_number: str = ""
    application_date: str = ""
    applicant: str = ""
    inventors: list[str] = []
    abstract: str = ""
    url: str
    mentions: list[str] = []


class PatentSearch(BaseModel):
    query: str
    documents: list[PatentDocument]
    set_aside: list[SetAside] = []
    total_matches: int
    retrieved_at: datetime
    from_cache: bool = False
    stale: bool = False
    source: str = "Europe PMC (abstracts from the European Patent Office)"
    limitations: str = LIMITATIONS
    # Official search pages, for when this source is down or does not cover the field.
    search_elsewhere: list[dict[str, str]]


def stage_of(country: str, code: str) -> Stage:
    letter = code[:1].upper()
    if letter in ("U", "Y"):
        return "utility_model"
    if letter in ("B", "C"):
        return "granted"
    if letter == "A":
        if country == "US":
            return "granted" if code.upper() == "A" else "application"
        if country in _A_IS_APPLICATION or (country != "CA" and len(code) > 1):
            return "application"
    return "not_stated"


def search_pages(words: str) -> list[dict[str, str]]:
    return [
        {
            "name": "Espacenet (European Patent Office)",
            "url": f"https://worldwide.espacenet.com/patent/search?q={quote(words)}",
        },
        {
            "name": "Google Patents",
            "url": f"https://patents.google.com/?q={quote_plus(words)}",
        },
        {"name": "Indian Patent Office", "url": "https://iprsearch.ipindia.gov.in/"},
    ]


def _parse(rows: list[dict]) -> list[PatentDocument]:
    found = []
    for row in rows:
        number, title = row.get("id"), row.get("title")
        if not number or not title or row.get("source") != "PAT":
            continue
        details = row.get("patentDetails") or {}
        country, code = details.get("countryCode") or "", details.get("typeCode") or ""
        filed = details.get("application") or {}
        stage = stage_of(country, code)
        people = (row.get("authorList") or {}).get("author") or []
        found.append(
            PatentDocument(
                number=number,
                title=title[:300],
                stage=stage,
                stage_note=STAGES[stage],
                kind_code=code,
                country=details.get("country") or country,
                year=row.get("pubYear") or "",
                application_number=filed.get("applicationNumber") or "",
                application_date=filed.get("applicationDate") or "",
                applicant=(row.get("affiliation") or "")[:200],
                inventors=[p["fullName"] for p in people[:5] if p.get("fullName")],
                abstract=(row.get("abstractText") or "")[:600],
                url=f"https://worldwide.espacenet.com/patent/search?q=pn%3D{quote(number)}",
            )
        )
    return found


def _fetch(params: dict) -> dict:
    if not settings.research_enabled:
        raise SourceError("disabled", "Patent search is switched off here.")
    source_cache.wait_turn("europepmc", settings.research_interval_seconds)
    try:
        with source_cache.new_http() as http:
            # This service is often slow; the page itself waits a minute.
            response = http.get(settings.europepmc_url, params=params, timeout=50)
    except httpx.HTTPError as exc:
        raise SourceError(
            "offline", "The patent source could not be reached. Nothing was searched."
        ) from exc
    if response.status_code != 200:
        kind = "rate_limited" if response.status_code == 429 else "provider_error"
        raise SourceError(
            kind,
            f"The patent source answered with an error ({response.status_code}). "
            "Nothing was searched.",
        )
    try:
        data = response.json()
        return {"rows": data["resultList"]["result"], "total": data["hitCount"]}
    except (ValueError, KeyError, TypeError) as exc:
        raise SourceError(
            "provider_error", "The patent source sent an unreadable answer."
        ) from exc


def search(db: Session, query: str, limit: int = 10, about: str = "") -> PatentSearch:
    # Letters and digits only: the service has its own query language.
    words = " ".join(re.findall(r"[^\W_]+", query.casefold()))[:200]
    if len(words) < 3:
        raise SourceError("bad_request", "Enter a few words to search for.")
    params = {
        "query": f"({words}) AND (SRC:PAT)",
        "format": "json",
        "pageSize": str(relevance.POOL),
        "resultType": "core",
    }
    key = source_cache.cache_key("europepmc", params)

    def result(data: dict, when: datetime, **flags) -> PatentSearch:
        shown, aside = relevance.sift(words, about, _parse(data["rows"]), limit)
        return PatentSearch(
            query=words,
            documents=shown,
            set_aside=aside,
            total_matches=int(data["total"]),
            retrieved_at=when,
            search_elsewhere=search_pages(words),
            **flags,
        )

    with source_cache.single_flight(key):
        entry, fresh = source_cache.load(db, key)
        if entry and fresh:
            return result(entry.payload, entry.fetched_at, from_cache=True)
        try:
            with source_cache.guarded("europepmc", "The patent source"):
                data = _fetch(params)
        except SourceError as exc:
            if entry and exc.kind != "disabled":
                return result(
                    entry.payload, entry.fetched_at, from_cache=True, stale=True
                )
            raise
        ttl = timedelta(hours=settings.research_ttl_hours)
        return result(data, source_cache.save(db, key, "europepmc", data, ttl))
