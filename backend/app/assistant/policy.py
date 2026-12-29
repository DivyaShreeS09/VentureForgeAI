"""The one place that decides what the assistant may write to a venture's memory.

Whatever the model says or calls, a confirmed fact needs the person's own words, said as a
statement about their real venture. Questions, what-ifs and "don't save this" messages never
write. A hypothetical frame ("suppose...", "for example...") covers the rest of the message,
so a later plain-looking sentence cannot leak out of it. Two independent signals must agree
before a fact is saved: the model's reading of the sentence and these deterministic rules.
Either one can only make saving less likely.
"""

import re
from collections.abc import Sequence

from app.assistant import intent, orchestrator

STANCES = ("stated", "hypothetical", "question")

_FORGET = re.compile(r"\b(?:forget|delete|remove|erase|clear|wipe)\b", re.I)


_KEEP_ALL = re.compile(
    r"\b(?:anything|everything|nothing|any of (?:this|it)|none of (?:this|it))\b", re.I
)


def kept_out(text: str, quote: str | None) -> bool:
    """Whether a "don't save" instruction covers the sentence the quote is in.

    "That" and "this" point at the sentence just before the instruction or the one just after
    it, so an instruction covers the quote's sentence and its neighbours. A statement two
    sentences away stays valid ("I have 2 lakh. What if I charged 499? Don't save that.").
    An instruction about "anything" or "everything" covers the whole message, and so does any
    instruction when there is no quote to place."""
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    cues = [i for i, s in enumerate(sentences) if intent.asks_not_to_save(s)]
    if any(_KEEP_ALL.search(sentences[i]) for i in cues):
        return True
    if not quote:
        return bool(cues)
    wanted = re.sub(r"\s+", " ", quote.lower()).strip()
    here = next(
        (
            i
            for i, s in enumerate(sentences)
            if wanted in re.sub(r"\s+", " ", s.lower())
        ),
        None,
    )
    return bool(cues) if here is None else any(abs(i - here) <= 1 for i in cues)


_ORDER = re.compile(
    r"\s*(?:(?:please|can you|could you)\s+)?(?:mock[- ]?up|draft|sketch|draw|lay out|add|"
    r"move|remove|delete|replace|swap|resize|rotate|rename|change|plan|show|list|"
    r"make (?:the|my|it))\b",
    re.I,
)


def is_order(quote: str) -> bool:
    """An instruction to the assistant ("Mock up an app for my shop") is not what the
    venture is or what the person decided about it."""
    return bool(_ORDER.match(quote))


_NEARBY = re.compile(r"\b(near|nearby|around|close to|next to)\b", re.I)
_OWN = re.compile(r"\b(i|i'm|we|we're|my|our|mine|ours)\b", re.I)


def is_place_search(clause: intent.Clause | None) -> bool:
    """ "Shoe shops near Park Street" looks places up; it does not move the venture."""
    return bool(
        clause
        and not clause.is_declarative
        and _NEARBY.search(clause.text)
        and not _OWN.search(clause.text)
    )


_SOMEONE_ELSE = re.compile(
    r"\b(?:friends?|neighbou?rs?|cousins?|brothers?|sisters?|uncles?|aunts?|relatives?|"
    r"competitors?|competition|rivals?|(?:shop|place|stall|store|one) (?:next door|"
    r"opposite|across the (?:road|street))|(?:another|the other) (?:shop|place|stall|"
    r"store|seller|owner))\b",
    re.I,
)
_US = re.compile(r"\b(?:i|we|us|our|ours|me|i'm|we're|i've|we've)\b", re.I)


def is_someone_elses(clause: intent.Clause | None) -> bool:
    """ "A friend pays 31000 rent" states another person's figure, not this venture's."""
    return bool(
        clause
        and re.search(r"\d", clause.text)
        and _SOMEONE_ELSE.search(clause.text)
        and not _US.search(clause.text)
    )


_BACK_TO_FACT = re.compile(
    r"[.!?]\s+(?=(?:(?:in reality|in fact|actually|really)[, ]+(?:i|we|my|our)|"
    r"(?:i|we) (?:actually|really) (?:have|pay|charge|sell|need)|"
    r"(?:my|our) (?:actual|real))\b)",
    re.I,
)


def user_fact_refusal(
    text: str, quote: str, stance: str, not_for_keeping: Sequence[str] = ()
) -> str | None:
    """Why a fact the model read from the user's message may not be saved, or None.

    `not_for_keeping` is what the model read as imagined or meant to stay unrecorded."""
    if stance != "stated":
        return f"the model read it as {stance}"
    said = intent.squash(quote)
    if any(
        said in part or part in said
        for p in not_for_keeping
        if (part := intent.squash(p))
    ):
        return "the model read it as imagined or not to be kept"
    if kept_out(text, quote):
        return "the user asked for it not to be saved"
    end = text.lower().find(quote.lower())
    seen = text if end < 0 else text[: end + len(quote)]
    # "What if I had 10 lakh? I actually have 4." comes back to what is true.
    if intent.FRAME.search(_BACK_TO_FACT.split(seen)[-1]):
        return "it follows a hypothetical frame"
    clause = intent.clause_of(text, quote)
    if clause is not None and (clause.is_question or clause.is_hypothetical):
        return "it is a question or a what-if"
    return None


def assumption_refusal(user_text: str, value: str) -> str | None:
    """Why the model may not file `value` as its own planning assumption, or None.

    A figure the user wrote is theirs to confirm; the model cannot launder it into memory."""
    if intent.asks_not_to_save(user_text):
        return "the user asked for nothing to be saved"
    proposed = orchestrator.supplied_numbers([value])
    if proposed and proposed <= orchestrator.supplied_numbers([user_text]):
        return "that figure came from the user's message"
    return None


def forget_refusal(user_text: str) -> str | None:
    """Deleting memory is only ever done at the user's request."""
    return (
        None if _FORGET.search(user_text) else "the user did not ask to forget anything"
    )


_DECLINE = re.compile(
    r"\b(won'?t|will not|don'?t want to|do not want to|not going to|prefer not to|"
    r"rather not)\s+(share|say|tell|give|discuss|disclose)\b|\bskip (that|this|it)\b|"
    r"\bnot sharing\b",
    re.I,
)
_TOPIC_WORDS = {
    "budget_inr": re.compile(r"\b(budget|funds?|money|capital|investment)\b", re.I),
    "location": re.compile(r"\b(location|city|area|address)\b", re.I),
    "target_customers": re.compile(r"\b(customers?|clients?|audience|buyers?)\b", re.I),
    "experience": re.compile(r"\bexperience\b", re.I),
}


def declined_topics(text: str) -> list[str]:
    """Essential topics the user refused in plain words, found by code so that the assistant
    stops asking even when the model's own reading of "skip" misses it."""
    found = set()
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if _DECLINE.search(sentence):
            found |= {k for k, word in _TOPIC_WORDS.items() if word.search(sentence)}
    return sorted(found)
