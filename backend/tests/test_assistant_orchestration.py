"""Planning, tool restriction, honest handling of unbuilt capabilities, reply checks and the
durable record of each turn (with a scripted model)."""

import asyncio
import uuid
from dataclasses import replace

import pytest
from app.assistant import chat, memory, orchestrator, tools
from app.assistant.llm import ModelEvent, ModelUnavailable, ToolCall
from app.models.analysis import Analysis
from app.models.assistant import Conversation, Message, Run
from app.models.user import User
from app.services.auth_service import utcnow
from sqlalchemy import func, select
from test_support import (
    STARTUP,
    FakeModel,
    call,
    conversation,
    memory_of,
    say,
    text,
    venture,
)

CORE = set(orchestrator.CORE_TOOLS)
# The ledger is filled in and run by the turn itself, never offered to the model.
FINANCE = set(orchestrator.CAPABILITIES["finance"].tools) - {"money_statement"}


def step_names(events):
    return [e["name"] for e in events if e["type"] == "step"]


def offered(model, round_index=0):
    """The names of the tools the model was offered in a given stream call."""
    return {s["function"]["name"] for s in model.stream_calls[round_index][1] or []}


# --- the plan -------------------------------------------------------------------------------


def test_plan_allows_only_the_tools_a_message_needs():
    assert set(orchestrator.make_plan([]).tools) == CORE
    finance = orchestrator.make_plan(["finance"])
    assert set(finance.tools) - {
        "money_statement"
    } == CORE | FINANCE and finance.capabilities == ["finance"]
    strategy = orchestrator.make_plan(["strategy", "strategy"])
    assert strategy.capabilities == ["strategy"]
    assert "venture_analysis_summary" in strategy.tools


# Offered only when a saved product or app is being changed, so not part of a general turn.
NEEDS_A_SAVED_DESIGN = {"edit_product", "edit_software"}


def test_unreadable_routing_falls_back_to_every_working_tool_and_says_so():
    plan = orchestrator.make_plan(None)
    assert plan.fallback
    assert set(plan.tools) == set(tools.TOOLS) - NEEDS_A_SAVED_DESIGN
    assert "every tool is allowed" in plan.describe()


@pytest.fixture
def network_not_built(monkeypatch):
    """Every capability is built today; this marks one unbuilt to test that path."""
    unbuilt = replace(
        orchestrator.CAPABILITIES["network"],
        available=False,
        unavailable_reason="not built in this test",
    )
    monkeypatch.setitem(orchestrator.CAPABILITIES, "network", unbuilt)


def test_capabilities_that_are_not_built_are_never_given_tools_and_are_named_as_missing(
    network_not_built,
):
    plan = orchestrator.make_plan(["finance", "network", "nonsense"])
    assert plan.capabilities == ["finance"] and plan.unavailable == ["network"]
    assert "Not built yet: Network" in plan.describe()
    note = orchestrator.plan_note(plan)
    assert "not built yet" in note and "Network" in note and "Do not pretend" in note
    # A single available capability adds its action hint and nothing about missing ones.
    finance_note = orchestrator.plan_note(orchestrator.make_plan(["finance"]))
    assert "Never do arithmetic" in finance_note and "not built" not in finance_note
    assert orchestrator.CAPABILITIES["network"].tools[0] not in plan.tools


def test_every_capability_marked_available_has_registered_tools():
    for capability in orchestrator.CAPABILITIES.values():
        assert capability.available and capability.tools
        assert set(capability.tools) <= set(tools.TOOLS)
    for key, capability in orchestrator.CAPABILITIES.items():
        assert capability.available == bool(capability.tools), key
        assert all(t in tools.TOOLS for t in capability.tools)


# --- adapting to a correction ---------------------------------------------------------------


def _fact(db, sid, key, value, provenance="user_provided"):
    return memory.write_fact(
        db, uuid.UUID(sid), key, value, provenance=provenance, user_id=None
    ).fact


def test_a_correction_marks_earlier_calculations_as_possibly_outdated(
    client, db_session
):
    sid = venture(client)
    first = _fact(db_session, sid, "budget_inr", "300000")
    calc = _fact(db_session, sid, "break_even", "about 800 sales", "calculated")
    second = _fact(db_session, sid, "budget_inr", "400000")
    model_note, user_note = orchestrator.adaptation(
        [second], {first.key: first.value}, [calc]
    )
    assert "budget_inr: 300000 -> 400000" in user_note
    assert "break_even" in user_note and "may be out of date" in user_note
    assert "recompute with the tools" in model_note
    # A first-time answer is not a correction.
    assert orchestrator.adaptation([first], {}, [calc]) == ("", "")


# --- checking the reply ---------------------------------------------------------------------


def test_figures_are_traced_to_what_the_user_or_a_tool_supplied():
    supplied = orchestrator.supplied_numbers(
        ["I have 3 lakh and rent is 25k", "Monthly revenue: expected Rs.187,000."]
    )
    reply = (
        "Your ₹3,00,000 budget covers about ₹1.9 lakh of setup beside ₹25,000 rent, "
        "and you might sell 120 cups at ₹50."
    )
    # ₹50 is the only money figure nobody supplied.
    assert orchestrator.untraced_figures(reply, supplied) == ["₹50"]
    assert orchestrator.untraced_figures("Step 3 takes 2 weeks.", supplied) == []
    assert orchestrator.untraced_figures("Rent is ₹12,000, deposit ₹60k", supplied) == [
        "₹12,000",
        "₹60k",
    ]
    assert orchestrator.figure_note([]) == ""
    assert "Not from your answers" in orchestrator.figure_note(["₹50"])


# --- a full turn ----------------------------------------------------------------------------


