"""Chat clients for the assistant: streaming, tool calls, schema-constrained JSON. Ollama is the
default; `HostedChat` speaks to an OpenAI-compatible API where no local model can run.

Closing the stream closes the HTTP connection, which makes Ollama stop generating. Turns are
queued behind a small semaphore because one local GPU serves every request.
"""

import asyncio
import json
import weakref
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from app.ai import hosted
from app.core.config import settings


class ModelUnavailable(Exception):
    """The local model cannot be reached or did not answer in time."""


class AssistantBusy(Exception):
    """Every inference slot has been taken for longer than the queue timeout."""


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass
class ModelEvent:
    """One piece of a streamed answer: text, tool calls, or the end of the stream."""

    kind: str  # "token", "tool_calls" or "done"
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class ChatModel(Protocol):
    def stream(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> AsyncIterator[ModelEvent]: ...

    async def complete_json(self, messages: list[dict], schema: dict) -> str: ...


# This many blank characters in a row mean a structured answer will not end.
_BLANKS = 60

_gates: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
    weakref.WeakKeyDictionary()
)


def _gate() -> asyncio.Semaphore:
    # A semaphore belongs to one event loop; keep one per loop.
    loop = asyncio.get_running_loop()
    if loop not in _gates:
        _gates[loop] = asyncio.Semaphore(settings.assistant_max_concurrency)
    return _gates[loop]


@asynccontextmanager
async def inference_slot() -> AsyncIterator[None]:
    """Wait (bounded) for permission to use the model."""
    gate = _gate()
    try:
        await asyncio.wait_for(gate.acquire(), settings.assistant_queue_timeout)
    except TimeoutError as exc:
        raise AssistantBusy(
            "The assistant is busy with another request. Try again in a moment."
        ) from exc
    try:
        yield
    finally:
        gate.release()


class OllamaChat:
    def __init__(self, base_url: str, model: str, context: int, timeout: float):
        self._url = base_url.rstrip("/")
        self._model = model
        self._context = context
        self._timeout = timeout

    def _payload(self, messages: list[dict], stream: bool, **extra: Any) -> dict:
        return {
            "model": self._model,
            "messages": messages,
            "stream": stream,
            "think": False,
            "options": {
                "num_ctx": self._context,
                "temperature": settings.assistant_temperature,
            },
            **extra,
        }

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout, connect=5.0), trust_env=False
        )

    async def stream(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> AsyncIterator[ModelEvent]:
        extra = {"tools": tools} if tools else {}
        try:
            async with self._client() as client:
                async with client.stream(
                    "POST",
                    f"{self._url}/api/chat",
                    json=self._payload(messages, True, **extra),
                ) as response:
                    if response.status_code != 200:
                        body = (await response.aread()).decode("utf-8", "replace")
                        raise ModelUnavailable(
                            f"The local model returned HTTP {response.status_code}: "
                            f"{body[:200]}"
                        )
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        if chunk.get("error"):
                            raise ModelUnavailable(str(chunk["error"])[:300])
                        message = chunk.get("message") or {}
                        # qwen3 sometimes emits its think markers even with thinking off.
                        content = (
                            (message.get("content") or "")
                            .replace("</think>", "")
                            .replace("<think>", "")
                        )
                        if content:
                            yield ModelEvent("token", text=content)
                        calls = [
                            ToolCall(
                                c["function"]["name"],
                                c["function"].get("arguments") or {},
                            )
                            for c in message.get("tool_calls") or []
                        ]
                        if calls:
                            yield ModelEvent("tool_calls", tool_calls=calls)
                        if chunk.get("done"):
                            yield ModelEvent("done")
                            return
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise ModelUnavailable(_describe(exc)) from exc

    async def complete_json(self, messages: list[dict], schema: dict) -> str:
        try:
            async with self._client() as client:
                payload = {
                    **self._payload(messages, False, format=schema),
                    "options": {
                        "num_ctx": self._context,
                        "temperature": 0,  # the same message is read the same way
                        # A repeating answer never ends; a drafted app is the longest real one.
                        "num_predict": 4096,
                    },
                }
                response = await client.post(f"{self._url}/api/chat", json=payload)
                if response.status_code >= 500:
                    # Ollama answers 500 when a run is cut short; the same request then works.
                    response = await client.post(f"{self._url}/api/chat", json=payload)
                response.raise_for_status()
                return response.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise ModelUnavailable(_describe(exc)) from exc


def _describe(exc: Exception) -> str:
    if isinstance(exc, httpx.ConnectError):
        return "The local model server (Ollama) is not running."
    if isinstance(exc, httpx.TimeoutException):
        return "The local model took too long to answer."
    return f"The local model failed: {exc.__class__.__name__}."


def _openai_messages(messages: list[dict]) -> list[dict]:
    """The conversation in OpenAI's form: tool calls carry ids and their arguments as text."""
    converted, waiting = [], []
    for number, message in enumerate(messages):
        if message.get("tool_calls"):
            calls = [
                {
                    "id": f"call_{number}_{i}",
                    "type": "function",
                    "function": {
                        "name": c["function"]["name"],
                        "arguments": json.dumps(c["function"].get("arguments") or {}),
                    },
                }
                for i, c in enumerate(message["tool_calls"])
            ]
            waiting = [c["id"] for c in calls]
            converted.append({**message, "tool_calls": calls})
        elif message["role"] == "tool":
            call_id = waiting.pop(0) if waiting else f"call_{number}"
            converted.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": message["content"],
                }
            )
        else:
            converted.append(message)
    return converted


