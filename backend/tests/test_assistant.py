"""Venture memory, conversation privacy and the assistant turn (with a scripted model)."""

import asyncio
import json
import uuid

import httpx
import pytest
from app.ai import hosted
from app.assistant import chat, extraction, memory, tools
from app.assistant.llm import (
    AssistantBusy,
    ModelUnavailable,
    OllamaChat,
    inference_slot,
)
from app.core.config import settings
from app.models.assistant import Conversation, Message, VentureFact
from app.models.user import User
from app.services.auth_service import utcnow
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from test_support import (
    TEST_PASSWORD,
    FakeModel,
    call,
    conversation,
    fact,
    memory_of,
    say,
    share,
    text,
    venture,
)

# --- memory rules ---------------------------------------------------------------------------


def test_memory_versions_history_and_delete(client):
    sid = venture(client)
    url = f"/api/v1/startups/{sid}/memory/budget_inr"
    first = client.put(url, json={"value": "300000"})
    second = client.put(url, json={"value": "400000"})
    assert (first.json()["version"], second.json()["version"]) == (1, 2)
    assert second.json()["provenance"] == "user_provided"
    assert memory_of(client, sid)["budget_inr"]["value"] == "400000"

    history = client.get(f"{url}/history").json()
    assert [h["value"] for h in history] == ["400000", "300000"]
    assert [h["is_current"] for h in history] == [True, False]

    assert client.delete(url).status_code == 204
    assert client.get(f"{url}/history").json() == []
    assert client.delete(url).status_code == 404


def test_same_value_does_not_create_a_new_version(client):
    sid = venture(client)
    url = f"/api/v1/startups/{sid}/memory/location"
    client.put(url, json={"value": "Chennai"})
    assert client.put(url, json={"value": "Chennai"}).json()["version"] == 1


def test_invalid_memory_input_is_rejected(client):
    sid = venture(client)
    base = f"/api/v1/startups/{sid}/memory"
    assert client.put(f"{base}/x", json={"value": "a"}).status_code == 422
    assert client.put(f"{base}/idea", json={"value": "a" * 2001}).status_code == 422
    assert (
        client.put(f"{base}/idea", json={"value": "a", "kind": "secret"}).status_code
        == 422
    )


def test_model_cannot_overwrite_what_the_user_said_and_assumptions_need_confirmation(
    client, db_session
):
    sid = uuid.UUID(venture(client))
    client.put(f"/api/v1/startups/{sid}/memory/budget_inr", json={"value": "300000"})

    blocked = memory.write_fact(
        db_session,
        sid,
        "budget_inr",
        "900000",
        provenance="assumption",
        from_model=True,
    )
    assert blocked.blocked and blocked.fact.value == "300000"
    with pytest.raises(memory.InvalidMemory):
        memory.write_fact(
            db_session, sid, "rent", "1", provenance="confirmed", from_model=True
        )

    memory.write_fact(
        db_session, sid, "rent_inr", "25000", provenance="assumption", from_model=True
    )
    db_session.commit()
    assert memory_of(client, str(sid))["rent_inr"]["provenance"] == "assumption"
    confirmed = client.post(f"/api/v1/startups/{sid}/memory/rent_inr/confirm").json()
    assert confirmed["provenance"] == "confirmed" and confirmed["version"] == 2


# --- privacy and permissions ----------------------------------------------------------------


def test_memory_and_conversations_are_isolated_between_users(make_user_client):
    alice = make_user_client("alice@example.com")
    mallory = make_user_client("mallory@example.com")
    sid = venture(alice)
    alice.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    cid = conversation(alice, sid)

    for response in (
        mallory.get(f"/api/v1/startups/{sid}/memory"),
        mallory.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "x"}),
        mallory.delete(f"/api/v1/startups/{sid}/memory/idea"),
        mallory.get(f"/api/v1/startups/{sid}/conversations"),
        mallory.post(f"/api/v1/startups/{sid}/conversations"),
        mallory.get(f"/api/v1/conversations/{cid}"),
        mallory.post(f"/api/v1/conversations/{cid}/messages", json={"text": "hi"}),
        mallory.delete(f"/api/v1/conversations/{cid}"),
    ):
        assert response.status_code == 404
    assert memory_of(alice, sid)["idea"]["value"] == "cafe"


def test_memory_does_not_leak_between_a_users_own_ventures(client):
    first, second = venture(client), venture(client)
    client.put(f"/api/v1/startups/{first}/memory/budget_inr", json={"value": "300000"})
    assert memory_of(client, second) == {}


def test_viewer_can_read_memory_but_not_change_anything(make_user_client):
    owner = make_user_client("owner@example.com")
    viewer = make_user_client("viewer@example.com")
    sid = venture(owner)
    owner.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    share(owner, sid, "viewer@example.com", "viewer")
    assert memory_of(viewer, sid)["idea"]["value"] == "cafe"
    assert viewer.get(f"/api/v1/startups/{sid}/memory/idea/history").status_code == 200
    for response in (
        viewer.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "x"}),
        viewer.post(f"/api/v1/startups/{sid}/memory/idea/confirm"),
        viewer.delete(f"/api/v1/startups/{sid}/memory/idea"),
        viewer.post(f"/api/v1/startups/{sid}/conversations"),
    ):
        assert response.status_code == 403
    assert memory_of(owner, sid)["idea"]["provenance"] == "user_provided"


def test_conversations_are_private_even_from_the_venture_owner(
    make_user_client, use_model
):
    use_model(FakeModel())
    owner = make_user_client("owner@example.com")
    editor = make_user_client("editor@example.com")
    sid = venture(owner)
    share(owner, sid, "editor@example.com", "editor")
    cid = conversation(editor, sid)
    say(editor, cid, "my private question")
    assert owner.get(f"/api/v1/conversations/{cid}").status_code == 404
    assert owner.get(f"/api/v1/startups/{sid}/conversations").json() == []
    assert len(editor.get(f"/api/v1/startups/{sid}/conversations").json()) == 1


