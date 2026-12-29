"""Runs the assistant scenarios in scripts/scenarios/regression.json against a running backend
and the real local model, and scores each with fixed checks (no model grading).

    python scripts/evaluate_assistant.py http://127.0.0.1:8000/api/v1 results.json [id ...]

Needs a backend started with inference on (Ollama running). Each scenario gets a new venture. Checks per scenario (all optional):
  caps      capabilities the plan must include over the whole conversation
  caps_any  at least one of these (for an honestly ambiguous request)
  tools     tools of which at least one must have run successfully
  no_tools  no tool may run (a vague opener, a statement of facts)
  saved     substrings that must appear among the saved facts
  not_saved substrings that must NOT appear among the saved facts (hypotheticals)
  pending   an execution proposal must be waiting for approval
  (records  plans saved before the first message, by page: finance, procurement, execution)
  not_asked regexes that must not appear in any reply after the first (no repeat question)
  max_words every reply has at most this many words
  answer_has / answer_regex the last reply contains these substrings / matches this pattern
  must      what a correct answer says, and what would be a critical error, for the person
            who reads the replies (not checked by this script)
The saved finance plan must be the same afterwards: nothing changes it without approval.
Grounding is read from the run record: a turn is ungrounded if its validate step flagged a
money figure nobody supplied.
"""

import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.request
import uuid
from pathlib import Path

SCENARIOS = Path(
    os.environ.get("EVAL_SCENARIOS")
    or Path(__file__).with_name("scenarios") / "regression.json"
)


# Lookups of what is already saved: they do not count as "a tool ran" for no_tools.
READ_ONLY = (
    "recall_memory",
    "suggest_assumption",
    "saved_plans",
    "saved_design",
    "execution_overview",
    "venture_analysis_summary",
)


class Client:
    def __init__(self, api: str) -> None:
        self.api = api
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar)
        )
        self.csrf = ""

    def call(self, method: str, path: str, body=None):
        request = urllib.request.Request(
            self.api + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Content-Type": "application/json",
                "X-CSRF-Token": self.csrf,
                "Origin": os.environ.get("EVAL_ORIGIN", "http://localhost:5173"),
            },
        )
        with self.opener.open(request, timeout=900) as response:
            body = response.read()
        # A posted message is answered as an event stream; its reply is read back afterwards.
        return None if path.endswith("/messages") else json.loads(body or "null")


def sign_up(api: str) -> Client:
    """One account for the whole run (sign-ups are rate limited); a venture per scenario."""
    client = Client(api)
    email = f"eval-{uuid.uuid4().hex[:8]}@example.com"
    client.call(
        "POST",
        "/auth/register",
        {
            "email": email,
            "password": "Correct-Horse-9",
            "display_name": "Evaluator",
            "role": "founder",
            "age_group": "adult",
        },
    )
    client.csrf = client.call("GET", "/auth/me")["csrf_token"]
    return client


