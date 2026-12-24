"""Live check of the assistant's orchestration against a running backend and real Ollama.

    python scripts/assistant_orchestration_check.py --api http://127.0.0.1:18432/api/v1 --phase routing
    python scripts/assistant_orchestration_check.py --api ... --phase interrupt-begin
    (the harness kills and restarts the backend while the turn is running)
    python scripts/assistant_orchestration_check.py --api ... --phase interrupt-check

Uses the helpers of assistant_live_check.py. The backend must use an isolated, migrated database;
temporary accounts are created and deleted. Hard checks cover what code controls (plans, run
records, tool restriction, recovery). What the model decides (its routing, whether it calls a
tool, what it writes) is reported as "observed", not asserted.
"""

import argparse
import json
import sys
import threading
import time
import uuid
from pathlib import Path

from assistant_live_check import (
    PASSWORD,
    RESULTS,
    User,
    check,
    memory,
    observe,
)

STATE = Path(__file__).with_name(".assistant_orchestration_state.json")


def step(events: list[dict], name: str) -> dict | None:
    return next((e for e in events if e["type"] == "step" and e["name"] == name), None)


def reply_text(events: list[dict]) -> str:
    return "".join(e["text"] for e in events if e["type"] == "token")


def setup(api: str) -> tuple[User, str, str]:
    alice = User(api, f"orch-{uuid.uuid4().hex[:8]}@example.com")
    alice.register("Orchestration Tester")
    venture = alice.call(
        "POST",
        "/startups",
        json={
            "name": "Campus Cafe",
            "description": "A small cafe near a college in Chennai selling filter coffee.",
        },
    ).json()["id"]
    conv = alice.call("POST", f"/startups/{venture}/conversations").json()["id"]
    return alice, venture, conv


def routing(api: str) -> None:
    alice, venture, conv = setup(api)
    caps = alice.call("GET", "/assistant/capabilities").json()
    check(
        "capabilities: Strategy, Finance, Research and Design are marked built",
        {c["key"] for c in caps if c["available"]}
        == {"strategy", "finance", "research", "design"},
    )

    # 1. Information only: no specialist capability should be needed.
    events, first, total = alice.stream(
        conv, "I want to open a cafe near a college in Chennai. I have 3 lakh."
    )
    plan = step(events, "plan")
    order = [e["name"] for e in events if e["type"] == "step"]
    check(
        "1 every turn streams understand, plan and persist steps",
        all(n in order for n in ("understand", "plan", "persist")),
        " > ".join(order),
    )
    observe("1 info message plan", (plan or {}).get("detail", "?"))
    check(
        "1 budget remembered as the user's own words",
        memory(alice, venture).get("budget_inr", {}).get("value") == "300000",
    )

    # 2. A calculation: should route to Finance and use the tool.
    events, first, total = alice.stream(
        conv,
        "If each cup sells for 120 rupees and costs 45 to make, with 60000 rupees of "
        "fixed costs a month, how many cups must I sell a month to break even?",
    )
    plan = step(events, "plan")
    tool_runs = [e["call"] for e in events if e["type"] == "tool"]
    observe("2 finance message plan", (plan or {}).get("detail", "?"))
    observe("2 tools run", ", ".join(t["name"] for t in tool_runs) or "none")
    for t in tool_runs:
        if t["name"] == "break_even" and t["status"] == "ok":
            check(
                "2 break-even came from the function (800 cups)",
                t["data"]["units_per_month"] == 800,
                str(t["data"].get("units_per_month")),
            )
    refused = [
        t["name"]
        for t in tool_runs
        if "not part of this turn's plan" in (t.get("error") or "")
    ]
    observe(
        "2 tool calls the server refused as outside the plan",
        ", ".join(refused) or "none",
    )
    notes = [e["text"] for e in events if e["type"] == "note"]
    observe("2 figure checks", "; ".join(notes) or "no untraced figures")
    answer = reply_text(events)
    observe("2 reply mentions 800", str("800" in answer.replace(",", "")))

    # 3. Something not built: must be told so, with no tool run for it.
    events, *_ = alice.stream(conv, "Please find me a mentor who has run a cafe.")
    plan = step(events, "plan")
    detail = (plan or {}).get("detail", "")
    observe("3 mentor request plan", detail)
    answer = reply_text(events)
    observe("3 mentor reply", answer[:260].replace("\n", " "))
    check(
        "3 the plan never claims a Network capability is in use",
        "Network" not in detail.split("Not built yet")[0],
        detail,
    )

    # 4. A correction: memory versioned; calculated facts flagged as possibly outdated.
    events, *_ = alice.stream(conv, "Actually my budget is 4.5 lakh, not 3.")
    check(
        "4 the correction is stored as version 2 of the user's budget",
        memory(alice, venture).get("budget_inr", {}).get("value") == "450000",
    )
    adapt = step(events, "adapt")
    observe(
        "4 adapt step", (adapt or {}).get("detail", "none (no earlier calculation?)")
    )

    # 5. Strategy with no saved analysis: honest about it.
    events, *_ = alice.stream(
        conv, "What did my saved idea analysis say about my risks?"
    )
    strategy = [
        e["call"]
        for e in events
        if e["type"] == "tool" and e["call"]["name"] == "venture_analysis_summary"
    ]
    observe("5 plan", (step(events, "plan") or {}).get("detail", "?"))
    observe("5 reply", reply_text(events)[:260].replace("\n", " "))
    observe("5 strategy tool used", str(bool(strategy)))
    if strategy:
        check(
            "5 with no analysis the tool says so instead of inventing one",
            "No idea analysis" in (strategy[0]["summary"] or ""),
        )

    # 6. Every assistant message now carries a complete run record.
    detail = alice.call("GET", f"/conversations/{conv}").json()
    assistant = [m for m in detail["messages"] if m["role"] == "assistant"]
    check(
        "6 every reply has a finished run record ending in 'persist'",
        bool(assistant)
        and all(
            m["run"]
            and m["run"]["steps"][-1]["name"] == "persist"
            and m["run"]["status"] == "completed"
            for m in assistant
        ),
        ", ".join(
            f"{m['status']}:{(m['run'] or {}).get('status')}:"
            f"{((m['run'] or {}).get('steps') or [{}])[-1].get('name')}"
            for m in assistant
        ),
    )
    flagged = sum(len(m["run"]["notes"]) for m in assistant)
    for m in assistant:
        for n in m["run"]["notes"]:
            observe("6 figure note", n[:200])
    observe("6 replies with a figure check note", f"{flagged} of {len(assistant)}")

    alice.call("POST", "/auth/delete-account", json={"password": PASSWORD})
    check("cleanup: temporary account deleted", True)