def test_revoked_member_loses_the_conversation(make_user_client, use_model):
    use_model(FakeModel())
    owner = make_user_client("owner@example.com")
    editor = make_user_client("editor@example.com")
    sid = venture(owner)
    share(owner, sid, "editor@example.com", "editor")
    cid = conversation(editor, sid)
    members = owner.get(f"/api/v1/startups/{sid}/members").json()
    owner.delete(f"/api/v1/startups/{sid}/members/{members[0]['user_id']}")
    assert editor.get(f"/api/v1/conversations/{cid}").status_code == 404
    sent = editor.post(f"/api/v1/conversations/{cid}/messages", json={"text": "x"})
    assert sent.status_code == 404


def test_anonymous_requests_are_refused(anonymous_client):
    zero = "00000000-0000-0000-0000-000000000000"
    for method, path in (
        ("get", f"/startups/{zero}/memory"),
        ("post", f"/startups/{zero}/conversations"),
        ("post", f"/conversations/{zero}/messages"),
        ("get", "/assistant/status"),
    ):
        assert getattr(anonymous_client, method)(f"/api/v1{path}").status_code == 401


# --- a full turn ----------------------------------------------------------------------------


def test_turn_extracts_facts_streams_a_reply_and_persists(client, use_model):
    model = use_model(
        FakeModel(
            extractions=[
                {
                    "facts": [
                        fact("budget_inr", "3", "budget is 3 lakh"),
                        fact("location", "Chennai", "near a college in Chennai"),
                        fact("target_customers", "students", "students of the college"),
                    ],
                    "skipped": [],
                }
            ],
            rounds=[[text("A small cafe "), text("can start lean.")]],
        )
    )
    sid = venture(client)
    cid = conversation(client, sid)
    events = say(
        client, cid, "I want a cafe near a college in Chennai. My budget is 3 lakh."
    )

    assert events[0]["type"] == "start" and events[-1]["type"] == "done"
    streamed = "".join(e["text"] for e in events if e["type"] == "token")
    assert streamed == "A small cafe can start lean."
    remembered = {
        f["key"]: f for e in events if e["type"] == "memory" for f in e["facts"]
    }
    # The quote of the third item is not in the message, so it is dropped.
    assert set(remembered) == {"budget_inr", "location"}
    assert (
        remembered["budget_inr"]["value"] == "300000"
    )  # computed by code, not the model

    stored = memory_of(client, sid)
    assert stored["budget_inr"]["provenance"] == "user_provided"
    assert stored["budget_inr"]["quote"] == "budget is 3 lakh"

    detail = client.get(f"/api/v1/conversations/{cid}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["content"] == "A small cafe can start lean."
    assert detail["title"].startswith("I want a cafe")
    assert "budget_inr: 300000 [you said]" in model.stream_calls[0][0][0]["content"]


def test_memory_persists_across_conversations_and_questions_are_not_repeated(
    client, use_model
):
    model = use_model(
        FakeModel(
            extractions=[
                {
                    "facts": [fact("budget_inr", "300000", "I have 3 lakh")],
                    "skipped": [],
                },
                {"facts": [], "skipped": ["experience"]},
            ]
        )
    )
    sid = venture(client)
    say(client, conversation(client, sid), "I have 3 lakh")
    second = conversation(client, sid)  # a brand-new conversation, same venture
    say(client, second, "skip that, I do not know")

    prompt = model.stream_calls[1][0][0]["content"]
    assert "budget_inr: 300000" in prompt
    assert "budget_inr (" not in prompt  # no longer asked for
    assert "experience (" not in prompt  # skipped topics are not asked again
    assert "The user chose to skip: experience" in prompt
    skipped = client.get(f"/api/v1/conversations/{second}").json()["skipped_topics"]
    assert skipped == ["experience"]


def test_user_correction_creates_a_new_version(client, use_model):
    use_model(
        FakeModel(
            extractions=[
                {
                    "facts": [fact("budget_inr", "300000", "I have 3 lakh")],
                    "skipped": [],
                },
                {
                    "facts": [
                        fact("budget_inr", "4.5 lakh", "actually it is 4.5 lakh")
                    ],
                    "skipped": [],
                },
            ]
        )
    )
    sid = venture(client)
    cid = conversation(client, sid)
    say(client, cid, "I have 3 lakh")
    say(client, cid, "actually it is 4.5 lakh")
    assert memory_of(client, sid)["budget_inr"]["value"] == "450000"
    history = client.get(f"/api/v1/startups/{sid}/memory/budget_inr/history").json()
    assert [h["value"] for h in history] == ["450000", "300000"]


def test_malformed_extraction_does_not_break_the_turn(client, use_model):
    use_model(FakeModel(extractions=["this is not json {"], rounds=[[text("Hello.")]]))
    sid = venture(client)
    events = say(client, conversation(client, sid), "hi there")
    assert events[-1]["type"] == "done"
    assert memory_of(client, sid) == {}


@pytest.mark.parametrize(
    "bad",
    [
        {"facts": "no"},
        {"facts": [{"key": "x"}]},
        {"facts": [{"key": "idea", "value": "v", "quote": "q" * 600}]},
        [],
    ],
)
def test_schema_violations_in_extraction_are_ignored(client, use_model, bad):
    use_model(FakeModel(extractions=[bad]))
    sid = venture(client)
    events = say(client, conversation(client, sid), "hello")
    assert events[-1]["type"] == "done"
    assert memory_of(client, sid) == {}


def test_model_unavailable_is_reported_and_memory_still_works(client):
    # No override: the test configuration has inference switched off.
    sid = venture(client)
    cid = conversation(client, sid)
    client.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    events = say(client, cid, "hello")
    assert events[-1]["type"] == "error"
    assert events[-1]["code"] == "model_unavailable"
    detail = client.get(f"/api/v1/conversations/{cid}").json()
    assert [(m["role"], m["status"]) for m in detail["messages"]] == [
        ("user", "complete"),
        ("assistant", "error"),
    ]
    assert memory_of(client, sid)["idea"]["value"] == "cafe"
    assert client.get("/api/v1/assistant/status").json()["available"] is False


# --- tools ----------------------------------------------------------------------------------


def test_tool_call_runs_validated_math_and_records_evidence(client, use_model):
    use_model(
        FakeModel(
            routes=[["finance"]],
            rounds=[
                [
                    call(
                        "monthly_revenue_scenario",
                        track="physical_local",
                        price_per_unit=80,
                        unit_count=100,
                        operating_days_per_week=6,
                    )
                ],
                [text("Roughly that much per month.")],
            ],
        )
    )
    sid = venture(client)
    events = say(
        client,
        conversation(client, sid),
        "what could a cafe earn at 80 a cup with 100 customers a day, 6 days a week?",
    )
    record = next(
        e
        for e in events
        if e["type"] == "tool" and e["call"]["name"] == "monthly_revenue_scenario"
    )["call"]
    assert record["status"] == "ok"
    # 80 x 100 x 6 x 4.33 = 207,840, rounded to the nearest 500
    assert record["data"]["monthly_scenarios"]["expected"] == 208000
    assert "calculated from the user's inputs" in record["evidence"]
    stored = memory_of(client, sid)["revenue_scenario"]
    assert stored["provenance"] == "calculated" and stored["source"].startswith("tool:")
    assert events[-1]["type"] == "done"


def test_a_calculation_with_numbers_the_user_never_gave_is_not_run(client, use_model):
    use_model(
        FakeModel(
            routes=[["finance"]],
            rounds=[
                [
                    call(
                        "monthly_revenue_scenario",
                        track="digital",
                        price_per_unit=499,
                        unit_count=100,
                    )
                ],
                [text("I need your customer numbers first.")],
            ],
        )
    )
    sid = venture(client)
    events = say(client, conversation(client, sid), "what if I charged 499 a month?")
    record = next(
        e
        for e in events
        if e["type"] == "tool" and e["call"]["name"] == "monthly_revenue_scenario"
    )["call"]
    assert record["status"] == "error" and "100" in record["error"]
    assert "revenue_scenario" not in memory_of(client, sid)


def test_invalid_tool_arguments_come_back_as_an_error_not_a_crash(client, use_model):
    model = use_model(
        FakeModel(
            routes=[["finance"]],
            rounds=[
                [call("break_even", fixed_monthly_costs=-5, price_per_unit=0)],
                [text("Sorry.")],
            ],
        )
    )
    sid = venture(client)
    events = say(client, conversation(client, sid), "break even?")
    record = next(
        e for e in events if e["type"] == "tool" and e["call"]["name"] == "break_even"
    )["call"]
    assert record["status"] == "error" and "Invalid input" in record["error"]
    tool_message = [m for m in model.stream_calls[1][0] if m["role"] == "tool"][-1]
    assert "The tool failed" in tool_message["content"]


def test_unknown_tool_is_refused(client, use_model):
    use_model(FakeModel(rounds=[[call("run_shell", command="dir")], [text("No.")]]))
    sid = venture(client)
    events = say(client, conversation(client, sid), "do it")
    record = next(e for e in events if e["type"] == "tool")["call"]
    assert record["status"] == "error" and "Unknown tool" in record["error"]


def test_tool_registry_exposes_only_the_intended_tools():
    assert set(tools.TOOLS) == {
        "money_statement",
        "monthly_revenue_scenario",
        "break_even",
        "plan_finances",
        "what_if",
        "update_finance",
        "saved_plans",
        "area_evidence",
        "search_publications",
        "saved_design",
        "design_layout",
        "design_product",
        "design_software",
        "edit_design",
        "edit_product",
        "edit_software",
        "execution_overview",
        "edit_execution",
        "draft_strategy",
        "network_overview",
        "network_matches",
        "venture_analysis_summary",
        "recall_memory",
        "suggest_assumption",
        "forget_fact",
    }
    specs = {s["function"]["name"]: s["function"] for s in tools.ollama_specs()}
    assert specs["break_even"]["parameters"]["required"] == [
        "fixed_monthly_costs",
        "price_per_unit",
        "variable_cost_per_unit",
    ]
    assert tools.TOOLS["forget_fact"].requires_approval
    assert tools.TOOLS["recall_memory"].read_only


def test_viewer_context_cannot_run_state_changing_tools(client, db_session):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(db=db_session, startup_id=sid, user=user, can_write=False)
    result = asyncio.run(
        tools.execute(ctx, "forget_fact", {"key": "idea"}, approved=True)
    )
    assert result.status == "error" and "permission" in result.error
    assert (
        asyncio.run(tools.execute(ctx, "recall_memory", {"query": "idea"})).status
        == "ok"
    )


def test_plan_finances_tool_calculates_from_the_given_figures(client, db_session):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(db=db_session, startup_id=sid, user=user, can_write=True)
    args = {
        "price_per_unit": 100,
        "variable_cost_per_unit": 40,
        "units_per_month": 500,
        "monthly_fixed_costs": [{"name": "rent", "amount": 30000}],
        "one_time_costs": [{"name": "equipment", "amount": 100000}],
        "opening_cash": 150000,
    }
    result = asyncio.run(tools.execute(ctx, "plan_finances", args))
    assert result.status == "ok"
    data = result.output.data
    assert data["break_even"]["units_per_month"] == 500
    assert data["capital"]["one_time_costs"] == 100000
    assert "verified market price" in result.output.evidence[0]
    stored = memory.current_facts(db_session, sid)
    plan = next(f for f in stored if f.key == "finance_plan")
    assert plan.provenance == "calculated"


def test_revenue_from_a_shops_monthly_sales_needs_no_opening_days(client, db_session):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(db=db_session, startup_id=sid, user=user, can_write=True)
    jars = {"track": "physical_local", "price_per_unit": 180, "unit_count": 200}

    def revenue(**extra):
        call = {**jars, **extra}
        return asyncio.run(tools.execute(ctx, "monthly_revenue_scenario", call))

    monthly = revenue(sales_period="month")
    assert monthly.output.data["monthly_scenarios"]["expected"] == 36000
    assert "sales_period" in revenue().error
    daily = revenue(sales_period="day", operating_days_per_week=6, unit_count=10)
    assert daily.output.data["inputs"]["customers_per_day"] == 10
    ctx.user_text = "10 jars a day"
    assert "sales per day" in revenue(sales_period="month").error
    unstated = revenue(track="service", operating_days_per_week=6, unit_count=10)
    assert unstated.output.data["inputs"]["customers_per_day"] == 10


def test_a_what_if_recalculates_the_saved_plan_and_saves_nothing(client, db_session):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(db=db_session, startup_id=sid, user=user, can_write=True)

    def what_if(**change):
        return asyncio.run(tools.execute(ctx, "what_if", change))

    unsaved = what_if(price_per_unit=90)
    assert "no finance plan is saved" in unsaved.output.summary
    assert "expected units sold per month" in unsaved.output.summary
    ctx.conversation_text = (
        "It sells for 70, costs 30, and bills are 24000.\nAnd at 80?"
    )
    pointed = what_if(price_per_unit=80)
    assert pointed.status == "error" and "break_even" in pointed.error
    inputs = {
        "price_per_unit": 100,
        "variable_cost_per_unit": 40,
        "units_per_month": 500,
        "monthly_fixed_costs": [{"name": "rent", "amount": 30000}],
        "one_time_costs": [{"name": "equipment", "amount": 100000}],
    }
    saved = client.put(f"/api/v1/startups/{sid}/finance", json={"inputs": inputs})
    assert saved.status_code == 200, saved.text
    result = what_if(price_change_percent=-10).output.data
    assert result["before"]["break_even"]["units_per_month"] == 500  # 30000 / 60
    assert result["after"]["break_even"]["units_per_month"] == 600  # 30000 / 50
    dearer = what_if(extra_monthly_cost=12000).output.data["after"]
    assert dearer["break_even"]["units_per_month"] == 700  # 42000 / 60
    assert what_if().status == "error"
    rent = what_if(monthly_cost_name="Rent", monthly_cost_amount=36000).output
    assert rent.data["after"]["break_even"]["units_per_month"] == 600  # 36000 / 60
    # 500 x 60 - 36000, and before the change - 30000
    assert "left with -₹6,000 in an ordinary month" in rent.summary
    assert "instead of ₹0" in rent.summary
    assert what_if(monthly_cost_name="wages", monthly_cost_amount=9).status == "error"
    assert "rent ₹30,000 a month" in tools.records_line(db_session, sid)
    again = client.get(f"/api/v1/startups/{sid}/finance").json()
    assert again["saved"]["version"] == 1
    assert again["document"]["inputs"]["price_per_unit"] == 100


def test_plan_finances_tool_rejects_nonsense_without_calculating(client, db_session):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(db=db_session, startup_id=sid, user=user, can_write=True)
    for bad in (
        {"price_per_unit": -5},
        {"one_time_costs": [{"name": "x", "amount": -10}]},
        {"horizon_months": 500},
    ):
        assert asyncio.run(tools.execute(ctx, "plan_finances", bad)).status == "error"
    assert not [
        f for f in memory.current_facts(db_session, sid) if f.key == "finance_plan"
    ]


def test_viewer_cannot_run_the_finance_tool(client, db_session):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(db=db_session, startup_id=sid, user=user, can_write=False)
    result = asyncio.run(tools.execute(ctx, "plan_finances", {"price_per_unit": 10}))
    assert result.status == "error" and "permission" in result.error


def test_assumption_tool_never_replaces_user_facts(client, use_model):
    use_model(
        FakeModel(
            rounds=[
                [
                    call("suggest_assumption", key="budget_inr", value="900000"),
                    call("suggest_assumption", key="rent_inr", value="20000"),
                ],
                [text("Noted.")],
            ]
        )
    )
    sid = venture(client)
    client.put(f"/api/v1/startups/{sid}/memory/budget_inr", json={"value": "300000"})
    say(client, conversation(client, sid), "plan rent")
    stored = memory_of(client, sid)
    assert stored["budget_inr"]["value"] == "300000"
    assert stored["rent_inr"]["provenance"] == "assumption"


def _forget_script():
    return FakeModel(
        rounds=[
            [call("forget_fact", key="idea")],
            [text("Please approve deleting it.")],
        ]
    )


def test_forget_needs_approval_and_runs_only_when_approved(client, use_model):
    use_model(_forget_script())
    sid = venture(client)
    client.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    cid = conversation(client, sid)
    events = say(client, cid, "please forget my idea")
    record = next(e for e in events if e["type"] == "tool")["call"]
    assert record["status"] == "needs_approval"
    assert "idea" in memory_of(client, sid)  # nothing happened yet
    last = client.get(f"/api/v1/conversations/{cid}").json()["messages"][-1]
    assert last["status"] == "awaiting_approval"

    url = f"/api/v1/conversations/{cid}/approvals/{record['call_id']}"
    approved = client.post(url, json={"approve": True})
    assert (
        approved.status_code == 200 and "Removed 'idea'" in approved.json()["content"]
    )
    assert "idea" not in memory_of(client, sid)
    assert client.post(url, json={"approve": True}).status_code == 404  # no replay


def test_declining_an_approval_keeps_the_data(client, use_model):
    use_model(_forget_script())
    sid = venture(client)
    client.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    cid = conversation(client, sid)
    record = next(e for e in say(client, cid, "forget it") if e["type"] == "tool")[
        "call"
    ]
    url = f"/api/v1/conversations/{cid}/approvals/{record['call_id']}"
    assert client.post(url, json={"approve": False}).status_code == 200
    assert memory_of(client, sid)["idea"]["value"] == "cafe"


def test_approvals_are_private_to_the_conversation_owner(make_user_client, use_model):
    use_model(_forget_script())
    owner = make_user_client("owner@example.com")
    editor = make_user_client("editor@example.com")
    sid = venture(owner)
    owner.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    share(owner, sid, "editor@example.com", "editor")
    cid = conversation(editor, sid)
    record = next(e for e in say(editor, cid, "forget it") if e["type"] == "tool")[
        "call"
    ]
    url = f"/api/v1/conversations/{cid}/approvals/{record['call_id']}"
    assert owner.post(url, json={"approve": True}).status_code == 404
    assert "idea" in memory_of(owner, sid)


# --- cancellation, queueing, summaries ------------------------------------------------------


def _prepare_turn(client, db_session, message="hello"):
    """A conversation and turn that tests can drive without HTTP."""
    sid = uuid.UUID(venture(client))
    user_id = db_session.scalar(select(User)).id
    now = utcnow()
    conv = Conversation(
        startup_id=sid,
        user_id=user_id,
        title="New conversation",
        summary="",
        summarized_through=0,
        skipped_topics=[],
        created_at=now,
        updated_at=now,
    )
    db_session.add(conv)
    db_session.commit()
    factory = sessionmaker(bind=db_session.get_bind())
    return factory, conv.id, chat.TurnInput(conv.id, user_id, message, can_write=True)


def _assistant_reply(db_session, cid) -> Message:
    db_session.expire_all()
    return db_session.scalars(
        select(Message).where(
            Message.conversation_id == cid, Message.role == "assistant"
        )
    ).one()


class Slow(FakeModel):
    def __init__(self, words):
        super().__init__()
        self.words = words

    async def stream(self, messages, tools_=None):
        for word in self.words:
            yield text(word)
            await asyncio.sleep(0)


def test_stop_button_ends_the_turn_and_keeps_the_partial_reply(client, db_session):
    model = Slow(("one ", "two ", "three ", "four "))
    factory, cid, turn = _prepare_turn(client, db_session)

    async def go():
        events = []
        async for event in chat.run_turn(factory, model, turn):
            events.append(event)
            if event["type"] == "token" and event["text"] == "two ":
                chat.ACTIVE_TURNS[cid].set()  # what POST /cancel does
        return events

    events = asyncio.run(go())
    assert events[-1]["type"] == "done" and events[-1]["status"] == "cancelled"
    reply = _assistant_reply(db_session, cid)
    assert reply.status == "cancelled" and reply.content.startswith("one two")
    assert "four" not in reply.content
    assert cid not in chat.ACTIVE_TURNS


def test_dropped_connection_still_saves_the_partial_reply(client, db_session):
    model = Slow(("alpha ", "beta ", "gamma "))
    factory, cid, turn = _prepare_turn(client, db_session)

    async def go():
        stream = chat.run_turn(factory, model, turn)
        async for event in stream:
            if event["type"] == "token" and event["text"] == "beta ":
                break
        await stream.aclose()  # the browser went away

    asyncio.run(go())
    reply = _assistant_reply(db_session, cid)
    assert reply.status == "cancelled" and reply.content.startswith("alpha beta")


def test_cancel_endpoint_is_private_and_idempotent(make_user_client):
    alice = make_user_client("alice@example.com")
    mallory = make_user_client("mallory@example.com")
    cid = conversation(alice, venture(alice))
    assert alice.post(f"/api/v1/conversations/{cid}/cancel").status_code == 204
    assert mallory.post(f"/api/v1/conversations/{cid}/cancel").status_code == 404


def test_busy_assistant_reports_instead_of_hanging(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "assistant_queue_timeout", 0.05)
    factory, _, turn = _prepare_turn(client, db_session)

    async def go():
        async with inference_slot():  # another request holds the only slot
            return [e async for e in chat.run_turn(factory, FakeModel(), turn)]

    events = asyncio.run(go())
    assert events[-1]["type"] == "error" and events[-1]["code"] == "busy"

    async def two_at_once():
        async with inference_slot():
            async with inference_slot():
                pass

    with pytest.raises(AssistantBusy):
        asyncio.run(two_at_once())


def test_slow_model_hits_the_turn_timeout(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "assistant_turn_timeout", 0.05)

    class Stuck(FakeModel):
        async def stream(self, messages, tools_=None):
            await asyncio.sleep(5)
            yield text("never")

    factory, _, turn = _prepare_turn(client, db_session)

    async def go():
        return [e async for e in chat.run_turn(factory, Stuck(), turn)]

    events = asyncio.run(go())
    assert events[-1]["type"] == "error" and events[-1]["code"] == "timeout"


def test_long_history_is_summarized_and_older_messages_leave_the_prompt(
    client, use_model, monkeypatch
):
    monkeypatch.setattr(settings, "assistant_history_tokens", 200)
    model = use_model(FakeModel(summary="User wants a cafe; budget 3 lakh."))
    sid = venture(client)
    cid = conversation(client, sid)
    filler = "word " * 120  # about 150 tokens per message
    for n in range(4):
        say(client, cid, f"message {n} {filler}")
    assert client.get(f"/api/v1/conversations/{cid}").json()["summary"] == (
        "User wants a cafe; budget 3 lakh."
    )

    say(client, cid, "next question")
    prompt_messages, _ = model.stream_calls[-1]
    assert "Summary of the earlier conversation" in prompt_messages[0]["content"]
    contents = " ".join(m["content"] for m in prompt_messages[1:])
    assert "message 0" not in contents and "next question" in contents


def test_message_length_limit_and_rate_limit(client, use_model, monkeypatch):
    use_model(FakeModel())
    sid = venture(client)
    cid = conversation(client, sid)
    too_long = client.post(
        f"/api/v1/conversations/{cid}/messages", json={"text": "x" * 4001}
    )
    assert too_long.status_code == 422

    from app.services import rate_limit

    monkeypatch.setitem(rate_limit.RULES, "assistant", (2, 300))
    codes = [
        client.post(
            f"/api/v1/conversations/{cid}/messages", json={"text": "hi"}
        ).status_code
        for _ in range(4)
    ]
    assert codes[:2] == [200, 200] and 429 in codes


# --- export and deletion --------------------------------------------------------------------


def test_export_includes_memory_and_only_my_conversations(make_user_client, use_model):
    use_model(FakeModel())
    owner = make_user_client("owner@example.com")
    editor = make_user_client("editor@example.com")
    sid = venture(owner)
    owner.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    owner.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "tea stall"})
    share(owner, sid, "editor@example.com", "editor")
    say(owner, conversation(owner, sid), "owner chat")
    say(editor, conversation(editor, sid), "editor chat")

    document = owner.get(f"/api/v1/startups/{sid}/export").json()
    assert [(f["version"], f["value"]) for f in document["memory"]] == [
        (1, "cafe"),
        (2, "tea stall"),
    ]
    assert len(document["conversations"]) == 1
    texts = [m["content"] for m in document["conversations"][0]["messages"]]
    assert "owner chat" in texts and "editor chat" not in texts


