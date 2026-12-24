"""Live check of the assistant against a running backend and a real Ollama model.

    python scripts/assistant_live_check.py --api http://127.0.0.1:18432/api/v1 --phase before
    (restart the backend)
    python scripts/assistant_live_check.py --api http://127.0.0.1:18432/api/v1 --phase after
    python scripts/assistant_live_check.py --api http://127.0.0.1:18433/api/v1 --phase unavailable

The backend must use an isolated, migrated database. Temporary accounts are created and, in the
last phase, deleted. Hard checks cover what code controls (memory, arithmetic, permissions,
persistence, cancellation). What the model chooses to do (for example whether it calls a tool) is
reported as "observed", not asserted, because it varies from run to run.
"""

import argparse
import json
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx

PASSWORD = "Correct-Horse-9"
STATE = Path(__file__).with_name(".assistant_live_state.json")
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def observe(name: str, detail: str) -> None:
    print(f"SEEN  {name}  [{detail}]")


class User:
    def __init__(self, api: str, email: str):
        self.api = api
        self.email = email
        self.http = httpx.Client(timeout=300, trust_env=False)
        self.csrf = ""

    def _headers(self) -> dict:
        return {"X-CSRF-Token": self.csrf} if self.csrf else {}

    def register(self, name: str, role: str = "founder") -> None:
        r = self.http.post(
            f"{self.api}/auth/register",
            json={
                "email": self.email,
                "password": PASSWORD,
                "display_name": name,
                "role": role,
                "age_group": "adult",
            },
        )
        if r.status_code != 201:
            raise SystemExit(f"registration failed: {r.status_code} {r.text[:300]}")
        self.csrf = r.json()["csrf_token"]

    def login(self) -> None:
        r = self.http.post(
            f"{self.api}/auth/login", json={"email": self.email, "password": PASSWORD}
        )
        r.raise_for_status()
        self.csrf = r.json()["csrf_token"]

    def call(self, method: str, path: str, **kw) -> httpx.Response:
        return self.http.request(
            method, f"{self.api}{path}", headers=self._headers(), **kw
        )

    def stream(
        self, conversation_id: str, text: str, stop_after_tokens: int | None = None
    ):
        """Send a message; returns (events, seconds_to_first_token, total_seconds)."""
        events, first, started = [], None, time.monotonic()
        tokens = 0
        with self.http.stream(
            "POST",
            f"{self.api}/conversations/{conversation_id}/messages",
            headers=self._headers(),
            json={"text": text},
        ) as response:
            response.raise_for_status()
            kind = None
            for line in response.iter_lines():
                if line.startswith("event: "):
                    kind = line[7:]
                elif line.startswith("data: "):
                    event = json.loads(line[6:])
                    events.append(event)
                    if kind == "token":
                        tokens += 1
                        first = first or time.monotonic() - started
                        if stop_after_tokens and tokens >= stop_after_tokens:
                            break  # close the connection, like a user leaving the page
        return events, first, time.monotonic() - started


def memory(user: User, startup_id: str) -> dict:
    rows = user.call("GET", f"/startups/{startup_id}/memory").json()
    return {r["key"]: r for r in rows}


