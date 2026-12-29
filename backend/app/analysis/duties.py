"""Safety, privacy and compliance work: what may never be cut to save money, and what has to be
finished before real people use, visit or trust something that is not proven yet.

It reads the founder's own wording. It does not say which law applies, only that the check
comes first."""

import re

# Checks on people, food and water, and what stops someone being hurt.
_CARE = (
    r"|police|background checks?|vetting|safeguard\w*"
    r"|(?:identity|staff|carer|caregiver|document) (?:verification|training|checks?)"
    r"|hygiene|water (?:quality|test\w*)|lab(?:oratory)? test\w*"
)
# Costs that are never offered as a saving.
_COST = re.compile(
    r"\b(safety|complian\w*|licen[cs]\w*|permits?|permissions?|certif\w*|insurance"
    r"|registration|inspect\w*|statutory|regulat(?:ory|ions?)|privacy|data protection"
    r"|security (?:review|test\w*|audit|check\w*)|penetration test\w*|fire (?!pit|wood)\w+"
    r"|earthing|first aid|fssai|bis|helmets?|harness\w*|protective"
    r"|(?:crash|landing) mats?" + _CARE + r")\b",
    re.IGNORECASE,
)
# Work that has to be done before the public takes part.
_FIRST = re.compile(
    r"\b(safety|complian\w*|licen[cs]\w*|permits?|permission|certif\w*|inspect\w*|privacy"
    r"|data protection|consent|security (?:review|test\w*|audit|check\w*)"
    r"|penetration test\w*|fssai" + _CARE + r")\b",
    re.IGNORECASE,
)
_LIVE = re.compile(
    r"\b(pilot|trial|launch|go(?:es)? live|soft opening|open (?:the|to|for|doors|your)"
    r"|opening day|pop-?up|stall|start selling|first (?:sale|paying)"
    r"|install\b.*\b(?:public|first|bench|unit|site))\b",
    re.IGNORECASE,
)
# Getting ready for a pilot, or showing something that does not run, puts nobody at risk.
_READY = re.compile(
    r"^\W*(?:plan|prepare|choose|find|write|draft|agree|design|book|recruit|list|decide|get"
    r"|apply|buy|ask|interview|pick|set (?:the )?(?:date|price)|review|measure|record)\b"
    r"|\b(?:mock-?up|non-?(?:working|operating)|made-up data|clickable)\b",
    re.IGNORECASE,
)

# (key, what the venture involves, the studios it concerns (none: any venture), the work that
# covers it, what to say when no step in the plan covers it)
_TOPICS = (
    (
        "privacy",
        re.compile(
            r"\b(patients?|clinics?|medical|health|hospital|doctors?|students?|child\w*"
            r"|school|personal (?:data|details)|aadhaar)\b",
            re.IGNORECASE,
        ),
        ("software",),
        re.compile(
            r"\b(privacy|data protection|consent|personal data|security)\b", re.I
        ),
        "No step in the plan protects people's personal information before “{live}”.",
        "Until it is done, use made-up records only.",
    ),
    (
        "electrical",
        re.compile(
            r"\b(electric\w*|batter\w+|solar|charging|charger|mains|wiring)\b", re.I
        ),
        ("product",),
        re.compile(r"\b(electrical|safety|certif\w*|inspect\w*)\b", re.IGNORECASE),
        "No step in the plan checks electrical safety before “{live}”.",
        "A model that is not powered can be shown now. A working one needs a qualified "
        "person's check before the public uses it.",
    ),
    (
        "people",
        re.compile(
            r"\b(elder\w*|senior citizens?|old(?:er)? (?:people|parents)|child ?care"
            r"|cr[eè]che|day ?care|babysit\w*|nann(?:y|ies)|disabled|special needs"
            r"|home (?:care|nursing))\b",
            re.IGNORECASE,
        ),
        (),
        re.compile(
            r"\b(police|background|verif\w*|vetting|safeguard\w*|references?)\b", re.I
        ),
        "No step in the plan checks the people who will give care before “{live}”.",
        "Check identity, references and police records before anyone is left alone with "
        "the person they look after.",
    ),
    (
        "food",
        re.compile(
            r"\b(food|caf[eé]s?|restaurants?|baker\w*|snacks?|tiffins?|meals?|juices?"
            r"|catering|sweets|pickles?|canteens?)\b",
            re.IGNORECASE,
        ),
        ("space", "product"),
        re.compile(
            r"\b(fssai|hygiene|licen[cs]\w*|registration|permits?|food safety)\b", re.I
        ),
        "No step in the plan covers food safety registration before “{live}”.",
        "Ask your local food safety office what applies before selling anything to eat "
        "or drink.",
    ),
    (
        "water",
        re.compile(
            r"\b(drinking[- ]water|water filters?|rainwater|water purif\w*|potable)\b",
            re.IGNORECASE,
        ),
        ("product",),
        re.compile(
            r"\b(water (?:quality|test\w*)|lab\w*|certif\w*|safety)\b", re.IGNORECASE
        ),
        "No step in the plan tests the water before “{live}”.",
        "Nobody should drink from it until a laboratory has tested what comes out.",
    ),
    (
        "activity",
        re.compile(
            r"\b(climbing|gyms?|fitness|swimming|trampolin\w*|martial arts|skating"
            r"|adventure)\b",
            re.IGNORECASE,
        ),
        ("space",),
        re.compile(
            r"\b(safety|first aid|inspect\w*|insurance|certif\w*)\b", re.IGNORECASE
        ),
        "No step in the plan covers people getting hurt before “{live}”.",
        "Have the equipment inspected, and agree first aid, supervision and insurance.",
    ),
)