def test_deleting_an_account_or_venture_removes_memory_and_conversations(
    make_user_client, use_model, db_session
):
    use_model(FakeModel())
    owner = make_user_client("owner@example.com")
    editor = make_user_client("editor@example.com")
    sid = venture(owner)
    owner.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    share(owner, sid, "editor@example.com", "editor")
    say(editor, conversation(editor, sid), "hello")
    assert db_session.scalars(select(Message)).all()

    # The editor deleting their account removes their conversations from the shared venture.
    deleted = editor.post(
        "/api/v1/auth/delete-account", json={"password": TEST_PASSWORD}
    )
    assert deleted.status_code == 204
    db_session.expire_all()
    assert not db_session.scalars(select(Conversation)).all()
    assert db_session.scalars(select(VentureFact)).all()  # the venture's memory stays

    assert owner.delete(f"/api/v1/startups/{sid}").status_code == 204
    db_session.expire_all()
    assert not db_session.scalars(select(VentureFact)).all()


def test_preferences_shape_the_prompt(client, use_model):
    model = use_model(FakeModel())
    saved = client.put(
        "/api/v1/assistant/preferences",
        json={"experience": "beginner", "length": "detailed"},
    )
    assert saved.status_code == 200
    invalid = client.put("/api/v1/assistant/preferences", json={"experience": "wizard"})
    assert invalid.status_code == 422
    sid = venture(client)
    say(client, conversation(client, sid), "hi")
    prompt = model.stream_calls[0][0][0]["content"]
    assert "experience: beginner" in prompt and "detailed, structured" in prompt