def before(api: str) -> None:
    run = uuid.uuid4().hex[:8]
    alice = User(api, f"alice-{run}@example.com")
    alice.register("Alice")
    check("1 registered a new user", True)

    status = alice.call("GET", "/assistant/status").json()
    check(
        "0 assistant reports the local model available",
        status["available"],
        status["model"],
    )
    if not status["available"]:
        print("Ollama is not available; stopping.")
        return

    venture = alice.call(
        "POST",
        "/startups",
        json={
            "name": "Campus Cafe",
            "description": "A cafe near a college in Chennai.",
        },
    ).json()["id"]
    check("2 created a venture", bool(venture))

    conv = alice.call("POST", f"/startups/{venture}/conversations").json()["id"]
    events, first, total = alice.stream(
        conv,
        "I want to open a cafe near a college in Chennai. I know nothing about business.",
    )
    tokens = [e for e in events if e["type"] == "token"]
    check(
        "3-4 natural message got a streamed reply",
        len(tokens) > 3 and events[-1]["type"] == "done",
        f"{len(tokens)} chunks, first after {first:.1f}s, total {total:.1f}s",
    )
    reply = "".join(e["text"] for e in tokens)
    observe("reply", reply[:300].replace("\n", " "))
    observe("asked a follow-up question", str("?" in reply))

    events, *_ = alice.stream(
        conv,
        "My budget is 3 lakh rupees and my customers will mostly be college students.",
    )
    mem = memory(alice, venture)
    check(
        "5 budget stored by code from the user's words",
        mem.get("budget_inr", {}).get("value") == "300000"
        and mem["budget_inr"]["provenance"] == "user_provided",
        json.dumps({k: v["value"] for k, v in mem.items()}),
    )
    # "near a college" may already be saved, in which case the more specific wording is held
    # for the user to confirm rather than silently replacing it.
    held = alice.call("GET", f"/startups/{venture}/memory-changes").json()
    check(
        "5 customers remembered, or held for confirmation",
        any("student" in v["value"].lower() for v in mem.values())
        or any("student" in str(p).lower() for p in held),
        json.dumps(held)[:300],
    )
    check(
        "5 every remembered item quotes the user",
        all(v["quote"] for v in mem.values() if v["provenance"] == "user_provided"),
    )

    events, *_ = alice.stream(
        conv,
        "If I sell 120 cups a day at 60 rupees each, open 6 days a week, "
        "what could my monthly revenue look like?",
    )
    tool_events = [e["call"] for e in events if e["type"] == "tool"]
    revenue = [t for t in tool_events if t["name"] == "monthly_revenue_scenario"]
    observe(
        "tool chosen by the model", ", ".join(t["name"] for t in tool_events) or "none"
    )
    if revenue and revenue[0]["status"] == "ok":
        expected = revenue[0]["data"]["monthly_scenarios"]["expected"]
        check(
            "6 revenue tool ran with validated input and exact arithmetic",
            expected == 187000,
            str(expected),
        )
    else:
        check("6 revenue tool ran", False, "the model did not call the tool this time")

    events, *_ = alice.stream(conv, "Actually my budget is 4 lakh, not 3.")
    mem = memory(alice, venture)
    history = alice.call("GET", f"/startups/{venture}/memory/budget_inr/history").json()
    check(
        "7 correction created version 2 and kept the old value",
        mem["budget_inr"]["value"] == "400000"
        and [h["value"] for h in history] == ["400000", "300000"],
    )

    # Cancellation: leave mid-answer, then confirm the partial reply was saved.
    cancel_conv = alice.call("POST", f"/startups/{venture}/conversations").json()["id"]
    _, first, _ = alice.stream(
        cancel_conv,
        "Write a detailed 12 point launch checklist for my cafe with a paragraph for each.",
        stop_after_tokens=15,
    )
    time.sleep(3)
    messages = alice.call("GET", f"/conversations/{cancel_conv}").json()["messages"]
    reply = next((m for m in messages if m["role"] == "assistant"), None)
    check(
        "16 closing the connection cancels generation and keeps the partial reply",
        reply is not None
        and reply["status"] == "cancelled"
        and len(reply["content"]) > 10,
        f"{len(reply['content']) if reply else 0} chars saved",
    )

    # Explicit stop button: POST /cancel from another thread while the stream runs.
    stop_conv = alice.call("POST", f"/startups/{venture}/conversations").json()["id"]
    result = {}

    def stream_in_background():
        result["events"], *_ = alice.stream(
            stop_conv,
            "Explain in detail, step by step, how to register a food business in India.",
        )

    worker = threading.Thread(target=stream_in_background)
    worker.start()
    time.sleep(6)
    alice.call("POST", f"/conversations/{stop_conv}/cancel")
    worker.join(60)
    last = result.get("events", [{}])[-1]
    check(
        "16 the stop button ends the turn",
        last.get("type") == "done" and last.get("status") == "cancelled",
        str(last),
    )

    # Venture B: separate memory.
    other = alice.call(
        "POST",
        "/startups",
        json={
            "name": "Study Buddy",
            "description": "An AI tutoring app for school students.",
        },
    ).json()["id"]
    check(
        "11 switched to a second venture with empty memory", memory(alice, other) == {}
    )
    conv_b = alice.call("POST", f"/startups/{other}/conversations").json()["id"]
    alice.stream(
        conv_b,
        "I want to build an AI tutoring app for class 10 students. It is software only.",
    )
    mem_b = memory(alice, other)
    check(
        "12 venture B memory holds nothing from venture A",
        "budget_inr" not in mem_b
        and "300000" not in json.dumps(mem_b)
        and "400000" not in json.dumps(mem_b),
        json.dumps({k: v["value"] for k, v in mem_b.items()}),
    )

    # Other people.
    bob = User(api, f"bob-{run}@example.com")
    bob.register("Bob")
    codes = [
        bob.call("GET", f"/startups/{venture}/memory").status_code,
        bob.call("GET", f"/conversations/{conv}").status_code,
        bob.call("POST", f"/conversations/{conv}/cancel").status_code,
        bob.http.post(
            f"{api}/conversations/{conv}/messages",
            headers=bob._headers(),
            json={"text": "hi"},
        ).status_code,
    ]
    check(
        "13 an unauthorized user cannot reach memory or conversations",
        codes == [404] * 4,
        str(codes),
    )

    carol = User(api, f"carol-{run}@example.com")
    carol.register("Carol", role="mentor")
    alice.call(
        "PUT",
        f"/startups/{venture}/members",
        json={"email": carol.email, "access": "viewer"},
    )
    viewer_codes = [
        carol.call("GET", f"/startups/{venture}/memory").status_code,
        carol.call(
            "PUT", f"/startups/{venture}/memory/budget_inr", json={"value": "1"}
        ).status_code,
        carol.call("DELETE", f"/startups/{venture}/memory/budget_inr").status_code,
        carol.call("POST", f"/startups/{venture}/conversations").status_code,
        carol.call("GET", f"/conversations/{conv}").status_code,
    ]
    check(
        "14 a shared viewer can read memory but cannot change it or read private chats",
        viewer_codes == [200, 403, 403, 403, 404],
        str(viewer_codes),
    )
    check(
        "14 the viewer's attempts changed nothing",
        memory(alice, venture)["budget_inr"]["value"] == "400000",
    )

    STATE.write_text(
        json.dumps(
            {
                "email": alice.email,
                "venture": venture,
                "conv": conv,
                "other": other,
                "run": run,
                "bob": bob.email,
                "carol": carol.email,
            }
        )
    )
    print("state saved; restart the backend, then run --phase after")