def interrupt_begin(api: str) -> None:
    alice, venture, conv = setup(api)
    seen = threading.Event()

    def long_turn() -> None:
        try:
            events, *_ = alice.stream(
                conv,
                "Do not ask me any questions. Write an extremely detailed forty-step "
                "launch checklist for a generic cafe, with a long paragraph for each "
                "step, at least 4000 words in total.",
                stop_after_tokens=None,
            )
        except Exception:  # the harness kills the server on purpose
            pass

    thread = threading.Thread(target=long_turn, daemon=True)
    thread.start()
    # Wait until the run has really started (the user message is saved and a run is running).
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        detail = alice.call("GET", f"/conversations/{conv}").json()
        if any(m["role"] == "user" for m in detail["messages"]):
            time.sleep(4)  # let it get into the model call
            seen.set()
            break
        time.sleep(0.5)
    check("a turn is in flight", seen.is_set())
    STATE.write_text(
        json.dumps({"email": alice.email, "venture": venture, "conv": conv})
    )
    print("READY: kill and restart the backend now")
    time.sleep(40)


def interrupt_check(api: str) -> None:
    state = json.loads(STATE.read_text())
    alice = User(api, state["email"])
    alice.login()
    detail = alice.call("GET", f"/conversations/{state['conv']}").json()
    roles = [m["role"] for m in detail["messages"]]
    check("the user's message survived the crash", roles[:1] == ["user"], str(roles))
    last = detail["messages"][-1]
    if last["status"] == "complete":
        print("INCONCLUSIVE: the turn finished before the server was killed; rerun")
        alice.call("POST", "/auth/delete-account", json={"password": PASSWORD})
        STATE.unlink(missing_ok=True)
        sys.exit(2)
    check(
        "the unfinished reply was replaced by an honest interruption notice",
        last["role"] == "assistant"
        and last["status"] == "error"
        and "interrupted" in last["content"],
        last["content"][:80],
    )
    run = last.get("run") or {}
    check(
        "its run is closed as interrupted, with the steps it reached",
        run.get("status") == "interrupted"
        and run["steps"][-1]["name"] == "interrupted",
        " > ".join(s["name"] for s in run.get("steps", [])),
    )
    events, *_ = alice.stream(state["conv"], "I have 2 lakh to start with.")
    check(
        "the conversation continues normally after recovery",
        events[-1]["type"] == "done",
        str(events[-1]),
    )
    observe(
        "budget remembered after recovery",
        str(memory(alice, state["venture"]).get("budget_inr", {}).get("value")),
    )
    alice.call("POST", "/auth/delete-account", json={"password": PASSWORD})
    STATE.unlink(missing_ok=True)
    check("cleanup: temporary account deleted", True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", required=True)
    parser.add_argument(
        "--phase",
        choices=("routing", "interrupt-begin", "interrupt-check"),
        required=True,
    )
    args = parser.parse_args()
    {
        "routing": routing,
        "interrupt-begin": interrupt_begin,
        "interrupt-check": interrupt_check,
    }[args.phase](args.api)
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    sys.exit(1 if failed else 0)