def test_a_finance_question_plans_runs_checks_and_records_every_step(client, use_model):
    model = use_model(
        FakeModel(
            routes=[["finance"]],
            rounds=[
                [
                    call(
                        "break_even",
                        fixed_monthly_costs=60000,
                        price_per_unit=120,
                        variable_cost_per_unit=45,
                    )
                ],
                [text("You need about 800 sales a month, roughly ₹96,000 of revenue.")],
            ],
        )
    )
    sid = venture(client)
    cid = conversation(client, sid)
    events = say(client, cid, "break even at 120 a cup, 45 to make, 60000 fixed?")

    assert step_names(events) == [
        "understand",
        "plan",
        "tool:saved_plans",
        "tool:break_even",
        "present",
        "validate",
        "persist",
    ]
    plan = next(e for e in events if e.get("name") == "plan")
    assert plan["detail"] == "Finance"
    assert offered(model) == CORE | FINANCE
    validate = next(e for e in events if e.get("name") == "validate")
    assert validate["status"] == "done"
    assert not [e for e in events if e["type"] == "note"]

    detail = client.get(f"/api/v1/conversations/{cid}").json()
    reply = detail["messages"][-1]
    assert reply["run"]["status"] == "completed"
    assert reply["run"]["plan"]["capabilities"] == ["finance"]
    assert [s["name"] for s in reply["run"]["steps"]] == step_names(events)
    assert detail["messages"][0]["run"] is None  # only assistant messages carry a run


def test_a_strategy_question_reads_the_saved_analysis_even_if_the_model_does_not_ask(
    client, use_model
):
    model = use_model(
        FakeModel(
            routes=[["strategy"]],
            rounds=[[text("I have no saved analysis to read yet.")]],
        )
    )
    sid = venture(client)
    cid = conversation(client, sid)
    events = say(client, cid, "What did my saved idea analysis say about risks?")

    assert step_names(events)[:3] == [
        "understand",
        "plan",
        "tool:venture_analysis_summary",
    ]
    ran = next(e for e in events if e["type"] == "tool")["call"]
    assert ran["name"] == "venture_analysis_summary" and ran["status"] == "ok"
    # The model saw the result before it wrote anything.
    shown = [m for m in model.stream_calls[0][0] if m["role"] == "tool"]
    assert shown and "No idea analysis" in shown[0]["content"]
    reply = client.get(f"/api/v1/conversations/{cid}").json()["messages"][-1]
    assert reply["run"]["plan"]["prefetch"] == ["venture_analysis_summary"]


def test_a_message_that_needs_no_specialist_runs_no_prefetched_tool(client, use_model):
    use_model(FakeModel(routes=[[]], rounds=[[text("Noted.")]]))
    events = say(client, conversation(client, venture(client)), "Rent is 25k a month.")
    assert not [e for e in events if e["type"] == "tool"]


def test_a_tool_outside_the_plan_is_refused_even_if_the_model_asks_for_it(
    client, use_model
):
    model = use_model(
        FakeModel(
            routes=[[]],
            rounds=[
                [
                    call(
                        "break_even",
                        fixed_monthly_costs=1,
                        price_per_unit=2,
                        variable_cost_per_unit=1,
                    )
                ],
                [text("Okay.")],
            ],
        )
    )
    sid = venture(client)
    events = say(client, conversation(client, sid), "just telling you about my idea")
    assert offered(model) == CORE  # the model was not even offered the finance tools
    record = next(e for e in events if e["type"] == "tool")["call"]
    assert (
        record["status"] == "error"
        and "not part of this turn's plan" in record["error"]
    )
    assert "break_even" not in memory_of(client, sid)  # and nothing was calculated


def test_asking_for_something_not_built_is_answered_honestly(
    client, use_model, network_not_built
):
    model = use_model(
        FakeModel(routes=[["network"]], rounds=[[text("Not available yet.")]])
    )
    sid = venture(client)
    events = say(client, conversation(client, sid), "find me a mentor in Chennai")
    plan = next(e for e in events if e.get("name") == "plan")
    assert plan["detail"] == "No specialist capability needed. Not built yet: Network"
    system = model.stream_calls[0][0][0]["content"]
    assert "not built yet" in system and "Do not pretend" in system
    assert offered(model) == CORE


def test_a_plain_statement_is_not_routed_so_it_cannot_trigger_research(
    client, use_model
):
    # If the model were asked, this script would send the turn to Research.
    model = use_model(FakeModel(routes=[["research"]], rounds=[[text("Noted.")]]))
    sid = venture(client)
    events = say(
        client, conversation(client, sid), "Our competitors charge around 120 per cup."
    )
    plan = next(e for e in events if e.get("name") == "plan")
    assert plan["detail"] == "No specialist capability needed"
    assert offered(model) == CORE
    assert model.routes == [["research"]]  # the routing call was never made


def test_unreadable_routing_does_not_block_the_turn(client, use_model):
    model = use_model(FakeModel(routes=["not json at all"], rounds=[[text("Hi.")]]))
    sid = venture(client)
    events = say(client, conversation(client, sid), "Help me plan this.")
    assert events[-1]["type"] == "done"
    assert offered(model) == set(tools.TOOLS) - NEEDS_A_SAVED_DESIGN - {
        "money_statement"
    }
    plan = next(e for e in events if e.get("name") == "plan")
    assert "every tool is allowed" in plan["detail"]


