"""Rules of the Network: which roles may send which request, and why two people or a listing
and a person might suit each other.

Matching is plain overlap between what two people typed in. It is an explanation, not a
prediction: there is no score, and nothing here says a collaboration would succeed."""

# kind -> (roles that may send, roles that may receive)
REQUESTS: dict[str, tuple[set[str], set[str]]] = {
    "collaboration": (
        {"founder", "collaborator", "researcher"},
        {"founder", "collaborator", "researcher"},
    ),
    "mentorship": ({"founder", "collaborator"}, {"mentor"}),
    "quotation": ({"founder"}, {"supplier"}),
    "research": ({"founder", "collaborator", "researcher"}, {"researcher"}),
    "interest": ({"investor"}, {"founder"}),
}
# listing kind -> roles that may publish it
LISTINGS: dict[str, set[str]] = {
    "collaboration": {"founder", "collaborator"},
    "research": {"researcher"},
    "supplier": {"supplier"},
    "venture_summary": {"founder"},
}
# listing kind -> the request kind it receives
LISTING_REQUEST = {
    "collaboration": "collaboration",
    "research": "research",
    "supplier": "quotation",
    "venture_summary": "interest",
}
# Who each people-search looks for, by the role of the person searching.
LOOKING_FOR = {
    "founder": ("collaborator", "researcher", "mentor", "supplier"),
    "collaborator": ("founder", "researcher"),
    "researcher": ("founder", "collaborator"),
    "mentor": ("founder",),
    "investor": ("founder",),
    "supplier": ("founder",),
}


def _words(values) -> dict[str, str]:
    """Lower-cased comparison key -> the text as typed, for a list of phrases."""
    found = {}
    for value in values or []:
        text = " ".join(str(value).split())
        if text:
            found.setdefault(text.casefold(), text)
    return found


def _overlap(mine, theirs) -> list[str]:
    a, b = _words(mine), _words(theirs)
    return [a[k] for k in a if k in b]


def explain(me: dict, other: dict, needs: list[str] | None = None) -> list[str]:
    """Plain reasons two entries overlap. `me` and `other` hold skills, expertise,
    interests, industries and location as typed; `needs` are skills a venture asked for."""
    reasons = []
    if needs:
        hit = _overlap(
            needs, list(other.get("skills", [])) + list(other.get("expertise", []))
        )
        if hit:
            reasons.append(f"Has skills the venture asked for: {', '.join(hit)}.")
    industries = _overlap(me.get("industries"), other.get("industries"))
    if industries:
        reasons.append(f"Both list the industry: {', '.join(industries)}.")
    interests = _overlap(
        list(me.get("interests", [])) + list(me.get("skills", [])),
        list(other.get("interests", [])) + list(other.get("expertise", [])),
    )
    if interests:
        reasons.append(f"Interests and skills overlap: {', '.join(interests)}.")
    here, there = (
        (me.get("location") or "").strip(),
        (other.get("location") or "").strip(),
    )
    if here and there and here.casefold() == there.casefold():
        reasons.append(f"Both are in {there}.")
    return reasons


def rank(me: dict, others: list[dict], needs: list[str] | None = None) -> list[dict]:
    """Entries with at least one shared item, most shared items first, each with its reasons.
    Ties keep the order given, so the result is repeatable."""
    scored = []
    for position, other in enumerate(others):
        reasons = explain(me, other, needs)
        if reasons:
            scored.append((-len(reasons), position, {**other, "reasons": reasons}))
    return [entry for _, _, entry in sorted(scored, key=lambda t: t[:2])]