def _arguments(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw or "{}")
    except ValueError:
        return {}  # the tool then reports what is missing, as for any malformed call
    return parsed if isinstance(parsed, dict) else {}


class HostedChat:
    """The assistant's model behind an OpenAI-compatible API (see app.ai.hosted)."""

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(settings.assistant_turn_timeout, connect=10.0),
            headers=hosted.headers(),
        )

    async def stream(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> AsyncIterator[ModelEvent]:
        body = hosted.payload(
            _openai_messages(messages),
            temperature=settings.assistant_temperature,
            **({"tools": tools} if tools else {}),
        )
        async with aclosing(self._stream(body)) as events:
            async for event in events:
                yield event

    async def _stream(self, body: dict) -> AsyncIterator[ModelEvent]:
        if hosted.used_up():
            raise ModelUnavailable(hosted.USED_UP)
        body |= {"stream": True, "stream_options": {"include_usage": True}}
        calls: dict[int, list[str]] = {}
        try:
            with hosted.metered(body) as bill:
                async with (
                    self._client() as client,
                    client.stream("POST", hosted.url(), json=body) as response,
                ):
                    if response.status_code != 200:
                        bill["refused"] = True
                        await response.aread()
                        raise ModelUnavailable(_refused(response))
                    async for line in response.aiter_lines():
                        data = line.removeprefix("data:").strip()
                        if not line.startswith("data:") or data == "[DONE]":
                            continue
                        chunk = json.loads(data)
                        hosted.note_usage(bill, chunk)
                        choices = chunk.get("choices") or [{}]
                        delta = choices[0].get("delta") or {}
                        text = delta.get("content") or ""
                        text = text.replace("</think>", "").replace("<think>", "")
                        if text:
                            yield ModelEvent("token", text=text)
                        for part in delta.get("tool_calls") or []:
                            name, arguments = calls.setdefault(
                                part.get("index", 0), ["", ""]
                            )
                            function = part.get("function") or {}
                            calls[part.get("index", 0)] = [
                                name or function.get("name") or "",
                                arguments + (function.get("arguments") or ""),
                            ]
            if calls:
                yield ModelEvent(
                    "tool_calls",
                    tool_calls=[
                        ToolCall(name, _arguments(raw)) for name, raw in calls.values()
                    ],
                )
            yield ModelEvent("done")
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelUnavailable("The hosted model did not answer.") from exc

    async def complete_json(self, messages: list[dict], schema: dict) -> str:
        """Gemma can fill the rest of an answer with blanks. That is cut short and asked once
        more, less strictly; so is a failed request."""
        for temperature in (0, 0.4):
            body = hosted.payload(
                [hosted.ONE_LINE, *_openai_messages(messages)],
                max_tokens=hosted.MAX_JSON_TOKENS,
                temperature=temperature,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "answer", "schema": schema},
                },
            )
            text = ""
            try:
                async with aclosing(self._stream(body)) as events:
                    async for event in events:
                        text += event.text
                        if len(text) > _BLANKS and text[-_BLANKS:].isspace():
                            break
                    else:
                        return text
            except ModelUnavailable:
                if temperature or hosted.used_up():
                    raise
        raise ModelUnavailable("The hosted model did not finish its answer. Try again.")


def _refused(response: httpx.Response) -> str:
    if hosted.note_refusal(response):
        return hosted.USED_UP
    if response.status_code == 429:
        return "The hosted model is busy. Please try again in a minute."
    return f"The hosted model returned HTTP {response.status_code}."


class UnavailableModel:
    """Used when inference is switched off (deterministic mode, tests, Ollama disabled)."""

    def __init__(self, reason: str):
        self._reason = reason

    async def stream(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> AsyncIterator[ModelEvent]:
        raise ModelUnavailable(self._reason)
        yield  # pragma: no cover - makes this an async generator

    async def complete_json(self, messages: list[dict], schema: dict) -> str:
        raise ModelUnavailable(self._reason)


def get_chat_model() -> ChatModel:
    """The model used by the assistant. A FastAPI dependency so tests can replace it."""
    off = settings.ai_provider == "ollama" and not settings.ollama_enabled
    if settings.disable_external_ai or off:
        return UnavailableModel(
            "Local inference is switched off in this configuration."
        )
    if settings.ai_reasoning_mode == "deterministic":
        return UnavailableModel("The assistant is off in deterministic mode.")
    if settings.ai_provider == "hosted":
        return HostedChat()
    return OllamaChat(
        settings.ollama_base_url,
        settings.ollama_model,
        settings.ollama_context_size,
        settings.assistant_turn_timeout,
    )


def unavailable_reason() -> Literal["off", "used_up", "unreachable"]:
    """Why `model_available` said no."""
    if isinstance(get_chat_model(), UnavailableModel):
        return "off"
    if settings.ai_provider == "hosted" and hosted.used_up():
        return "used_up"
    return "unreachable"


async def model_available() -> bool:
    """Can the configured model answer? For Ollama: is it running, with the model pulled?"""
    if isinstance(get_chat_model(), UnavailableModel):
        return False
    if settings.ai_provider == "hosted":
        return hosted.ready()
    try:
        async with httpx.AsyncClient(timeout=3.0, trust_env=False) as client:
            response = await client.get(
                f"{settings.ollama_base_url.rstrip('/')}/api/tags"
            )
            response.raise_for_status()
            names = {m.get("name") for m in response.json().get("models", [])}
    except (httpx.HTTPError, ValueError):
        return False
    wanted = settings.ollama_model
    return any(n == wanted or (n or "").startswith(f"{wanted}:") for n in names)