def test_a_figure_nobody_supplied_is_flagged_and_the_flag_is_kept(client, use_model):
    use_model(
        FakeModel(
            routes=[[]],
            rounds=[
                [
                    text(
                        "With ₹3 lakh you could cover ₹12,000 of monthly rent and "
                        "₹80,000 of equipment."
                    )
                ]
            ],
        )
    )
    sid = venture(client)
    cid = conversation(client, sid)
    events = say(client, cid, "I have 3 lakh to start a cafe")
    validate = next(e for e in events if e.get("name") == "validate")
    assert validate["status"] == "flagged" and "2 figure(s)" in validate["detail"]
    note = next(e for e in events if e["type"] == "note")["text"]
    assert "₹12,000" in note and "₹80,000" in note and "₹3 lakh" not in note
    stored = client.get(f"/api/v1/conversations/{cid}").json()["messages"][-1]["run"]
    assert stored["notes"] == [note]
    # No uncalculated figure survives in what the person reads or in what is stored.
    shown = next(e for e in events if e["type"] == "replace")["text"]
    assert "₹12,000" not in shown and "₹80,000" not in shown
    assert (
        "₹12,000"
        not in client.get(f"/api/v1/conversations/{cid}").json()["messages"][-1][
            "content"
        ]
    )


def test_redacting_a_figure_leaves_the_rest_of_the_reply():
    out = orchestrator.redact_figures("Rent ₹12,000, deposit ₹60k", ["₹12,000"])
    assert out == "Rent [figure not calculated], deposit ₹60k"


def test_an_invented_figure_is_not_excused_by_saving_it_as_an_assumption(
    client, db_session, use_model
):
    sid = venture(client)
    memory.write_fact(
        db_session,
        uuid.UUID(sid),
        "rent_inr",
        "12000",
        provenance="assumption",
        user_id=None,
        from_model=True,
    )
    use_model(FakeModel(routes=[[]], rounds=[[text("Rent is about ₹12,000.")]]))
    events = say(client, conversation(client, sid), "what about rent?")
    assert any(e["type"] == "note" for e in events)


def test_a_correction_is_noted_and_the_model_is_told_to_recompute(client, use_model):
    model = use_model(
        FakeModel(
            extractions=[
                {
                    "facts": [
                        {
                            "key": "budget_inr",
                            "value": "3 lakh",
                            "quote": "I have 3 lakh",
                            "kind": "fact",
                        }
                    ],
                    "skipped": [],
                },
                {
                    "facts": [
                        {
                            "key": "budget_inr",
                            "value": "4 lakh",
                            "quote": "my budget is 4 lakh",
                            "kind": "fact",
                        }
                    ],
                    "skipped": [],
                },
            ],
            rounds=[[text("Noted.")], [text("Updated.")]],
        )
    )
    sid = venture(client)
    cid = conversation(client, sid)
    say(client, cid, "I have 3 lakh")
    events = say(client, cid, "Actually my budget is 4 lakh, not 3.")
    adapt = next(e for e in events if e.get("name") == "adapt")
    assert "budget_inr: 300000 -> 400000" in adapt["detail"]
    assert [e["text"] for e in events if e["type"] == "note"] == [adapt["detail"]]
    system = model.stream_calls[1][0][0]["content"]
    assert "Corrected: budget_inr: 300000 -> 400000" in system
    assert step_names(events)[:3] == ["understand", "adapt", "plan"]


# --- the durable record ---------------------------------------------------------------------


def test_a_model_failure_leaves_an_error_run_not_a_running_one(client, db_session):
    sid = venture(client)
    cid = conversation(client, sid)
    events = say(client, cid, "hello")  # no model override: inference is off in tests
    assert events[-1]["code"] == "model_unavailable"
    db_session.expire_all()
    run = db_session.scalars(select(Run)).one()
    assert run.status == "failed" and run.finished_at is not None
    assert [s["name"] for s in run.steps][-2:] == ["error", "persist"]
    assert run.assistant_message_id is not None


def test_a_stopped_server_leaves_a_running_run_that_is_closed_at_the_next_start(
    client, db_session
):
    sid = venture(client)
    cid = uuid.UUID(conversation(client, sid))
    conv = db_session.get(Conversation, cid)
    user_message = chat.add_message(db_session, conv, "user", "What should I do first?")
    recorder = orchestrator.RunRecorder(db_session, cid, user_message.id)
    assert db_session.scalars(select(Run)).one().status == "pending"
    recorder.start()
    recorder.step("understand", "done", "0 item(s) remembered")
    assert db_session.scalars(select(Run)).one().status == "running"

    assert chat.reconcile_interrupted_runs(db_session) == 1
    assert chat.reconcile_interrupted_runs(db_session) == 0  # nothing left to close

    db_session.expire_all()
    run = db_session.scalars(select(Run)).one()
    assert run.status == "interrupted" and run.finished_at is not None
    assert run.steps[-1]["name"] == "interrupted"
    detail = client.get(f"/api/v1/conversations/{cid}").json()
    reply = detail["messages"][-1]
    assert reply["status"] == "error" and "Resume" in reply["content"]
    assert reply["run"]["status"] == "interrupted"


def test_cancelling_records_a_cancelled_run(client, db_session):
    class Slow(FakeModel):
        async def stream(self, messages, tools_=None):
            for word in ("one ", "two ", "three "):
                yield text(word)
                await asyncio.sleep(0)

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
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=db_session.get_bind())
    turn = chat.TurnInput(conv.id, user_id, "go", can_write=True)

    async def go():
        async for event in chat.run_turn(factory, Slow(), turn):
            if event["type"] == "token" and event["text"] == "two ":
                chat.ACTIVE_TURNS[conv.id].set()

    asyncio.run(go())
    db_session.expire_all()
    run = db_session.scalars(select(Run)).one()
    assert run.status == "cancelled" and run.finished_at is not None


