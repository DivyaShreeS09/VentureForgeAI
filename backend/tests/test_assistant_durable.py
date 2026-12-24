"""Run records survive a stop: a failed or interrupted reply can be resumed once, finished tool
calls are reused rather than run again, and nothing consequential repeats by itself."""

import dataclasses
import uuid

from app.assistant import chat, orchestrator, tools
from app.assistant.llm import ModelUnavailable
from app.models.assistant import RUN_STATUSES, Conversation, Message, Run
from sqlalchemy import select
from test_support import FakeModel, call, conversation, say, text, venture

BREAK_EVEN = {
    "fixed_monthly_costs": 60000,
    "price_per_unit": 120,
    "variable_cost_per_unit": 45,
}


class FailsAfterTools(FakeModel):
    """Runs its first round (the tool call), then the model goes away."""

    async def stream(self, messages, tools_=None):
        if self.stream_calls:
            raise ModelUnavailable("The local model server (Ollama) is not running.")
        async for event in super().stream(messages, tools_):
            yield event


def count_break_even(monkeypatch):
    runs = []
    tool = tools.TOOLS["break_even"]

    def handler(ctx, args):
        runs.append(args)
        return tool.handler(ctx, args)

    monkeypatch.setitem(
        tools.TOOLS, "break_even", dataclasses.replace(tool, handler=handler)
    )
    return runs


def failed_turn(client, use_model):
    use_model(
        FailsAfterTools(
            routes=[["finance"]], rounds=[[call("break_even", **BREAK_EVEN)]]
        )
    )
    sid = venture(client)
    cid = conversation(client, sid)
    events = say(client, cid, "Break even at 120 a cup, 45 to make, 60000 fixed?")
    assert events[-1]["code"] == "model_unavailable"
    return sid, cid


def resume(client, cid, run_id):
    return client.post(f"/api/v1/conversations/{cid}/runs/{run_id}/resume")


def events_of(response):
    import json

    return [
        json.loads(next(l for l in b.splitlines() if l.startswith("data: "))[6:])
        for b in response.text.strip().split("\n\n")
    ]


def only_run(db_session, **where):
    db_session.expire_all()
    return db_session.scalars(select(Run).filter_by(**where)).one()


def test_every_run_status_is_in_the_shared_vocabulary(client, db_session, use_model):
    failed_turn(client, use_model)
    use_model(FakeModel(rounds=[[text("Hello.")]]))
    say(client, conversation(client, venture(client)), "What should I do first?")
    db_session.expire_all()
    statuses = {r.status for r in db_session.scalars(select(Run))}
    assert statuses == {"failed", "completed"} and statuses <= set(RUN_STATUSES)


def test_a_finished_tool_call_is_checkpointed_before_the_failure(
    client, db_session, use_model
):
    failed_turn(client, use_model)
    run = only_run(db_session)
    assert run.status == "failed"
    assert [c["record"]["name"] for c in run.calls] == ["saved_plans", "break_even"]
    assert run.calls[1]["key"] == orchestrator.call_key("break_even", BREAK_EVEN)


