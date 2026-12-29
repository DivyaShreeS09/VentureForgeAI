"""Shared database, provider-isolation and scripted-assistant fixtures for HTTP test suites."""

import asyncio
import json
import re
import time

import httpx
import pytest
from app.ai import factory
from app.assistant.llm import ModelEvent, ToolCall, get_chat_model
from app.database.session import Base, get_db, get_session_factory
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def at(version: int) -> dict:
    """The header that names the saved version a change was made from."""
    return {"X-Base-Version": str(version)}


@pytest.fixture(autouse=True)
def _isolate_provider_from_the_real_network(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.disable_external_ai", True)
    factory.get_llm_provider.cache_clear()

    def _fail_on_unexpected_network_call(*args, **kwargs):
        pytest.fail(
            "A test attempted a real network call via app.ai.ollama_provider.httpx.post. Tests "
            "must never depend on the real Generated API — mock the provider (monkeypatch "
            "get_llm_provider to return a fake) or mock httpx.post explicitly for this test."
        )

    monkeypatch.setattr(
        "app.ai.ollama_provider.httpx.post", _fail_on_unexpected_network_call
    )
    monkeypatch.setattr(
        "app.ai.ollama_provider.httpx.get", _fail_on_unexpected_network_call
    )
    monkeypatch.setattr(
        "app.assistant.llm.OllamaChat._client", _fail_on_unexpected_network_call
    )
    # Public map services are never contacted from a test; `use_map` installs a scripted one.
    monkeypatch.setattr(
        "app.services.source_cache.new_http", _fail_on_unexpected_network_call
    )
    monkeypatch.setattr("app.core.config.settings.geo_nominatim_interval_seconds", 0)
    monkeypatch.setattr("app.core.config.settings.geo_overpass_interval_seconds", 0)
    monkeypatch.setattr("app.geo.client._mirror_down_until", {})
    monkeypatch.setattr("app.services.source_cache._health", {})
    yield
    factory.get_llm_provider.cache_clear()


@pytest.fixture
def db_session(tmp_path):
    db_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


TEST_PASSWORD = "Correct-Horse-9"


@pytest.fixture(autouse=True)
def _fast_isolated_auth(monkeypatch):
    """Cheap password hashing for every test (rate limits live in each test's own database)."""
    monkeypatch.setattr("app.core.config.settings.password_scrypt_n", 2**10)


@pytest.fixture
def app_overrides(db_session):
    """Point the app at the per-test database."""
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_session.get_bind()
    )

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = lambda: TestingSessionLocal
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def anonymous_client(app_overrides):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def make_user_client(app_overrides):
    """Factory for signed-in clients; each has its own cookie jar and CSRF header."""
    created: list[TestClient] = []

    def _make(
        email: str = "founder@example.com",
        role: str = "founder",
        age_group: str = "adult",
        display_name: str = "Test User",
    ) -> TestClient:
        test_client = TestClient(app)
        created.append(test_client)
        response = test_client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": TEST_PASSWORD,
                "display_name": display_name,
                "role": role,
                "age_group": age_group,
            },
        )
        assert response.status_code == 201, response.text
        test_client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return test_client

    yield _make
    for test_client in created:
        test_client.close()


@pytest.fixture
def client(make_user_client):
    """A signed-in founder: the default caller for API tests."""
    return make_user_client()