# --- extraction helpers and the Ollama client ------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("3 lakh", 300000),
        ("Rs. 3,00,000", 300000),
        ("₹2.5 crore", 25000000),
        ("50k", 50000),
        ("budget is 1,50,000", 150000),
        ("no money mentioned", None),
        ("0 rupees", None),
    ],
)
def test_parse_inr(raw, expected):
    assert extraction.parse_inr(raw) == expected


def _mock_chat(handler) -> OllamaChat:
    chat_model = OllamaChat("http://ollama.test", "qwen3:8b", 8192, 30)
    chat_model._client = lambda: httpx.AsyncClient(  # type: ignore[method-assign]
        transport=httpx.MockTransport(handler)
    )
    return chat_model


def _ndjson(*chunks) -> bytes:
    return ("\n".join(json.dumps(c) for c in chunks) + "\n").encode()


def test_ollama_stream_parses_tokens_tool_calls_and_sends_the_right_request():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        tool_call = {"function": {"name": "break_even", "arguments": {"a": 1}}}
        return httpx.Response(
            200,
            content=_ndjson(
                {"message": {"content": "Hel"}, "done": False},
                {"message": {"content": "lo"}, "done": False},
                {"message": {"content": "", "tool_calls": [tool_call]}, "done": False},
                {"message": {"content": ""}, "done": True},
            ),
        )

    async def go():
        model = _mock_chat(handler)
        return [
            e
            async for e in model.stream(
                [{"role": "user", "content": "hi"}], tools.ollama_specs()
            )
        ]

    events = asyncio.run(go())
    assert "".join(e.text for e in events if e.kind == "token") == "Hello"
    assert events[2].tool_calls[0].name == "break_even"
    assert events[-1].kind == "done"
    body = seen["body"]
    assert (
        body["model"] == "qwen3:8b"
        and body["stream"] is True
        and body["think"] is False
    )
    assert body["options"]["num_ctx"] == 8192 and len(body["tools"]) == len(tools.TOOLS)


