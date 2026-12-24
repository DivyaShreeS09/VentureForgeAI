"""The assistant's map tool: real evidence in, honest wording out."""

import asyncio
import uuid

import httpx
from app.assistant import memory, tools
from app.models.startup import Startup
from app.models.user import User
from sqlalchemy import select
from test_support import (
    FakeModel,
    call,
    city,
    conversation,
    nominatim,
    say,
    text,
    venture,
)


def context(client, db_session, can_write=True):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    return sid, tools.ToolContext(
        db=db_session, startup_id=sid, user=user, can_write=can_write
    )


def run(ctx, **arguments):
    return asyncio.run(tools.execute(ctx, "area_evidence", arguments))


def test_the_tool_returns_counts_sources_and_the_honest_limits(
    client, db_session, use_map
):
    use_map(nominatim=nominatim, overpass=city)
    sid, ctx = context(client, db_session)
    result = run(
        ctx, areas=["Adyar, Chennai"], competitors=["cafe"], demand=["college"]
    )
    assert result.status == "ok"
    out = result.output
    assert "1 mapped competitors" in out.summary
    assert "Nearest competitors: Kaapi Corner" in out.summary
    assert "3 mapped customer sources" in out.summary
    assert "OpenStreetMap contributors (ODbL), data as of" in out.summary
    assert "do not measure footfall" in out.summary
    assert "listed places only, not demand" in out.evidence[0]
    assert (
        out.data["areas"][0]["places"] == []
    )  # the bulky place list stays out of the chat
    fact = next(
        f for f in memory.current_facts(db_session, sid) if f.key == "location_evidence"
    )
    assert fact.provenance == "retrieved" and fact.source == "tool:area_evidence"


def test_two_areas_are_compared_relative_to_each_other(client, db_session, use_map):
    use_map(nominatim=nominatim, overpass=city)
    _, ctx = context(client, db_session)
    result = run(
        ctx,
        areas=["Adyar, Chennai", "T Nagar, Chennai"],
        competitors=["cafe"],
        demand=["college"],
        access=["bus_stop"],
    )
    assert "Adyar, Chennai (+0.83) > T Nagar, Chennai (-0.17)" in result.output.summary
    assert "relative to these areas only" in result.output.summary


def test_categories_default_from_the_venture_idea_when_the_model_gives_none(
    client, db_session, use_map
):
    seen = use_map(nominatim=nominatim, overpass=city)
    sid, ctx = context(client, db_session)
    memory.write_fact(
        db_session,
        sid,
        "idea",
        "open a cafe near a college",
        provenance="user_provided",
        user_id=ctx.user.id,
        source="test",
    )
    result = run(ctx, areas=["Adyar, Chennai"])
    assert result.status == "ok"
    assert 'amenity"="cafe"' in seen.of("overpass")[0]
    assert 'amenity"="college"' in seen.of("overpass")[0]


def test_with_no_categories_and_no_idea_the_tool_asks_instead_of_guessing(
    client, db_session, use_map
):
    seen = use_map(nominatim=nominatim, overpass=city)
    sid, ctx = context(client, db_session)
    db_session.get(Startup, sid).description = "Not decided yet"
    result = run(ctx, areas=["Adyar, Chennai"])
    assert result.status == "error" and "what kinds of places matter" in result.error
    assert not seen


def test_unknown_categories_and_too_many_areas_are_refused(client, db_session, use_map):
    seen = use_map(nominatim=nominatim, overpass=city)
    _, ctx = context(client, db_session)
    assert "Invalid input" in run(ctx, areas=["Adyar"], competitors=["nightclub"]).error
    assert run(ctx, areas=["a", "b", "c"], competitors=["cafe"]).status == "error"
    assert run(ctx, areas=[], competitors=["cafe"]).status == "error"
    assert not seen


def test_a_map_outage_comes_back_as_an_honest_message_and_stores_nothing(
    client, db_session, use_map
):
    def down(request):
        raise httpx.ConnectError("offline")

    use_map(nominatim=down, overpass=down)
    sid, ctx = context(client, db_session)
    result = run(ctx, areas=["Adyar, Chennai"], competitors=["cafe"])
    assert result.status == "ok" and result.output.data == {"error": "offline"}
    assert "could not be reached" in result.output.summary
    assert "do not guess it" in result.output.summary
    assert not [
        f for f in memory.current_facts(db_session, sid) if f.key == "location_evidence"
    ]


def test_a_viewer_context_cannot_use_the_map_tool(client, db_session, use_map):
    seen = use_map(nominatim=nominatim, overpass=city)
    _, ctx = context(client, db_session, can_write=False)
    result = run(ctx, areas=["Adyar, Chennai"], competitors=["cafe"])
    assert result.status == "error" and "permission" in result.error and not seen


def test_a_research_question_plans_the_tool_runs_it_and_reports_what_was_found(
    client, use_model, use_map
):
    use_map(nominatim=nominatim, overpass=city)
    model = use_model(
        FakeModel(
            routes=[["research"]],
            rounds=[
                [
                    call(
                        "area_evidence",
                        areas=["Adyar, Chennai"],
                        competitors=["cafe"],
                        demand=["college"],
                    )
                ],
                [
                    text(
                        "Adyar has 1 mapped cafe and 3 mapped colleges; that is what OpenStreetMap shows, not demand."
                    )
                ],
            ],
        )
    )
    sid = venture(client)
    events = say(client, conversation(client, sid), "what is around Adyar for a cafe?")
    plan = next(e for e in events if e.get("name") == "plan")
    assert plan["detail"] == "Research"
    record = next(
        e
        for e in events
        if e["type"] == "tool" and e["call"]["name"] == "area_evidence"
    )["call"]
    assert record["status"] == "ok" and "Kaapi Corner" in record["summary"]
    tool_message = [m for m in model.stream_calls[1][0] if m["role"] == "tool"][-1]
    assert "Kaapi Corner" in tool_message["content"]
    assert events[-1]["type"] == "done"
    assert memory_of_location(client, sid)


def memory_of_location(client, sid):
    rows = client.get(f"/api/v1/startups/{sid}/memory").json()
    return [
        r
        for r in rows
        if r["key"] == "location_evidence" and r["provenance"] == "retrieved"
    ]
