"""Every registered route, attacked three ways: signed out, as a stranger holding another
person's real ids, and signed in without the CSRF token. Routes added later are covered
without anyone remembering to add them here."""

import uuid

from app.geo import categories
from app.main import app
from test_support import conversation, venture

# Reachable without an account. Anything else must refuse a signed-out caller.
PUBLIC = {
    ("GET", "/"),
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/system/status"),
    ("GET", "/api/v1/models/status"),
    ("GET", "/api/v1/taxonomy"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/recover"),
}
WRITES = {"POST", "PUT", "PATCH", "DELETE"}
# Rules a JSON schema cannot express: an address pattern, "coordinates or a query" and
# "at least one kind of place".
VALID_FIELDS = {"email": "someone@example.com"}
VALID_EXTRAS = {
    "AreaSpec": {"lat": 1.0, "lon": 1.0},
    "Signals": {"competitors": [next(iter(categories.CATEGORIES))]},
}


def routes():
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    ]


def fill(path: str, ids: dict) -> str:
    for name, value in ids.items():
        path = path.replace("{" + name + "}", value)
    while (
        "{" in path
    ):  # any other path parameter: a well-formed value that matches nothing
        start, end = path.index("{"), path.index("}")
        path = path[:start] + str(uuid.uuid4()) + path[end + 1 :]
    return path


def test_signed_out_callers_are_refused_everywhere_but_the_public_routes(
    anonymous_client,
):
    allowed = []
    for method, path in routes():
        if (method, path) in PUBLIC:
            continue
        status = anonymous_client.request(method, fill(path, {}), json={}).status_code
        if status != 401:
            allowed.append((method, path, status))
    assert allowed == []


def example(schema: dict):
    """The smallest value the API's own schema accepts, so validation cannot hide a
    missing permission check behind a 422."""
    components = app.openapi()["components"]["schemas"]
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[1]
        value = example(components[name])
        return value | VALID_EXTRAS[name] if name in VALID_EXTRAS else value
    for key in ("anyOf", "oneOf", "allOf"):
        if key in schema:
            return example(schema[key][0])
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        return {
            name: VALID_FIELDS.get(name) or example(schema["properties"][name])
            for name in schema.get("required", [])
        }
    if kind == "array":
        return [example(schema.get("items", {}))] * schema.get("minItems", 0)
    if kind in ("integer", "number"):
        return max(schema.get("minimum", 1), schema.get("exclusiveMinimum", 0) + 1)
    if kind == "boolean":
        return False
    if kind == "string" and schema.get("format") == "uuid":
        return str(uuid.uuid4())
    return "x" * max(schema.get("minLength", 1), 1)


def valid_request(method: str, path: str, ids: dict) -> dict:
    operation = app.openapi()["paths"][path][method.lower()]
    path_ids = {
        p["name"]: str(example(p["schema"]))
        for p in operation.get("parameters", [])
        if p["in"] == "path"
    }
    request = {
        "url": fill(path, path_ids | ids),
        "params": {
            p["name"]: example(p["schema"])
            for p in operation.get("parameters", [])
            if p["in"] == "query" and p.get("required")
        },
    }
    content = operation.get("requestBody", {}).get("content", {})
    if "application/json" in content:
        request["json"] = example(content["application/json"]["schema"])
    return request


def test_a_stranger_cannot_reach_another_persons_venture_or_conversation(
    client, make_user_client
):
    startup_id = venture(client)
    conversation_id = conversation(client, startup_id)
    stranger = make_user_client("stranger@example.com")
    ids = {"startup_id": startup_id, "conversation_id": conversation_id}

    reached, checked = [], 0
    for method, path in routes():
        if not any("{" + name + "}" in path for name in ids):
            continue
        request = valid_request(method, path, ids)
        status = stranger.request(method, **request).status_code
        checked += 1
        if status != 404:  # 404 hides that the thing exists
            reached.append((method, path, status))
    assert checked > 60
    assert reached == []
    assert client.get(f"/api/v1/startups/{startup_id}").status_code == 200


def test_every_change_needs_the_csrf_token(client):
    startup_id = venture(client)
    conversation_id = conversation(client, startup_id)
    ids = {"startup_id": startup_id, "conversation_id": conversation_id}
    del client.headers["X-CSRF-Token"]

    accepted = []
    for method, path in routes():
        if method not in WRITES or (method, path) in PUBLIC:
            continue
        status = client.request(method, fill(path, ids), json={}).status_code
        if status != 403:
            accepted.append((method, path, status))
    assert accepted == []


def test_a_foreign_origin_cannot_change_anything_or_sign_in(client, anonymous_client):
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/v1/startups", json={}, headers=evil).status_code == 403
    login = {"email": "a@example.com", "password": "Correct-Horse-9"}
    response = anonymous_client.post("/api/v1/auth/login", json=login, headers=evil)
    assert response.status_code == 403