def test_ollama_stream_drops_stray_think_markers():
    def handler(request):
        return httpx.Response(
            200,
            content=_ndjson(
                {"message": {"content": "</think>"}, "done": False},
                {"message": {"content": "Plan"}, "done": False},
                {"message": {"content": ""}, "done": True},
            ),
        )

    async def go():
        return [e async for e in _mock_chat(handler).stream([], None)]

    events = asyncio.run(go())
    assert [e.text for e in events if e.kind == "token"] == ["Plan"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(200, content=_ndjson({"error": "model not found"})),
        httpx.Response(200, content=b"not json\n"),
    ],
)
def test_ollama_errors_become_model_unavailable(response):
    async def go():
        return [e async for e in _mock_chat(lambda request: response).stream([])]

    with pytest.raises(ModelUnavailable):
        asyncio.run(go())


def test_ollama_connection_failure_message_is_honest():
    def refuse(request):
        raise httpx.ConnectError("refused")

    async def go():
        return await _mock_chat(refuse).complete_json([], {"type": "object"})

    with pytest.raises(ModelUnavailable, match="not running"):
        asyncio.run(go())


def test_ollama_complete_json_sends_the_schema_as_format():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": '{"facts": []}'}})

    schema = extraction.Extraction.model_json_schema()
    out = asyncio.run(
        _mock_chat(handler).complete_json([{"role": "user", "content": "x"}], schema)
    )
    assert json.loads(out) == {"facts": []}
    assert seen["body"]["format"] == schema and seen["body"]["stream"] is False
    # Without a limit a repeating answer holds the model until the request times out.
    assert seen["body"]["options"]["num_predict"] == 4096