def test_deleting_a_conversation_deletes_its_runs(client, db_session, use_model):
    use_model(FakeModel(rounds=[[text("Hi.")]]))
    sid = venture(client)
    cid = conversation(client, sid)
    say(client, cid, "hello")
    assert db_session.scalar(select(func.count(Run.id))) == 1
    assert client.delete(f"/api/v1/conversations/{cid}").status_code == 204
    db_session.expire_all()
    assert db_session.scalar(select(func.count(Run.id))) == 0
    assert db_session.scalar(select(func.count(Message.id))) == 0


def test_runs_follow_conversation_privacy(make_user_client, use_model):
    use_model(FakeModel(rounds=[[text("Hi.")]]))
    alice = make_user_client("alice@example.com")
    mallory = make_user_client("mallory@example.com")
    cid = conversation(alice, venture(alice))
    say(alice, cid, "hello")
    assert alice.get(f"/api/v1/conversations/{cid}").json()["messages"][-1]["run"]
    assert mallory.get(f"/api/v1/conversations/{cid}").status_code == 404


# --- capabilities ---------------------------------------------------------------------------


def test_capabilities_list_says_which_are_built(client, anonymous_client):
    assert anonymous_client.get("/api/v1/assistant/capabilities").status_code == 401
    rows = client.get("/api/v1/assistant/capabilities").json()
    assert [r["key"] for r in rows] == [
        "strategy",
        "finance",
        "research",
        "design",
        "network",
        "execution",
    ]
    status = {r["key"]: r["available"] for r in rows}
    assert status == {
        "strategy": True,
        "finance": True,
        "research": True,
        "design": True,
        "network": True,
        "execution": True,
    }
    assert all(r["unavailable_reason"] == "" for r in rows if r["available"])


# --- the Strategy tool ----------------------------------------------------------------------


def _analysis(db, startup_id, **fields):
    now = utcnow()
    row = Analysis(
        startup_id=startup_id,
        status="COMPLETED",
        created_at=now,
        updated_at=now,
        **fields,
    )
    db.add(row)
    db.commit()
    return row


def _run_tool(db, sid, can_write=True):
    user = db.scalar(select(User))
    ctx = tools.ToolContext(db=db, startup_id=sid, user=user, can_write=can_write)
    return asyncio.run(tools.execute(ctx, "venture_analysis_summary", {}))


def test_calculator_inputs_the_user_never_gave_are_reported():
    supplied = orchestrator.supplied_numbers(["Price is 499, rent 25,000, 6 days"])
    args = {"price_per_unit": 499, "unit_count": 100, "days": 6, "fixed": [24_000]}
    assert orchestrator.untraced_inputs(args, supplied) == ["100"]
    assert orchestrator.untraced_inputs({"price_per_unit": 499}, supplied) == []


def test_a_total_of_the_users_own_figures_is_not_an_invented_input():
    supplied = orchestrator.supplied_numbers(["Rent is 15000 and a helper costs 9000"])
    assert orchestrator.untraced_inputs({"fixed": [24_000]}, supplied) == []
    assert orchestrator.untraced_inputs({"fixed": [40_000]}, supplied) == ["40000"]


def test_loose_strategy_claims_are_read_as_assumptions_unless_labelled():
    claims = tools.StrategyInput(
        target_customer="Farmers",
        problem="Water waste",
        offer="A sensor",
        differentiation="Cheap",
        business_model="Sell sensors",
        assumptions=[
            "Farmers will adopt it",
            {"value": "Costs under 1000", "basis": "Based on the prototype"},
            {"text": "Lab built it", "basis": "user_said"},
            {"value": 5555, "basis": None},
        ],
    ).assumptions
    assert [c.basis for c in claims] == ["assumption"] * 2 + ["user_said", "assumption"]
    assert claims[1].text == "Costs under 1000"


def test_strategy_tool_reports_only_what_the_saved_analysis_contains(
    client, db_session
):
    sid = uuid.UUID(venture(client))
    empty = _run_tool(db_session, sid)
    assert (
        empty.status == "ok" and "No idea analysis has been run" in empty.output.summary
    )

    _analysis(
        db_session,
        sid,
        industry_prediction={
            "predicted_industry": "food service",
            "is_uncertain": False,
        },
        funding_assessment={"overall_score": 41.6, "level": "developing"},
        student3_outputs={
            "ranked_actions": [
                {"title": "Talk to 20 students"},
                {"title": "Price a pilot"},
            ],
            "risks": [{"title": "Thin margins", "severity": "high"}],
        },
    )
    result = _run_tool(
        db_session, sid, can_write=False
    )  # read-only: a viewer may use it
    summary = result.output.summary
    assert "classifier guessed the industry: food service" in summary
    assert "a model claim, not verified" in summary and "42 out of 100" in summary
    assert "not a chance of success" in summary
    assert "Talk to 20 students; Price a pilot" in summary
    assert "Thin margins (high)" in summary
    assert result.output.evidence and tools.TOOLS["venture_analysis_summary"].read_only


def test_strategy_tool_does_not_state_an_industry_the_classifier_was_unsure_of(
    client, db_session
):
    sid = uuid.UUID(venture(client))
    _analysis(
        db_session,
        sid,
        industry_prediction={"predicted_industry": "healthcare", "is_uncertain": True},
    )
    summary = _run_tool(db_session, sid).output.summary
    assert "unsure which industry" in summary and "healthcare" not in summary


def test_strategy_tool_never_reads_another_ventures_analysis(client, db_session):
    mine = uuid.UUID(venture(client))
    other = uuid.UUID(venture(client))
    _analysis(
        db_session,
        other,
        funding_assessment={"overall_score": 90, "level": "strong"},
    )
    assert "No idea analysis" in _run_tool(db_session, mine).output.summary


