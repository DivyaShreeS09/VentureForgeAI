"""Measure how well the assistant routes messages, against real Ollama (no database).

    python scripts/routing_eval.py backend/tests/data/routing_dev.json

The labelled files hold messages written independently of the routing prompt's examples. The
dev file is for tuning; the hold-out file should be run once, after tuning, and a change made
because of what it shows turns it into a dev file. The report separates messages decided by
the deterministic rules (no model call) from those the model decided.
"""

import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.assistant import intent, orchestrator  # noqa: E402
from app.assistant.llm import OllamaChat  # noqa: E402
from app.core.config import settings  # noqa: E402


async def main(path: str) -> None:
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    model = OllamaChat(
        settings.ollama_base_url,
        settings.ollama_model,
        settings.ollama_context_size,
        120,
    )
    by_language = defaultdict(lambda: [0, 0])
    exact = over = under = unusable = by_rules = 0
    misses = []
    for case in cases:
        want = sorted(case["capabilities"])
        got = await orchestrator.route(model, case["text"])
        decided_by_rules = not intent.asks_for_something(case["text"])
        by_rules += decided_by_rules
        if got is None:
            unusable += 1
            misses.append((case, None, decided_by_rules))
            continue
        got = sorted(set(got))
        ok = got == want
        exact += ok
        by_language[case["language"]][0] += ok
        by_language[case["language"]][1] += 1
        if not ok:
            over += bool(set(got) - set(want))
            under += bool(set(want) - set(got))
            misses.append((case, got, decided_by_rules))
    total = len(cases)
    print(
        f"{path}: {exact}/{total} exact; {by_rules} decided by rules, "
        f"{total - by_rules} by the model"
    )
    print(
        f"  wrongly added a capability: {over}; missed a requested one: {under}; "
        f"unusable output: {unusable}"
    )
    for lang, (ok, n) in sorted(by_language.items()):
        print(f"  {lang:9} {ok}/{n}")
    for case, got, rules in misses:
        who = "rules" if rules else "model"
        print(
            f"  MISS ({who}) got {got} want {sorted(case['capabilities'])}: {case['text']}"
        )


asyncio.run(main(sys.argv[1]))