def wait_for_terminal_analysis(client, analysis_id: str, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/api/v1/analyses/{analysis_id}").json()
        if body["status"] in ("COMPLETED", "FAILED"):
            return body
        time.sleep(0.02)
    raise TimeoutError(
        f"Analysis {analysis_id} did not reach a terminal status within {timeout}s"
    )


# --- the scripted assistant ------------------------------------------------------------------

STARTUP = {
    "name": "Campus Cafe",
    "description": "A small cafe near a college in Chennai selling filter coffee.",
}


class FakeModel:
    """A scripted stand-in for Ollama: no network, fully deterministic."""

    def __init__(
        self,
        extractions=None,
        rounds=None,
        summary="Earlier talk summary.",
        routes=None,
        briefs=None,
        edits=None,
        ledgers=None,
    ):
        self.extractions = list(extractions or [])
        self.routes = list(routes or [])
        self.briefs = list(briefs or [])
        self.edits = list(edits or [])
        self.ledgers = list(ledgers or [])
        self.rounds = list(rounds or [])
        self.summary = summary
        self.stream_calls: list[tuple[list, list | None]] = []
        self.route_prompts: list[list] = []

    async def complete_json(self, messages, schema):
        if "summary" in schema.get("properties", {}):
            return json.dumps({"summary": self.summary})
        properties = schema.get("properties", {})
        if "venue" in properties:
            item = self.briefs.pop(0) if self.briefs else {}
            return item if isinstance(item, str) else json.dumps(item)
        if "entries" in properties:
            return json.dumps(self.ledgers.pop(0) if self.ledgers else {})
        if "operations" in properties:
            item = self.edits.pop(0) if self.edits else {"operations": []}
            return item if isinstance(item, str) else json.dumps(item)
        if "capabilities" in schema.get("properties", {}):
            self.route_prompts.append(messages)
            item = self.routes.pop(0) if self.routes else []
            if isinstance(item, (str, dict)):
                return item if isinstance(item, str) else json.dumps(item)
            return json.dumps({"capabilities": item})
        item = (
            self.extractions.pop(0)
            if self.extractions
            else {"facts": [], "skipped": []}
        )
        return item if isinstance(item, str) else json.dumps(item)

    async def stream(self, messages, tools_=None):
        self.stream_calls.append((messages, tools_))
        events = self.rounds.pop(0) if self.rounds else [text("Okay.")]
        for event in events:
            await asyncio.sleep(0)
            yield event
        yield ModelEvent("done")


def text(value: str) -> ModelEvent:
    return ModelEvent("token", text=value)


def call(name: str, **arguments) -> ModelEvent:
    return ModelEvent("tool_calls", tool_calls=[ToolCall(name, arguments)])


def fact(key, value, quote, kind="fact"):
    return {"key": key, "value": value, "quote": quote, "kind": kind}


@pytest.fixture
def use_model():
    def _use(model):
        app.dependency_overrides[get_chat_model] = lambda: model
        return model

    yield _use
    app.dependency_overrides.pop(get_chat_model, None)


def venture(owner) -> str:
    response = owner.post("/api/v1/startups", json=STARTUP)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def conversation(client, startup_id) -> str:
    response = client.post(f"/api/v1/startups/{startup_id}/conversations")
    assert response.status_code == 201, response.text
    return response.json()["id"]


def say(client, conversation_id, message: str) -> list[dict]:
    """Send a message and return the streamed events."""
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages", json={"text": message}
    )
    assert response.status_code == 200, response.text
    events = []
    for block in response.text.strip().split("\n\n"):
        data = next(line for line in block.splitlines() if line.startswith("data: "))
        events.append(json.loads(data[6:]))
    return events


def memory_of(client, startup_id) -> dict[str, dict]:
    rows = client.get(f"/api/v1/startups/{startup_id}/memory").json()
    return {r["key"]: r for r in rows}


def share(owner, startup_id, email, access):
    return owner.put(
        f"/api/v1/startups/{startup_id}/members",
        json={"email": email, "access": access},
    )


class MapRequests(list):
    """The requests a scripted map service received, as (provider, params-or-query)."""

    def of(self, provider):
        return [r for p, r in self if p == provider]