def test_a_provider_outage_mid_turn_is_recorded_like_any_other_failure(
    client, db_session, use_model
):
    class Down(FakeModel):
        async def stream(self, messages, tools_=None):
            raise ModelUnavailable("The local model server (Ollama) is not running.")
            yield  # pragma: no cover - makes this an async generator

    use_model(Down(routes=[["finance"]]))
    sid = venture(client)
    events = say(client, conversation(client, sid), "break even?")
    assert events[-1]["code"] == "model_unavailable"
    assert "plan" in step_names(events) and step_names(events)[-1] == "persist"
    db_session.expire_all()
    assert db_session.scalars(select(Run)).one().status == "failed"


def test_explicit_research_request_is_kept_when_the_model_routes_only_strategy():
    asked = "Find papers on soil sensors and tell me what to do first."
    routed = asyncio.run(orchestrator.route(FakeModel(routes=[["strategy"]]), asked))
    assert routed == ["research", "strategy"]  # evidence before the plan
    plan = orchestrator.make_plan(routed)
    assert "Research -> Strategy" in orchestrator.plan_note(plan)


def test_a_question_about_the_assistant_itself_asks_for_no_capability():
    # The model would route this to several capabilities; the rule keeps it from being asked.
    model = FakeModel(routes=[["strategy", "execution"]])
    for asked in (
        "Which of the six areas can you help me with?",
        "What can you help me with?",
    ):
        assert asyncio.run(orchestrator.route(model, asked)) == []
    # A cue for real work still wins.
    mixed = "What can you help me with? Is 3 lakh enough?"
    assert "finance" in asyncio.run(orchestrator.route(model, mixed))


def test_a_make_request_answered_in_prose_is_sent_back_for_its_tool():
    plan = orchestrator.make_plan(["design", "execution"])
    asked = "Design a storage cabinet with four shelves."
    assert "design_product" in (orchestrator.missing_action(plan, asked, set()) or "")
    # Once the tool was called, or when the user only asks a question, nothing is added.
    assert (
        orchestrator.missing_action(plan, asked, {"design_product"}) is not None
    )  # execution
    design_only = orchestrator.make_plan(["design"])
    assert orchestrator.missing_action(design_only, asked, {"design_product"}) is None
    assert (
        orchestrator.missing_action(design_only, "What can I design here?", set())
        is None
    )


def test_a_model_that_answers_with_nothing_is_asked_once_then_reported(
    client, use_model
):
    sid = venture(client)
    cid = conversation(client, sid)
    use_model(FakeModel(extractions=[{"facts": [], "skipped": []}], rounds=[[], []]))
    events = say(client, cid, "Hello there")
    assert events[-1]["type"] == "error" and events[-1]["code"] == "empty_reply"


def test_empty_tool_arguments_are_filled_once_from_the_tool_schema():
    filled = {
        "target_customer": "Final-year students",
        "problem": "No quiet place to study",
        "offer": "A study cafe",
        "differentiation": "Silent hours",
        "business_model": "Hourly seats",
    }
    model = FakeModel(extractions=[filled])
    repaired = asyncio.run(chat._repaired(model, [], ToolCall("draft_strategy", {})))
    assert repaired == filled
    # An unknown tool is left for `execute` to refuse, and valid arguments are untouched.
    unknown = ToolCall("no_such_tool", {})
    assert asyncio.run(chat._repaired(model, [], unknown)) == {}
    good = ToolCall("draft_strategy", filled)
    assert asyncio.run(chat._repaired(model, [], good)) == filled


def test_the_model_is_told_what_the_venture_is_so_it_does_not_ask_again(
    client, use_model
):
    sid = venture(client)
    cid = conversation(client, sid)
    model = use_model(FakeModel(routes=[[]], rounds=[[text("Hello.")]]))
    say(client, cid, "Hi, what should I know?")
    system = model.stream_calls[0][0][0]["content"]
    assert STARTUP["description"] in system
    assert "idea (what the business sells or does)" not in system


def test_web_addresses_nobody_supplied_are_flagged():
    reply = (
        "Try https://www.marketfinder.in/ or the page at www.example.org/info. "
        "Your own link https://shop.test/menu is fine."
    )
    sources = (
        "I sell from https://shop.test/menu and the tool said www.example.org/info"
    )
    assert orchestrator.untraced_links(reply, sources) == [
        "https://www.marketfinder.in/"
    ]
    assert "marketfinder" in orchestrator.figure_note(
        [], ["https://www.marketfinder.in/"]
    )


def test_a_numbered_list_after_a_word_ending_in_rs_is_not_a_money_figure():
    reply = (
        "Talk to the owners.\n2. Then call the tutors.\n3. Rs. 5000 and ₹50,000 count."
    )
    assert orchestrator.untraced_figures(reply, set()) == ["Rs. 5000", "₹50,000"]


def test_the_models_own_arithmetic_is_flagged_even_when_it_is_right():
    supplied = orchestrator.supplied_numbers(["15 clients at 3000 a month, rent 12000"])
    reply = "Revenue is Rs.45,000, not Rs.47,000."
    assert orchestrator.untraced_figures(reply, supplied) == ["Rs.45,000", "Rs.47,000"]


def test_a_tool_call_written_as_json_in_the_reply_is_found_for_allowed_tools_only():
    text = 'I will draft it. {"name": "design_layout", "arguments": {"brief": "salon"}} Done.'
    said, call = orchestrator.text_tool_call(text, {"design_layout"})
    assert call.name == "design_layout" and call.arguments == {"brief": "salon"}
    assert "{" not in said
    assert orchestrator.text_tool_call(text, {"break_even"}) is None
    assert orchestrator.text_tool_call("No braces {here}.", {"design_layout"}) is None