def test_ollama_complete_json_tries_once_more_after_a_server_error():
    answers = [
        httpx.Response(500),
        httpx.Response(200, json={"message": {"content": "{}"}}),
    ]
    model = _mock_chat(lambda request: answers.pop(0))
    assert asyncio.run(model.complete_json([], {"type": "object"})) == "{}"
    broken = _mock_chat(lambda request: httpx.Response(500))
    with pytest.raises(ModelUnavailable):
        asyncio.run(broken.complete_json([], {"type": "object"}))


def _apply(db_session, client, items, text, asked=None):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    result = extraction.apply(
        db_session,
        sid,
        user.id,
        uuid.uuid4(),
        text,
        extraction.Extraction.model_validate({"facts": items}),
        asked,
    )
    db_session.commit()
    return sid, result


def test_a_rent_can_never_be_filed_as_the_budget(client, db_session):
    message = "We'll sell to office workers, and rent is around 25k a month."
    sid, result = _apply(
        db_session,
        client,
        [fact("budget_inr", "25000", "rent is around 25k a month")],
        message,
    )
    assert result.rejected == 1 and not result.written
    assert memory.current_fact(db_session, sid, "budget_inr") is None


def test_amount_must_appear_in_the_quote_and_the_right_one_is_used(client, db_session):
    message = "My budget is 3 lakh and rent is about 25k a month."
    sid, result = _apply(
        db_session,
        client,
        [
            fact("budget_inr", "3 lakh", "My budget is 3 lakh"),
            fact("rent_inr", "25k", "rent is about 25k a month"),
            fact(
                "price_inr", "9 lakh", "My budget is 3 lakh"
            ),  # figure not in the quote
        ],
        message,
    )
    assert {f.key: f.value for f in result.written} == {
        "budget_inr": "300000",
        "rent_inr": "25000",
    }
    assert result.rejected == 1