def test_resuming_reuses_the_finished_call_and_does_not_send_the_message_again(
    client, db_session, use_model, monkeypatch
):
    ran = count_break_even(monkeypatch)
    sid, cid = failed_turn(client, use_model)
    assert len(ran) == 1
    old = only_run(db_session)

    model = use_model(
        FakeModel(
            routes=[["design"]],  # would change the plan if routing were asked again
            rounds=[[call("break_even", **BREAK_EVEN)], [text("About 800 sales.")]],
        )
    )
    response = resume(client, cid, old.id)
    assert response.status_code == 200
    events = events_of(response)

    assert len(ran) == 1  # not executed a second time
    tool = next(
        e for e in events if e["type"] == "tool" and e["call"]["name"] == "break_even"
    )["call"]
    assert tool["status"] == "ok" and "800" in tool["summary"]
    assert next(e for e in events if e.get("name") == "resume")["detail"].startswith(
        "Continued after an interruption; 2 finished"
    )
    assert model.routes == [["design"]]  # the plan came from the interrupted run
    assert events[-1]["type"] == "done" and events[-1]["status"] == "complete"

    detail = client.get(f"/api/v1/conversations/{cid}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][-1]["content"].strip() == "About 800 sales."
    new = detail["messages"][-1]["run"]
    assert new["status"] == "completed" and new["resumed_from"] == str(old.id)
    assert new["plan"]["capabilities"] == ["finance"]


def test_a_run_can_be_resumed_only_once_and_only_when_interrupted_or_failed(
    client, db_session, use_model
):
    sid, cid = failed_turn(client, use_model)
    old = only_run(db_session)
    use_model(FakeModel(rounds=[[text("Done.")]]))
    assert resume(client, cid, old.id).status_code == 200
    assert resume(client, cid, old.id).status_code == 409  # already resumed

    finished = db_session.scalars(select(Run).where(Run.status == "completed")).one()
    assert resume(client, cid, finished.id).status_code == 409
    assert resume(client, cid, uuid.uuid4()).status_code == 404


def test_a_cancelled_reply_is_not_resumed(client, db_session, use_model):
    use_model(FakeModel(rounds=[[text("Hi.")]]))
    sid = venture(client)
    cid = conversation(client, sid)
    say(client, cid, "What should I do first?")
    run = only_run(db_session)
    run.status = "cancelled"
    db_session.commit()
    assert resume(client, cid, run.id).status_code == 409


def test_a_stranger_cannot_resume_someone_elses_run(
    client, make_user_client, db_session, use_model
):
    sid, cid = failed_turn(client, use_model)
    old = only_run(db_session)
    stranger = make_user_client("stranger@example.com")
    assert resume(stranger, cid, old.id).status_code == 404
    assert resume(client, cid, old.id).status_code == 200


def test_after_a_server_stop_the_turn_resumes_without_reading_the_message_again(
    client, db_session, use_model
):
    sid = venture(client)
    cid = uuid.UUID(conversation(client, sid))
    conv = db_session.get(Conversation, cid)
    message = chat.add_message(db_session, conv, "user", "What should I do first?")
    recorder = orchestrator.RunRecorder(db_session, cid, message.id)
    recorder.start()
    recorder.step("understand", "done", "0 item(s) remembered")
    recorder.set_plan(orchestrator.make_plan(["strategy"]))
    assert chat.reconcile_interrupted_runs(db_session) == 1
    old = only_run(db_session)
    assert old.status == "interrupted"

    model = use_model(
        FakeModel(
            extractions=[{"facts": [], "skipped": ["idea"]}],  # unused if skipped
            rounds=[[text("Start with the saved analysis.")]],
        )
    )
    events = events_of(resume(client, str(cid), old.id))
    assert events[-1]["status"] == "complete"
    assert model.extractions  # the message was not read a second time
    roles = [m.role for m in db_session.scalars(select(Message).order_by(Message.seq))]
    assert roles == ["user", "assistant"]  # the interruption notice was replaced
    assert "venture_analysis_summary" in [
        e["call"]["name"] for e in events if e["type"] == "tool"
    ]  # the plan's read-only tool ran as part of the resumed turn


def test_a_turn_waiting_for_approval_is_not_resumed_and_never_repeats_the_action(
    client, db_session, use_model
):
    use_model(
        FakeModel(rounds=[[call("forget_fact", key="idea")], [text("Please approve.")]])
    )
    sid = venture(client)
    client.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "cafe"})
    cid = conversation(client, sid)
    say(client, cid, "please forget my idea")
    run = only_run(db_session)
    assert run.status == "waiting_for_confirmation"
    assert resume(client, cid, run.id).status_code == 409
    # Still there: only an explicit approval ever deletes it.
    assert client.get(f"/api/v1/startups/{sid}/memory").json()[0]["key"] == "idea"


def test_a_server_stop_while_waiting_for_the_slot_is_closed_too(client, db_session):
    sid = venture(client)
    cid = uuid.UUID(conversation(client, sid))
    conv = db_session.get(Conversation, cid)
    message = chat.add_message(db_session, conv, "user", "hello there")
    orchestrator.RunRecorder(db_session, cid, message.id)  # created "pending"
    assert chat.reconcile_interrupted_runs(db_session) == 1
    assert only_run(db_session).status == "interrupted"