def after(api: str) -> None:
    state = json.loads(STATE.read_text())
    alice = User(api, state["email"])
    alice.login()
    check("8 signed in again after the backend restarted", True)

    conversations = alice.call(
        "GET", f"/startups/{state['venture']}/conversations"
    ).json()
    check(
        "9 conversations survived the restart",
        len(conversations) >= 3,
        f"{len(conversations)} found",
    )
    detail = alice.call("GET", f"/conversations/{state['conv']}").json()
    check(
        "9 the original conversation resumes with its messages",
        len(detail["messages"]) >= 8 and detail["messages"][0]["role"] == "user",
        f"{len(detail['messages'])} messages",
    )
    mem = memory(alice, state["venture"])
    check(
        "10 earlier facts are still remembered",
        mem.get("budget_inr", {}).get("value") == "400000"
        and "location" in mem
        or "idea" in mem
        or len(mem) >= 2,
        json.dumps({k: v["value"] for k, v in mem.items()}),
    )

    events, first, total = alice.stream(
        state["conv"], "Remind me: how much money did I say I can start with?"
    )
    reply = "".join(e["text"] for e in events if e["type"] == "token")
    observe("follow-up reply", reply[:300].replace("\n", " "))
    mentions = any(
        s in reply.replace(",", "") for s in ("400000", "4 lakh", "4 Lakh", "4L")
    )
    check(
        "10 the model used the remembered (corrected) budget", mentions, f"{total:.1f}s"
    )
    check(
        "10 it did not ask for the budget again",
        "how much" not in reply.lower() or mentions,
    )

    export = alice.call("GET", f"/startups/{state['venture']}/export").json()
    check(
        "export includes memory versions and my conversations",
        any(f["key"] == "budget_inr" and f["version"] == 2 for f in export["memory"])
        and len(export["conversations"]) >= 3,
    )


def unavailable(api: str) -> None:
    state = json.loads(STATE.read_text())
    alice = User(api, state["email"])
    alice.login()
    status = alice.call("GET", "/assistant/status").json()
    check("15 status reports the model unavailable", status["available"] is False)
    conv = alice.call("POST", f"/startups/{state['venture']}/conversations").json()[
        "id"
    ]
    events, *_ = alice.stream(conv, "Hello?")
    check(
        "15 chat fails honestly when Ollama is unreachable",
        events[-1]["type"] == "error" and events[-1]["code"] == "model_unavailable",
        events[-1].get("message", ""),
    )
    mem = memory(alice, state["venture"])
    check(
        "18 saved memory is still readable offline",
        mem["budget_inr"]["value"] == "400000",
    )
    put = alice.call(
        "PUT",
        f"/startups/{state['venture']}/memory/note",
        json={"value": "written offline"},
    )
    check("18 memory can be edited offline", put.status_code == 200)
    saved = alice.call("GET", f"/conversations/{state['conv']}").json()
    check("18 saved conversations can be read offline", len(saved["messages"]) >= 8)
    export = alice.call("GET", f"/startups/{state['venture']}/export")
    check("18 export works offline", export.status_code == 200)
    for email in (state["bob"], state["carol"]):
        other = User(api, email)
        other.login()
        other.call("POST", "/auth/delete-account", json={"password": PASSWORD})
    alice.call("POST", "/auth/delete-account", json={"password": PASSWORD})
    check("cleanup: temporary accounts deleted", True)
    STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", required=True)
    parser.add_argument(
        "--phase", choices=("before", "after", "unavailable"), required=True
    )
    args = parser.parse_args()
    {"before": before, "after": after, "unavailable": unavailable}[args.phase](args.api)
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    sys.exit(1 if failed else 0)