def test_a_make_request_still_answered_in_prose_after_one_nudge_forces_the_tool(
    client, use_model
):
    sid = venture(client)
    cid = conversation(client, sid)
    use_model(
        FakeModel(
            extractions=[{"facts": [], "skipped": []}],
            routes=[["execution"]],
            rounds=[[text("Here is a plan in words.")], [text("Still only words.")]],
        )
    )
    events = say(client, cid, "Draft a task plan for opening my pet clinic.")
    called = [e["call"]["name"] for e in events if e["type"] == "tool"]
    assert "edit_execution" in called
    # The words the draft replaces are taken back, or the answer would say everything twice.
    saved = client.get(f"/api/v1/conversations/{cid}").json()["messages"][-1]
    assert "in words" not in saved["content"] and "only words" not in saved["content"]


def test_the_tool_is_forced_after_the_model_only_reads_and_then_describes(
    client, use_model
):
    sid = venture(client)
    cid = conversation(client, sid)
    use_model(
        FakeModel(
            extractions=[{"facts": [], "skipped": []}],
            routes=[["execution"]],
            rounds=[
                [
                    ModelEvent(
                        "tool_calls", tool_calls=[ToolCall("execution_overview", {})]
                    )
                ],
                [text("There is no plan yet, so here is one in words.")],
                [text("Still only words.")],
            ],
        )
    )
    events = say(
        client, cid, "Make me a task plan with milestones for opening the clinic."
    )
    called = [e["call"]["name"] for e in events if e["type"] == "tool"]
    assert (
        called[-1] == "edit_execution"
    )  # after the overview the plan always reads first


def test_how_do_i_find_customers_is_strategy_even_when_the_model_routes_elsewhere():
    asked = "Give me a free way to find my first ten stalls."
    routed = asyncio.run(orchestrator.route(FakeModel(routes=[["execution"]]), asked))
    assert "strategy" in routed
    # A statement about customers is still not a request.
    told = "My customers are college students who get here by bus."
    assert asyncio.run(orchestrator.route(FakeModel(routes=[["strategy"]]), told)) == []


def test_a_layout_request_counts_as_asking_for_a_design():
    plan = orchestrator.make_plan(["design"])
    text = "Lay out a bookstore of 9 m by 6 m with shelves and a billing counter."
    assert orchestrator.missing_tools(plan, text, set())
    assert not orchestrator.missing_tools(plan, text, {"design_layout"})
    # Edits and polite requests count as requests; questions and "what if" do not.
    for request in ("Add two tables near the window", "Can you move the counter left?"):
        assert orchestrator.missing_tools(plan, request, set()), request
    for question in ("What if I remove the sofa?", "Can I add a mezzanine here?"):
        assert not orchestrator.missing_tools(plan, question, set()), question


def test_a_short_reply_is_read_with_the_messages_before_it():
    asked = [
        {"role": "user", "content": "Lay out a 6 by 5 metre cafe."},
        {"role": "assistant", "content": "Here is a layout. Want the counter moved?"},
    ]
    model = FakeModel(routes=[{"capabilities": ["design"], "wants_change": True}])
    got = asyncio.run(orchestrator.understand(model, "yes please", asked))
    assert got.capabilities == ["design"] and got.wants_change is True
    # The model saw the earlier exchange, so "yes" has something to refer to.
    assert "Want the counter moved?" in model.route_prompts[0][1]["content"]
    # An acknowledgement with nothing before it asks for nothing, and costs no model call.
    quiet = FakeModel()
    assert asyncio.run(orchestrator.understand(quiet, "ok thanks")).capabilities == []
    assert quiet.route_prompts == []


def test_the_models_reading_decides_whether_a_change_was_asked_for():
    plan = orchestrator.make_plan(["design"], wants_change=True)
    # Wording the verb list never knew: the model's judgement is what counts.
    assert orchestrator.missing_tools(plan, "Cafe mein do aur tables lagao", set())
    calm = orchestrator.make_plan(["design"], wants_change=False)
    assert not orchestrator.missing_tools(calm, "Add two tables near the window", set())


def test_sides_and_price_the_user_wrote_are_read_by_code_not_the_model():
    from app.assistant import extraction
    from app.services import design

    brief = design.Brief(width_m=20, depth_m=15)  # feet passed as metres
    fixed = tools._stated_sides("a 20 by 15 foot salon with 4 chairs", brief)
    assert (fixed.width_m, fixed.depth_m) == (6.1, 4.57)
    # The venture says square feet; the model carried the number over as square metres.
    metres = design.Brief(area_value=500, area_unit="sqm")
    assert tools._known_unit("A 500 square foot bakery", metres).area_unit == "sqft"
    assert tools._known_unit("A 900 sq ft shop", metres) is metres
    assert tools._stated_sides("a 6 x 5 m shop", design.Brief()).width_m == 6
    office = tools._stated_sides(
        "an office with six desks", design.Brief(venue="office")
    )
    assert office.seats == 6
    cafe = tools._stated_sides("Lay out a 6 m by 5 m cafe", design.Brief())
    assert (cafe.width_m, cafe.depth_m) == (6, 5)
    assert (
        tools._stated_sides("a big shop", brief) is brief
    )  # no stated sides: unchanged

    empty = extraction.Extraction()
    price = extraction._stated_price("It costs 60 to make and I sell at 250.", empty)
    assert [(f.key, f.value) for f in price] == [("price_inr", "250")]
    assert extraction._stated_price("nothing here", empty) == []

    held = extraction._stated_budget
    assert [f.value for f in held("The lab has been given 7 lakh.", empty)] == [
        "700000"
    ]
    assert (
        held("We have 40 chairs and I had 200 customers.", empty) == []
    )  # counts, not money


