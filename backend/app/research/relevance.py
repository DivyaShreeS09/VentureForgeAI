"""Which search results are about the founder's subject.

Public indexes match words, so "charging bench" also finds blasting charges and electric cars.
The founder's search words and their own description decide the sense here; nothing extra is
sent out. Whatever is set aside is listed with the reason, never silently dropped."""

import re

from pydantic import BaseModel

# How many to ask a source for, so that enough are left once other subjects are set aside.
POOL = 25


class SetAside(BaseModel):
    title: str
    url: str = ""
    reason: str


_WORD = re.compile(r"[^\W\d_]{3,}")
_PLAIN = frozenset(
    "the and for with from that this their them into your our who are how can use using based "
    "study new design small".split()
)
_PHONES = r"\b(?:smart|mobile |cell)?phones?|\bmobiles?\b|\busb\b|\bgadg\w+|\bhandheld|\blaptops?"
_VEHICLES = (
    r"\b(?:electric|plug-?in|hybrid) (?:\w+ )?(?:vehicles?|cars?|bus(?:es)?|trucks?|mobility)"
    r"|\be-?(?:vehicles?|mobility|bus(?:es)?|scooters?|bikes?)\b|\bevs?\b|\bevse\b|\bv2g\b"
    r"|\bvehicles?\b|\byachts?\b"
)
# (a word with several meanings, the founder's meaning, the other one, what the other is about)
_SENSES = (
    (r"\bcharg", _PHONES, _VEHICLES, "electric vehicles, not phones"),
    (r"\bcharg", _VEHICLES, _PHONES, "phones, not vehicles"),
    (
        r"\bcharg",
        rf"{_PHONES}|{_VEHICLES}|\bbatter",
        r"\bblast|\bexplosi|\bborehole|\brock\b",
        "explosive charges, not electric charging",
    ),
    (
        r"\bplants?\b",
        r"\bcaf|\bgarden|\bgreen|\bnurser|\bpotted|\bhouseplant",
        r"\bpower plants?\b|\bnuclear|\btreatment plants?\b|\bprocess plants?\b",
        "industrial plants, not greenery",
    ),
    (
        r"\bqueue",
        r"\bclinic|\bpatient|\bhospital|\bcustomer|\bwaiting",
        r"\bpacket|\brouter|\bnetwork traffic|\bmessage queue",
        "computer networks, not people waiting",
    ),
)


def _has(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, re.IGNORECASE))


def _stems(text: str) -> set[str]:
    words = _WORD.findall(text.casefold())
    return {re.sub(r"(ing|ers?|ed|es|s)$", "", w) or w for w in words} - _PLAIN


def sift(
    query: str, about: str, items: list, limit: int
) -> tuple[list, list[SetAside]]:
    """(the items to show, best match first; those about something else). `about` is what the
    founder says the venture is. An item has a title and, in some sources, an abstract."""
    subject = f"{query} {about}"
    asked = _stems(query)
    kept, aside = [], []
    for rank, item in enumerate(items):
        text = f"{item.title} {getattr(item, 'abstract', '')}"
        reason = next(
            (
                f"This looks to be about {other}."
                for word, mine, theirs, other in _SENSES
                if _has(word, subject)
                and _has(mine, subject)
                # Someone who names the other meaning wants it too.
                and not _has(theirs, subject)
                and _has(theirs, text)
                and not _has(mine, item.title)
            ),
            None,
        )
        if reason:
            aside.append(SetAside(title=item.title, url=item.url, reason=reason))
            continue
        item.mentions = sorted(
            w
            for w in dict.fromkeys(_WORD.findall(query.casefold()))
            if _stems(w) & _stems(text)
        )
        kept.append((-len(_stems(text) & asked), rank, item))
    kept.sort(key=lambda row: row[:2])
    return [item for *_, item in kept[:limit]], aside[:10]