@pytest.fixture
def use_map(monkeypatch):
    """Install a scripted map service: `use_map(nominatim=..., overpass=...)`.

    Each argument is a callable taking the httpx request and returning an httpx.Response (or
    raising httpx.ConnectError), or a plain JSON-able value that is answered with status 200.
    """

    def install(
        nominatim=None, overpass=None, openalex=None, crossref=None, patents=None
    ) -> MapRequests:
        seen = MapRequests()

        def answer(script, request):
            if callable(script):
                return script(request)
            return httpx.Response(200, json=script)

        def handler(request: httpx.Request) -> httpx.Response:
            if "nominatim" in request.url.host:
                seen.append(("nominatim", dict(request.url.params)))
                return answer(nominatim, request)
            if "openalex" in request.url.host:
                seen.append(("openalex", dict(request.url.params)))
                return answer(openalex, request)
            if "ebi.ac.uk" in request.url.host:
                seen.append(("patents", dict(request.url.params)))
                return answer(patents, request)
            if "crossref" in request.url.host:
                seen.append(("crossref", dict(request.url.params)))
                if crossref is None:
                    return httpx.Response(503)
                return answer(crossref, request)
            from urllib.parse import parse_qs

            body = parse_qs(request.content.decode())["data"][0]
            seen.append(("overpass", body))
            return answer(overpass, request)

        monkeypatch.setattr(
            "app.services.source_cache.new_http",
            lambda: httpx.Client(transport=httpx.MockTransport(handler)),
        )
        return seen

    return install


def osm_element(kind, ident, lat, lon, **tags):
    """An Overpass element; `center` is used for areas and ways as `out center` returns it."""
    base = {"type": kind, "id": ident, "tags": tags}
    if kind == "node":
        return {**base, "lat": lat, "lon": lon}
    return {**base, "center": {"lat": lat, "lon": lon}}


def overpass_reply(*elements, stamp="2026-12-10T08:00:00Z"):
    return {"osm3s": {"timestamp_osm_base": stamp}, "elements": list(elements)}


# A scripted Chennai: two areas whose map contents differ, for location tests.
ADYAR = {
    "lat": "13.0067",
    "lon": "80.2570",
    "display_name": "Adyar, Chennai, India",
    "type": "suburb",
}
TNAGAR = {
    "lat": "13.0418",
    "lon": "80.2341",
    "display_name": "T Nagar, Chennai, India",
    "type": "suburb",
}


def around(request):
    """The (lat, lon) an Overpass request asks about."""
    from urllib.parse import parse_qs

    body = parse_qs(request.content.decode())["data"][0]
    lat, lon = re.search(r"around:\d+,([\d.-]+),([\d.-]+)", body).groups()
    return float(lat), float(lon)


def city(request):
    """Adyar: 1 cafe, 3 colleges, 1 stop. T Nagar: 3 cafes, 1 college, 3 stops."""
    lat, lon = around(request)
    if abs(lat - 13.0067) < 0.01:
        els = [
            osm_element("node", 1, 13.008, 80.258, amenity="cafe", name="Kaapi Corner"),
            *[
                osm_element(
                    "node",
                    10 + i,
                    13.007,
                    80.256,
                    amenity="college",
                    name=f"College {i}",
                )
                for i in range(3)
            ],
            osm_element(
                "node", 20, 13.0068, 80.2572, highway="bus_stop", name="Adyar Stop"
            ),
        ]
    else:
        els = [
            *[
                osm_element(
                    "node", 30 + i, 13.042, 80.234, amenity="cafe", name=f"Cafe {i}"
                )
                for i in range(3)
            ],
            osm_element(
                "node", 40, 13.041, 80.235, amenity="college", name="One College"
            ),
            *[
                osm_element("node", 50 + i, 13.0419, 80.2342, highway="bus_stop")
                for i in range(3)
            ],
        ]
    return httpx.Response(200, json=overpass_reply(*els))


def nominatim(request):
    q = request.url.params.get("q", "")
    rows = {"Adyar": [ADYAR], "T Nagar": [TNAGAR]}
    for key, value in rows.items():
        if q.startswith(key):
            return httpx.Response(200, json=value)
    return httpx.Response(200, json=[])