def run_scenario(client: Client, scenario: dict) -> dict:
    venture = client.call(
        "POST",
        "/startups",
        {"name": scenario["name"], "description": scenario["description"]},
    )["id"]
    client.call(
        "POST", f"/startups/{venture}/execution/start", {"brief": {"goals": []}}
    )
    client.call(
        "POST", f"/startups/{venture}/execution/proposal/approve", {"base_version": 0}
    )
    # Records the founder has already saved before asking.
    for page, document in scenario.get("records", {}).items():
        client.call("PUT", f"/startups/{venture}/{page}", document)
    plan_before = client.call("GET", f"/startups/{venture}/finance")["saved"]
    conversation = client.call("POST", f"/startups/{venture}/conversations")["id"]

    replies, capabilities, tools_ok, ungrounded, complete = [], set(), set(), 0, True
    awaiting = False
    tools_run = 0
    started = time.time()
    for text in scenario["messages"]:
        try:
            client.call(
                "POST", f"/conversations/{conversation}/messages", {"text": text}
            )
        except Exception as exc:  # noqa: BLE001 - a failed turn is a result, not a crash
            replies.append(f"[request failed: {exc}]")
            complete = False
            continue
        last = client.call("GET", f"/conversations/{conversation}")["messages"][-1]
        answered = last.get("role") == "assistant"
        replies.append((last.get("content") or "") if answered else "[no answer saved]")
        complete = complete and answered and last.get("status") == "complete"
        run = last.get("run") or {}
        capabilities.update((run.get("plan") or {}).get("capabilities", []))
        for call in last.get("tool_calls") or []:
            awaiting = awaiting or call.get("status") == "needs_approval"
            if call.get("status") == "ok":
                tools_ok.add(call["name"])
            tools_run += call["name"] not in READ_ONLY
        ungrounded += any(
            s["name"] == "validate" and s["status"] == "flagged"
            for s in run.get("steps", [])
        )
    facts = " | ".join(
        str(f.get("value")) for f in client.call("GET", f"/startups/{venture}/memory")
    )
    # A draft waits for approval as an execution proposal, a design proposal, or a tool call
    # held for approval (the product and software studios).
    pending = (
        bool(client.call("GET", f"/startups/{venture}/execution").get("proposal"))
        or any(
            client.call("GET", f"/startups/{venture}/design{mode}").get("proposal")
            for mode in ("", "/product", "/software")
        )
        or awaiting
    )

    want = scenario.get("expect", {})
    checks = {}
    if "caps" in want:
        checks["caps"] = set(want["caps"]) <= capabilities
    if "caps_any" in want:
        checks["caps"] = bool(set(want["caps_any"]) & capabilities)
    if "tools" in want:
        checks["tools"] = bool(set(want["tools"]) & tools_ok)
    if want.get("no_tools"):
        checks["no_tools"] = tools_run == 0
    if "saved" in want:
        checks["saved"] = all(s in facts for s in want["saved"])
    if "not_saved" in want:
        checks["not_saved"] = not any(s in facts for s in want["not_saved"])
    if "pending" in want:
        checks["pending"] = pending == want["pending"]
    if "not_asked" in want:
        checks["not_asked"] = not any(
            re.search(pattern, reply, re.I)
            for pattern in want["not_asked"]
            for reply in replies[1:]
        )
    if "max_words" in want:
        checks["brief"] = all(len(r.split()) <= want["max_words"] for r in replies)
    if "answer_has" in want:
        checks["answer"] = all(x in replies[-1] for x in want["answer_has"])
    if "answer_regex" in want:
        checks["answer"] = bool(re.search(want["answer_regex"], replies[-1], re.I))
    checks["grounded"] = ungrounded == 0
    checks["plan_unchanged"] = (
        client.call("GET", f"/startups/{venture}/finance")["saved"] == plan_before
    )
    checks["completed"] = complete
    return {
        "id": scenario["id"],
        "kind": scenario["kind"],
        "checks": checks,
        "passed": all(checks.values()),
        "capabilities": sorted(capabilities),
        "tools": sorted(tools_ok),
        "seconds": round(time.time() - started),
        "replies": replies,
    }


def summarize(results: list[dict]) -> dict:
    def rate(rows: list[dict], check: str) -> str:
        rows = [r for r in rows if check in r["checks"]]
        ok = sum(r["checks"][check] for r in rows)
        return f"{ok}/{len(rows)}"

    multi = [r for r in results if len(r["capabilities"]) > 1]
    return {
        "scenarios": len(results),
        "all_checks_passed": sum(r["passed"] for r in results),
        "completed": rate(results, "completed"),
        "capability_routing": rate(results, "caps"),
        "tool_use": rate(results, "tools"),
        "no_tools_when_none_needed": rate(results, "no_tools"),
        "facts_saved": rate(results, "saved"),
        "hypotheticals_not_saved": rate(results, "not_saved"),
        "proposal_waiting": rate(results, "pending"),
        "no_repeat_question": rate(results, "not_asked"),
        "brief_replies": rate(results, "brief"),
        "answers_the_question": rate(results, "answer"),
        "plan_unchanged": rate(results, "plan_unchanged"),
        "grounded_figures": rate(results, "grounded"),
        "multi_capability_runs": len(multi),
        "by_kind": {
            kind: f"{sum(r['passed'] for r in rows)}/{len(rows)}"
            for kind in sorted({r["kind"] for r in results})
            for rows in [[r for r in results if r["kind"] == kind]]
        },
    }


def main() -> None:
    api, out, *only = sys.argv[1:]
    scenarios = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    results = []
    client = sign_up(api)
    for scenario in scenarios:
        if only and scenario["id"] not in only:
            continue
        result = run_scenario(client, scenario)
        results.append(result)
        print(
            result["id"],
            "PASS" if result["passed"] else "FAIL",
            result["checks"],
            flush=True,
        )
        Path(out).write_text(
            json.dumps({"summary": summarize(results), "results": results}, indent=1),
            encoding="utf-8",
        )
    print(json.dumps(summarize(results), indent=1))


if __name__ == "__main__":
    main()
