"""The hosted model used where Ollama cannot run: chosen explicitly, same behaviour, no billing."""

import asyncio
import json
from unittest.mock import Mock

import httpx
import pytest
from app.ai import factory, hosted
from app.ai.base import LLMUnavailable
from app.assistant import llm
from app.core.config import Settings, settings
from app.services import rate_limit
from fastapi import HTTPException
from sqlalchemy.orm import sessionmaker


@pytest.fixture(autouse=True)
def _hosted(monkeypatch, db_session):
    make = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(hosted, "SessionLocal", make)
    for name, value in {
        "ai_provider": "hosted",
        "hosted_ai_base_url": "https://model.test/v1",
        "hosted_ai_api_key": "key",
        "ai_reasoning_mode": "hybrid",
        "disable_external_ai": False,
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(hosted, "_used_up_until", None)
    factory.get_llm_provider.cache_clear()
    yield
    factory.get_llm_provider.cache_clear()


def _chat(monkeypatch, handler) -> llm.HostedChat:
    model = llm.get_chat_model()
    assert isinstance(model, llm.HostedChat)
    monkeypatch.setattr(
        model,
        "_client",
        lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(handler), headers=hosted.headers()
        ),
        raising=False,
    )
    return model


async def _all(stream):
    return [event async for event in stream]


def test_local_ollama_stays_the_default():
    fresh = Settings(_env_file=None)
    assert fresh.ai_provider == "ollama" and fresh.ai_model == "qwen3:8b"
    assert "secret" not in repr(Settings(_env_file=None, hosted_ai_api_key="secret"))


def test_without_a_key_nothing_is_sent(monkeypatch):
    monkeypatch.setattr(settings, "hosted_ai_api_key", "")
    assert factory.get_llm_provider() is None
    assert asyncio.run(llm.model_available()) is False


def test_stream_joins_text_and_split_tool_calls(monkeypatch):
    seen = {}
    deltas = [
        {"content": "Hel"},
        {"content": "lo"},
        {
            "tool_calls": [
                {"index": 0, "function": {"name": "break_even", "arguments": '{"a"'}}
            ]
        },
        {"tool_calls": [{"index": 0, "function": {"arguments": ": 1}"}}]},
    ]

    def handler(request):
        seen.update(json.loads(request.content), auth=request.headers["authorization"])
        lines = [f"data: {json.dumps({'choices': [{'delta': d}]})}\n\n" for d in deltas]
        return httpx.Response(200, text="".join(lines) + "data: [DONE]\n\n")

    history = [
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": "f", "arguments": {"x": 1}}}],
        },
        {"role": "tool", "tool_name": "f", "content": "done"},
    ]
    events = asyncio.run(_all(_chat(monkeypatch, handler).stream(history, [{}])))
    assert "".join(e.text for e in events) == "Hello"
    assert events[-2].tool_calls == [llm.ToolCall("break_even", {"a": 1})]
    assert events[-1].kind == "done"
    call, answer = seen["messages"][1]["tool_calls"][0], seen["messages"][2]
    assert call["function"]["arguments"] == '{"x": 1}'
    assert answer["tool_call_id"] == call["id"] and seen["auth"] == "Bearer key"


def test_a_spent_allowance_is_said_plainly_and_not_asked_again(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, text="used up your daily free allocation")

    model = _chat(monkeypatch, handler)
    for _ in range(2):
        with pytest.raises(llm.ModelUnavailable, match="00:00 UTC"):
            asyncio.run(model.complete_json([{"role": "user", "content": "x"}], {}))
    assert len(calls) == 1
    assert asyncio.run(llm.model_available()) is False
    with pytest.raises(LLMUnavailable, match="00:00 UTC"):
        factory.get_llm_provider()._inner._call("x")


def test_an_ordinary_429_is_temporary(monkeypatch):
    model = _chat(monkeypatch, lambda _: httpx.Response(429, text="slow down"))
    with pytest.raises(llm.ModelUnavailable, match="busy"):
        asyncio.run(model.complete_json([{"role": "user", "content": "x"}], {}))
    assert asyncio.run(llm.model_available()) is True