def test_a_quote_joined_from_two_sentences_is_cut_back_to_what_the_user_wrote(
    client, db_session
):
    message = (
        "I have 3 lakh and rent is about 25000 a month. I charge 120 per seat-hour. "
        "Is 3 lakh enough?"
    )
    joined = "I have 3 lakh and rent is about 25000 a month. Is 3 lakh enough?"
    sid, result = _apply(
        db_session,
        client,
        [fact("budget_inr", "3 lakh", joined), fact("price_inr", "9999", joined)],
        message,
    )
    assert {f.key: f.value for f in result.written} == {"budget_inr": "300000"}
    assert result.rejected == 1  # a figure that is in no sentence of the message


def test_a_bare_answer_to_a_money_question_counts_as_the_budget(client, db_session):
    sid, result = _apply(
        db_session,
        client,
        [fact("budget_inr", "5 lakh", "make that 5 lakh")],
        "No wait, make that 5 lakh.",
        asked="How much money can you start with?",
    )
    assert [f.value for f in result.written] == ["500000"]


def test_a_model_that_repeats_one_item_many_times_writes_it_once(client, db_session):
    message = "I want to sell cold coffee."
    items = [fact("idea", "cold coffee", "sell cold coffee")] * 12
    sid, result = _apply(db_session, client, items, message)
    assert [f.key for f in result.written] == ["idea"]
    assert memory.current_fact(db_session, sid, "idea").version == 1


def test_the_extraction_prompt_shows_key_names_but_not_stored_values(
    client, db_session
):
    sid = uuid.UUID(venture(client))
    client.put(f"/api/v1/startups/{sid}/memory/budget_inr", json={"value": "300000"})
    facts = memory.current_facts(db_session, sid)
    prompt = extraction._user_prompt("hello", facts, None)
    assert "budget_inr" in prompt and "300000" not in prompt


def test_the_model_cannot_file_the_users_own_figure_as_its_assumption(
    client, db_session
):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(
        db=db_session,
        startup_id=sid,
        user=user,
        can_write=True,
        user_text="Imagine we got 20 lakh in seed money. Do not record it.",
    )
    own = {"key": "budget_inr", "value": "2000000"}
    refused = asyncio.run(tools.execute(ctx, "suggest_assumption", own))
    assert "not recorded" in refused.output.summary
    mine = {"key": "rent_inr", "value": "35000", "reason": "typical"}
    refused = asyncio.run(tools.execute(ctx, "suggest_assumption", mine))
    assert "not recorded" in refused.output.summary
    # Without "do not record it", a figure the model proposes itself is recorded, as an
    # unverified assumption.
    ctx.user_text = "What rent should I plan for?"
    kept = asyncio.run(tools.execute(ctx, "suggest_assumption", mine))
    assert "unverified assumption" in kept.output.summary


def test_a_message_asking_not_to_save_or_giving_only_an_example_saves_nothing():
    from app.assistant import intent

    assert intent.asks_not_to_save("Say a licence cost 3 lakh. Please don't keep it.")
    assert intent.asks_not_to_save("It must not be stored.")
    assert intent.asks_not_to_save("Hives cost 5500, but keep that between us.")
    assert intent.asks_not_to_save("It was 5500; don't note it.")
    assert not intent.asks_not_to_save("I don't want to put in more than 2 lakh.")
    assert not intent.asks_not_to_save("We split it between us, two partners.")
    assert not intent.asks_not_to_save("My rent is 25000 and I want to keep costs low.")
    # "No need to ask" is about asking; the instruction is to save.
    assert not intent.asks_not_to_save("No need to ask me, just save it: rent is 9000.")
    assert not intent.asks_not_to_save("Don't bother asking; go ahead and save it.")
    assert intent.asks_not_to_save("Don't share, store or publish my rent.")
    assert intent.asks_not_to_save("Please do not just save it.")
    assert intent.asks_not_to_save("Don't save it, just note it for yourself.")
    # It is an instruction, so the model is asked what to do with it.
    assert intent.asks_for_something("No need to ask me, just save it: a 9 m room.")
    # A cue in a different sentence or clause from the figure still covers the message.
    assert intent.asks_not_to_save("Just an example, a licence is 3 lakh.")