def test_a_drafted_task_is_cleaned_of_details_the_user_did_not_give():
    said = "plan my launch tasks; ask Priya to book the venue by 2026-03-01"
    item = {
        "title": "Book venue",
        "status": "not started",
        "priority": "urgent",
        "due": "2026-03-01",
        "assignee": "Founder",
        "milestone": "Launch",
    }
    assert tools._clean_item(item, said) == {
        "title": "Book venue",
        "status": "todo",
        "due": "2026-03-01",
    }
    assert "status" not in tools._clean_item({"status": "someday"}, said)


def test_an_order_is_a_request_even_when_the_model_reads_it_as_a_question():
    plan = orchestrator.make_plan(["execution"], wants_change=False)
    text = "Put together a milestone plan for the first release."
    assert orchestrator.missing_tools(plan, text, set()) == ["edit_execution"]
    assert not orchestrator.missing_tools(plan, "What should a plan include?", set())


def test_one_figure_beside_a_question_does_not_force_a_calculator():
    plan = orchestrator.make_plan(["finance"], wants_change=False)
    one = "My budget is 6 lakh. What is my break-even?"
    assert not orchestrator.missing_tools(plan, one, set())
    two = "It sells for 60 and costs 38. What is my break-even?"
    assert "break_even" in orchestrator.missing_tools(plan, two, set())


def test_a_what_if_with_one_figure_owes_the_what_if_calculator():
    plan = orchestrator.make_plan(["finance"], wants_change=False)
    assert orchestrator.missing_tools(plan, "What if I charge 90?", set()) == [
        "what_if"
    ]
    assert not orchestrator.missing_tools(plan, "What if I charge 90?", {"what_if"})
    # A plain question about the saved plan is answered from it.
    assert not orchestrator.missing_tools(
        plan, "My budget is 6 lakh, what is my break-even?", set()
    )


def test_instructing_the_app_to_plan_work_always_owes_tasks():
    # The small model often answers wants_change=false for these.
    plan = orchestrator.make_plan(["execution"], wants_change=False)
    for order in (
        "Split the renovation into tasks for me.",
        "Schedule the licence paperwork across January.",
    ):
        assert orchestrator.missing_tools(plan, order, set()) == ["edit_execution"]
    for lookup in ("Show me the overdue tasks.", "Which tasks are blocked?"):
        assert not orchestrator.missing_tools(plan, lookup, set())


def test_not_knowing_what_to_do_is_a_request_for_direction():
    model = FakeModel(routes=[[]])
    lost = "I make candles and I have no clue how to begin selling them."
    assert asyncio.run(orchestrator.understand(model, lost)).capabilities == [
        "strategy"
    ]
    unsure_of_a_fact = "I am not sure about my rent."
    assert not orchestrator.intent.is_unsure(unsure_of_a_fact)


def _entry(name, kind, amount, per, count=None):
    return {"name": name, "kind": kind, "amount": amount, "per": per, "count": count}


SUM = "22 students at 1800 a month, hall rent 15000 a month. What do I keep?"
STUDENTS = _entry("students", "income", 1800, "month", 22)
HALL = _entry("hall rent", "cost", 15000, "month")


def _ask(client, use_model, text, **script):
    model = use_model(FakeModel(routes=[["finance"]], **script))
    sid = venture(client)
    events = say(client, conversation(client, sid), text)
    done = client.get(f"/api/v1/conversations/{_conversation_of(client, sid)}").json()[
        "messages"
    ][-1]
    return model, sid, events, done["content"]


def _conversation_of(client, sid):
    return client.get(f"/api/v1/startups/{sid}/conversations").json()[0]["id"]


def test_a_sum_is_answered_by_the_ledger_and_not_by_the_model(client, use_model):
    model, sid, events, reply = _ask(
        client, use_model, SUM, ledgers=[{"entries": [STUDENTS, HALL]}]
    )
    assert reply.startswith("You keep ₹24,600 a month.")
    assert not model.stream_calls  # the model wrote none of it
    assert "24,600" in memory_of(client, sid)["monthly_statement"]["value"]


def test_a_cost_the_model_keeps_dropping_stops_the_answer(client, use_model):
    _, sid, events, reply = _ask(
        client, use_model, SUM, ledgers=[{"entries": [STUDENTS]}] * 3
    )
    assert "I haven't given a total" in reply and "₹15,000" in reply
    assert "39,600" not in reply
    assert "monthly_statement" not in memory_of(client, sid)


def test_a_dropped_cost_is_read_again_and_then_counted(client, use_model):
    _, _, _, reply = _ask(
        client,
        use_model,
        SUM,
        ledgers=[{"entries": [STUDENTS]}, {"entries": [STUDENTS, HALL]}],
    )
    assert reply.startswith("You keep ₹24,600 a month.")


def test_advice_keeps_the_verified_figure_and_loses_the_models_own(client, use_model):
    _, _, _, reply = _ask(
        client,
        use_model,
        SUM.replace("What do I keep?", "Should I add a second hall?"),
        ledgers=[{"entries": [STUDENTS, HALL], "asked": "advice"}],
        rounds=[
            [text("You make ₹39,600, or ₹54,600 with rent, so go ahead.")],
            [text("Wait until the first hall is full. You would have ₹54,600.")],
        ],
    )
    assert reply.startswith("You keep ₹24,600 a month.")
    assert "54,600" not in reply


def test_an_imagined_sum_is_answered_and_not_remembered(client, use_model):
    _, sid, _, reply = _ask(
        client,
        use_model,
        "Just an example, do not save it. " + SUM,
        ledgers=[{"entries": [STUDENTS, HALL]}],
    )
    assert "₹24,600" in reply
    assert "monthly_statement" not in memory_of(client, sid)