def test_report_additions_use_the_hosted_model(monkeypatch):
    def post(url, **sent):
        assert url == "https://model.test/v1/chat/completions"
        body = {"choices": [{"message": {"content": '{"ok": true}'}}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr("app.ai.hosted.httpx.post", post)
    assert factory.get_llm_provider()._inner._call("x") == {"ok": True}
    assert factory.get_provider_status()["active_provider"] == "hosted"


def test_each_account_gets_a_daily_share(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "hosted_ai_daily_requests", 2)
    for rule in ("assistant", "design"):  # both use the model, so they share one count
        rate_limit.enforce(db_session, rule, "user:a")
    with pytest.raises(HTTPException, match="tomorrow"):
        rate_limit.enforce(db_session, "assistant", "a")
    rate_limit.enforce(db_session, "assistant", "b")
    rate_limit.enforce(db_session, "geo", "user:a")  # not a model request
    monkeypatch.setattr(settings, "ai_provider", "ollama")
    rate_limit.enforce(db_session, "assistant", "a")


def test_the_whole_site_stops_at_its_own_daily_limit(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        assert json.loads(request.content)["messages"][0] == hosted.ONE_LINE
        usage = {"prompt_tokens": 9, "neurons": 59.2}
        chunk = {"choices": [{"delta": {"content": "{}"}}], "usage": usage}
        return httpx.Response(200, text=f"data: {json.dumps(chunk)}\n\n")

    monkeypatch.setattr(settings, "hosted_ai_daily_neurons", 100)
    model = _chat(monkeypatch, handler)
    ask = [{"role": "user", "content": "x"}]
    asyncio.run(model.complete_json(ask, {}))
    assert hosted.spent_today() == 60
    asyncio.run(model.complete_json(ask, {}))
    with pytest.raises(llm.ModelUnavailable, match="00:00 UTC"):
        asyncio.run(model.complete_json(ask, {}))
    assert len(calls) == 2 and asyncio.run(llm.model_available()) is False


def test_an_answer_that_runs_into_blanks_is_stopped_and_asked_again(monkeypatch):
    asked = []

    def handler(request):
        asked.append(json.loads(request.content)["temperature"])
        words = ['{"a": 1', *[" \n"] * 200] if len(asked) == 1 else ['{"a": 1}']
        chunks = [{"choices": [{"delta": {"content": w}}]} for w in words]
        lines = [f"data: {json.dumps(c)}\n\n" for c in chunks]
        return httpx.Response(200, text="".join(lines))

    answer = _chat(monkeypatch, handler).complete_json([], {})
    assert asyncio.run(answer) == '{"a": 1}' and asked == [0, 0.4]


def test_a_stream_is_counted_by_its_full_cost_or_high_when_cut_short(monkeypatch):
    partial = {"choices": [{"delta": {"content": "a"}}], "usage": {"prompt_tokens": 0}}
    whole = {"choices": [], "usage": {"prompt_tokens": 9, "neurons": 3.1}}
    text = "".join(f"data: {json.dumps(c)}\n\n" for c in (partial, whole))
    model = _chat(monkeypatch, lambda _: httpx.Response(200, text=text))
    ask = [{"role": "user", "content": "x"}]
    asyncio.run(_all(model.stream(ask)))
    assert hosted.spent_today() == 4

    async def stop_early():
        stream = model.stream(ask)
        await anext(stream)
        await stream.aclose()

    asyncio.run(stop_early())
    assert hosted.spent_today() > 50


def test_a_full_database_still_reads_deletes_and_signs_in(client, monkeypatch):
    idea = {"name": "Cafe", "description": "A small cafe near a college in Chennai."}
    made = client.post("/api/v1/startups", json=idea).json()["id"]
    monkeypatch.setattr(rate_limit, "has_room", lambda db, extra_mb=0: False)
    writes = [
        (path, method)
        for path, operations in client.app.openapi()["paths"].items()
        for method in operations
        if method in {"post", "put", "patch"} and "/auth/" not in path
    ]
    assert len(writes) > 50
    for path, method in writes:
        for name in ("startup_id", "conversation_id", "analysis_id", "listing_id"):
            path = path.replace("{%s}" % name, made)
        assert client.request(method, path, json={}).status_code == 507, path
    assert client.get(f"/api/v1/startups/{made}").status_code == 200
    assert client.delete(f"/api/v1/startups/{made}").status_code == 204
    assert client.post("/api/v1/auth/logout").status_code == 204


@pytest.mark.parametrize(("size", "full"), [(949_000_000, False), (950_000_000, True)])
def test_a_nearly_full_database_takes_nothing_new(monkeypatch, size, full):
    db = Mock()
    db.get_bind.return_value.dialect.name = "postgresql"
    db.scalar.return_value = size
    rate_limit.ensure_room(db)  # no limit set
    monkeypatch.setattr(settings, "database_limit_mb", 950)
    if full:
        with pytest.raises(HTTPException, match="full"):
            rate_limit.ensure_room(db)
    else:
        rate_limit.ensure_room(db)