def test_a_plain_statement_of_money_is_saved_even_when_the_model_returns_nothing(
    client, db_session
):
    from app.assistant import extraction

    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    outcome = extraction.apply(
        db_session,
        sid,
        user.id,
        uuid.uuid4(),
        "I can put 4 lakh into the tiffin mess.",
        extraction.Extraction(),
    )
    assert [(f.key, f.value) for f in outcome.written] == [("budget_inr", "400000")]
    # A what-if or an instruction not to keep it saves nothing.
    for message in (
        "What if I could put 9 lakh into it?",
        "I have 9 lakh. Just an example, please don't keep it.",
    ):
        none = extraction.apply(
            db_session, sid, user.id, uuid.uuid4(), message, extraction.Extraction()
        )
        assert none.written == []


@pytest.mark.parametrize(
    "message, quote, value, saved",
    [
        # What a customer pays is a price, whatever key the model chose.
        (
            "A resort pays 20000 a month.",
            "A resort pays 20000 a month",
            "20000",
            [("price_inr", "20000")],
        ),
        (
            "My cost per shop is 40 a month.",
            "My cost per shop is 40 a month",
            "40",
            [("cost_per_sale_inr", "40")],
        ),
        # All the monthly costs together are not the rent.
        (
            "My monthly costs are 24,000.",
            "My monthly costs are 24,000",
            "24000",
            [("monthly_costs_inr", "24000")],
        ),
        # The model garbled the figure while copying: the person's own sentence counts.
        (
            "We pay 15000 a month in rent.",
            "We pay 1500,000 a month in rent",
            "15000",
            [("rent_inr", "15000")],
        ),
        # A figure the person never wrote is still refused.
        (
            "We pay 15000 a month in rent.",
            "We pay 16000 a month in rent",
            "16000",
            [],
        ),
    ],
)
def test_rent_is_filed_from_the_persons_own_sentence(
    client, db_session, message, quote, value, saved
):
    from app.assistant import extraction

    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    item = extraction.ExtractedFact(key="rent_inr", value=value, quote=quote)
    outcome = extraction.apply(
        db_session,
        sid,
        user.id,
        uuid.uuid4(),
        message,
        extraction.Extraction(facts=[item]),
    )
    assert [(f.key, f.value) for f in outcome.written] == saved


def test_a_silent_model_after_a_tool_still_reports_what_ran(client, use_model):
    scenario = call(
        "monthly_revenue_scenario",
        track="physical_local",
        price_per_unit=80,
        unit_count=100,
        operating_days_per_week=6,
    )
    use_model(FakeModel(routes=[["finance"]], rounds=[[scenario], [], [], []]))
    sid = venture(client)
    events = say(
        client,
        conversation(client, sid),
        "what could a cafe earn at 80 a cup with 100 customers a day, 6 days a week?",
    )
    assert events[-1]["type"] == "done"
    assert "".join(e["text"] for e in events if e["type"] == "token").strip()


def test_a_finance_update_shows_its_effect_and_saves_only_when_approved(
    client, use_model
):
    label = {"words": "", "what": "money available", "how": "becomes"}
    use_model(
        FakeModel(
            extractions=[{"facts": [], "skipped": []}, {"figure_0": label}],
            routes=[["finance"]],
        )
    )
    sid = venture(client)
    plan = f"/api/v1/startups/{sid}/finance"
    inputs = {
        "price_per_unit": 200,
        "variable_cost_per_unit": 80,
        "units_per_month": 900,
        "opening_cash": 2000000,
        "monthly_fixed_costs": [{"name": "Rent", "amount": 60000}],
        "one_time_costs": [{"name": "Kitchen", "amount": 500000}],
    }
    assert client.put(plan, json={"inputs": inputs}).status_code == 200
    cid = conversation(client, sid)
    events = say(client, cid, "I now have 24 lakh, not 20 lakh. Update my plan.")
    record = next(e for e in events if e["type"] == "tool" and e["call"]["name"] == "update_finance")["call"]  # fmt: skip
    assert record["status"] == "needs_approval" and "₹24,00,000" in record["summary"]
    cash = lambda: client.get(plan).json()["document"]["inputs"]["opening_cash"]  # noqa: E731
    assert cash() == 2000000
    url = f"/api/v1/conversations/{cid}/approvals/{record['call_id']}"
    assert client.post(url, json={"approve": True}).status_code == 200
    assert cash() == 2400000


def test_a_reply_follows_the_script_of_the_message():
    assert chat._script_of("என்னிடம் 2 லட்சம் ரூபாய் உள்ளது") == "Tamil"
    assert chat._script_of("మొదట ఏమి చేయాలి?") == "Telugu"
    assert chat._script_of("मेरे पास 2 लाख हैं") == "Hindi"
    assert chat._script_of("Sell இட்லி near the station, how much?") is None
    assert chat._script_of("2 + 2") is None


def test_a_cost_saved_from_this_message_is_not_counted_twice(client, db_session):
    from app.assistant import extraction, money

    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    said = "My monthly costs are 24,000. How many visits to break even at 600?"
    item = extraction.ExtractedFact(
        key="rent_inr", value="24000", quote="My monthly costs are 24,000"
    )
    extraction.apply(
        db_session, sid, user.id, uuid.uuid4(), said, extraction.Extraction(facts=[item])
    )
    assert money.sources(db_session, sid, said, [said]).recorded == []
    later = money.sources(db_session, sid, "What is left at 40 visits?", [said])
    assert [r[1] for r in later.recorded] == [24000]


def test_the_status_says_why_the_model_cannot_answer(client, monkeypatch):
    """From an audit: a switched-off assistant claimed its free allowance was used up."""
    monkeypatch.setattr(settings, "ai_provider", "hosted")
    monkeypatch.setattr(settings, "disable_external_ai", True)
    status = client.get("/api/v1/assistant/status").json()
    assert (status["available"], status["reason"]) == (False, "off")
    monkeypatch.setattr(settings, "disable_external_ai", False)
    monkeypatch.setattr(settings, "ai_reasoning_mode", "auto")
    monkeypatch.setattr(hosted, "used_up", lambda: True)
    assert client.get("/api/v1/assistant/status").json()["reason"] == "used_up"