def is_duty(name: str) -> bool:
    return bool(_COST.search(name))


def comes_first(title: str) -> bool:
    return bool(_FIRST.search(title)) and not goes_live(title)


def goes_live(title: str) -> bool:
    """Whether real people use or visit the thing in this step."""
    return bool(_LIVE.search(title)) and not _READY.search(title)


def _before(tasks: list, task) -> set[str]:
    by_id = {t.id: t for t in tasks}
    seen, stack = set(), list(task.depends_on)
    while stack:
        cur = stack.pop()
        if cur in by_id and cur not in seen:
            seen.add(cur)
            stack.extend(by_id[cur].depends_on)
    return seen


def too_early(tasks: list) -> list[tuple]:
    """(live task, open duties the plan does not put before it), for each such task."""
    duties = [t for t in tasks if t.status != "done" and comes_first(t.title)]
    found = []
    for live in tasks:
        if live.status == "done" or not goes_live(live.title):
            continue
        before = _before(tasks, live)
        if late := [d for d in duties if d.id not in before]:
            found.append((live, late))
    return found


def holding(tasks: list) -> dict[str, list]:
    """The same duties as things a live task waits for. A duty that itself waits for the live
    task is left out: treating both as waiting would leave neither to start."""
    return {
        live.id: [d for d in late if live.id not in _before(tasks, d)]
        for live, late in too_early(tasks)
    }


def put_first(tasks: list) -> None:
    """Makes each live step wait for the duties in the same plan, where that makes no loop."""
    for live_id, late in holding(tasks).items():
        live = next(t for t in tasks if t.id == live_id)
        live.depends_on = [*live.depends_on, *(d.id for d in late)][:20]


def steps_in_order(steps: list[str]) -> list[str]:
    """Steps of one goal follow each other, so its duties are moved ahead of its live step."""
    at = next((n for n, s in enumerate(steps) if goes_live(s)), None)
    if at is None:
        return steps
    rest = steps[at:]
    return [
        *steps[:at],
        *(s for s in rest if comes_first(s)),
        *(s for s in rest if not comes_first(s)),
    ]


def uncovered(tasks: list, description: str, needs: dict) -> list[dict]:
    """Protection this kind of venture needs before it goes live and has no step for."""
    live = next((t for t in tasks if t.status != "done" and goes_live(t.title)), None)
    if live is None:
        return []
    return [
        {"key": key, "text": text.format(live=live.title), "detail": detail}
        for key, about, studios, covers, text, detail in _TOPICS
        if (not studios or any(needs.get(s) for s in studios))
        and about.search(description)
        and not any(covers.search(t.title) and not goes_live(t.title) for t in tasks)
    ]