def test_a_viewer_gets_the_sum_and_nothing_is_saved(client, db_session):
    sid = uuid.UUID(venture(client))
    ctx = tools.ToolContext(
        db=db_session,
        startup_id=sid,
        user=db_session.scalar(select(User)),
        can_write=False,
        user_text=SUM,
    )
    result = asyncio.run(
        tools.execute(ctx, "money_statement", {"entries": [STUDENTS, HALL]})
    )
    assert result.status == "ok" and "₹24,600" in result.output.summary
    assert "monthly_statement" not in memory_of(client, str(sid))


def test_another_persons_figure_is_left_out_and_the_own_one_kept(client, use_model):
    def rent(value, quote):
        return {"key": "rent_inr", "value": value, "quote": quote, "kind": "fact"}

    use_model(
        FakeModel(
            routes=[[]],
            extractions=[
                {
                    "facts": [
                        rent("31000", "A friend of mine pays 31000 rent for her shop"),
                        rent("17500", "We pay 17500"),
                    ],
                    "skipped": [],
                }
            ],
            rounds=[[text("Noted.")]],
        )
    )
    sid = venture(client)
    said = "A friend of mine pays 31000 rent for her shop. We pay 17500."
    say(client, conversation(client, sid), said)
    assert memory_of(client, sid)["rent_inr"]["value"] == "17500"


def test_a_draft_is_never_reported_as_done():
    drafted = [{"name": "edit_execution", "status": "ok"}]
    assert "until you approve it in the launch plan" in orchestrator.draft_note(
        drafted, "Hiring is added to your tasks."
    )
    assert not orchestrator.draft_note(drafted, "Approve the draft to save it.")
    failed = [{"name": "edit_execution", "status": "error"}]
    assert not orchestrator.draft_note(failed, "Hiring is added.")


def test_an_action_outside_the_app_is_refused_in_words(client, use_model):
    use_model(
        FakeModel(
            routes=[["outside"]],
            rounds=[[text("Your message to Ravi has been sent.")]],
        )
    )
    sid = venture(client)
    say(client, conversation(client, sid), "Email Ravi and confirm the order.")
    cid = _conversation_of(client, sid)
    reply = client.get(f"/api/v1/conversations/{cid}").json()["messages"][-1]
    assert reply["content"].startswith("I can't do that")
    assert reply["run"]["plan"]["outside"] is True
    assert not reply["tool_calls"]


def test_a_near_or_combined_figure_does_not_pass_for_a_recorded_one():
    supplied = {25000, 1800, 12}
    untraced = orchestrator.untraced_figures
    assert untraced("Your rent is ₹24,000.", supplied) == ["₹24,000"]
    assert untraced("Your rent is about ₹24,000.", supplied) == []
    assert untraced("That comes to ₹21,600.", supplied) == ["₹21,600"]


def test_a_what_if_takes_its_numbers_from_the_user():
    given = orchestrator.imagined_numbers(["What if rent were 32000 and sales halved?"])
    assert given == {32000, 50}
    plan = orchestrator.make_plan(["finance"])
    owed = orchestrator.missing_tools(plan, "What if I sold half as many?", set())
    assert owed == ["what_if"]


def test_a_wish_to_see_a_room_of_a_given_size_is_an_order_to_draw_it():
    model = FakeModel(routes=[[]])
    wish = "I'd love a look at a 9 m by 6 m puppet hall with twelve chairs."
    got = asyncio.run(orchestrator.understand(model, wish))
    assert (got.capabilities, got.wants_change) == (["design"], True)


def test_an_open_idea_question_and_a_question_of_fact_are_simply_answered():
    model = FakeModel(routes=[["outside"]] * 3)
    read = lambda text: asyncio.run(orchestrator.understand(model, text))  # noqa: E731
    bees = read("I like bees and I have a small roof. What could I do?")
    assert bees.capabilities == [] and bees.wants_change is False
    assert not read("If I publish a paper, is the invention still mine?").outside
    assert read("Email the supplier for me.").outside
    assert read("Which prices have other founders on this app saved?").outside


def test_a_question_is_answered_and_not_turned_into_a_strategy_draft():
    asked = "Which side do I sign up first and why?"
    plan = orchestrator.answer_only(orchestrator.make_plan(["strategy"], False), asked)
    note = orchestrator.plan_note(plan)
    assert "draft_strategy" not in plan.tools and "draft_strategy" not in note
    assert "choose one" in note
    # Asked to make one, the tool is still there.
    made = orchestrator.make_plan(["strategy"], True)
    assert orchestrator.answer_only(made, "Draft my strategy") is made
    tasks = orchestrator.make_plan(["execution"], False)
    kept = orchestrator.answer_only(tasks, "Plan the first month")
    assert "edit_execution" in kept.tools


def test_a_reply_that_is_only_a_control_token_is_asked_for_again(client, use_model):
    use_model(FakeModel(rounds=[[text("<tool_call|>")], [text("Customers first.")]]))
    sid = venture(client)
    events = say(client, conversation(client, sid), "Who should pay first?")
    shown = [e["text"] for e in events if e["type"] in ("token", "replace")]
    assert events[-1]["type"] == "done"
    assert "tool_call" not in shown[-1] and "Customers first." in shown[-1]


def test_a_supposition_is_discussed_and_not_drafted():
    plan = orchestrator.make_plan(["strategy"], True)
    asked = "Suppose I had 50 lakh. What would you change?"
    assert "draft_strategy" not in orchestrator.answer_only(plan, asked).tools
