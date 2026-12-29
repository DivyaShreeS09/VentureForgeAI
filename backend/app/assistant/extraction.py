"""Turning a user's message into memory, with every item tied to their own words.

The model proposes items as JSON; code decides what is accepted. An item is kept only if its
`quote` really appears in the user's message, and money amounts are computed by code from
that quote, never taken from the model.
"""

import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.assistant import intent, memory, policy
from app.assistant.llm import ChatModel
from app.models.assistant import FACT_KINDS, FactProposal, VentureFact

logger = logging.getLogger(__name__)

# Keys the extractor is steered towards so the same thing is not stored twice under
# different names. Other keys are allowed.
SUGGESTED_KEYS = (
    "idea, business_type, target_customers, budget_inr (money available to start), "
    "rent_inr, price_inr, location, experience, timeline, team, objective, competitors, "
    "suppliers, decision"
)

# budget_inr is only accepted when the user's words (or the question just asked) are about
# money available to start; a rent or a price must never overwrite it.
_BUDGET_WORDS = re.compile(
    r"budget|capital|invest|saving|fund|grant|allocat|allow|earmark|afford|spend|money|"
    r"start(?:ing)? with|"
    r"(?:set|put|kept|laid)\b[^.]{0,20}\b(?:aside|away|by)\b|saved|can put|put(?:ting)? in|put up|"
    # "open a bakery with 3 lakh": an amount with a currency or unit after "with"
    r"\bwith (?:(?:rs\.?|₹|inr)\s*)?\d[\d,.]*\s*(?:lakhs?|lacs?|crores?|k|thousand)\b|"
    r"\bwith (?:rs\.?|₹|inr)\s*\d|"
    r"\b(?:has|have|got) (?:(?:rs\.?|₹|inr)\s*)?\d[\d,.]*\s*(?:lakhs?|lacs?|crores?|k|thousand)\b",
    re.I,
)
# Money held by whoever the venture belongs to: "I have", "the lab has", "was granted".
_HELD = r"(?:have|has|had|got|(?:been|was|were) (?:given|granted|allotted|awarded)|received|raised)"
_HAVE_WORDS = re.compile(rf"\b{_HELD}\b|available", re.I)
_RUNNING_COSTS = re.compile(r"\b(?:costs?|expenses?|overheads?|bills?)\b", re.I)
# "My cost per shop is 40 a month" is the cost of one customer, not of the whole month.
_COST_OF_EACH = re.compile(
    r"\bcosts?\b[^.]{0,20}\b(?:per|each|every|for one)\s+(?!month|year|week|day)[a-z]",
    re.I,
)
_RENT = re.compile(r"\b(?:rent|lease|kiraya|vaadagai|vadagai)", re.I)
_WAGES = re.compile(
    r"\b(?:helper|staff|salar(?:y|ies)|wages?|worker|cook|assistant|employee|driver)s?\b",
    re.I,
)
# "A resort pays 20000 a month" is what a customer pays: "we pay" never reads "pays".
_BUYER_PAYS = re.compile(r"\bpays\b", re.I)
_COST_WORDS = re.compile(
    r"\b(rent|salary|salaries|price|per month|a month|monthly)\b", re.I
)


class ExtractedFact(BaseModel):
    key: str = Field(max_length=60)
    value: str = Field(max_length=500)
    kind: str = "fact"
    quote: str = Field(max_length=500)
    # The model's reading of the sentence; policy.py makes the final decision.
    stance: Literal["stated", "hypothetical", "question"] = "stated"


class Extraction(BaseModel):
    # Read first, before any fact: the parts of the message that must not be kept.
    not_for_keeping: list[str] = Field(default_factory=list, max_length=6)
    facts: list[ExtractedFact] = Field(default_factory=list, max_length=12)
    # Topics the user declined to answer ("skip", "I don't know", "not sure yet").
    skipped: list[str] = Field(default_factory=list, max_length=10)


@dataclass
class ExtractionOutcome:
    written: list[VentureFact] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    # Changes to something the user already said, held for their decision.
    proposed: list[FactProposal] = field(default_factory=list)
    # Keys whose values appeared only in a question or a what-if, so nothing was saved.
    scenario_only: list[str] = field(default_factory=list)
    # Part of the message was imagined or not to be kept.
    set_aside: bool = False
    rejected: int = 0
    # Set when the model's answer could not be used at all.
    malformed: bool = False


_AMOUNT = re.compile(
    r"(?:rs\.?|inr|₹)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*"
    r"(crore|crores|cr|lakh|lakhs|lac|lacs|l|thousand|k)?\b",
    re.IGNORECASE,
)
_MULTIPLIER = {
    "crore": 10_000_000,
    "crores": 10_000_000,
    "cr": 10_000_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "l": 100_000,
    "thousand": 1_000,
    "k": 1_000,
}


def _amounts(text: str) -> list[tuple[int, tuple[str, str]]]:
    """Every rupee amount in `text` as (rupees, (digits, unit)), in order."""
    found = []
    for match in _AMOUNT.finditer(text):
        digits = match.group(1).replace(",", "")
        unit = (match.group(2) or "").lower()
        amount = int(round(float(digits) * _MULTIPLIER.get(unit, 1)))
        if amount >= 1:
            found.append((amount, (digits, unit)))
    return found


def parse_inr(text: str) -> int | None:
    """The first rupee amount in `text` ("3 lakh", "₹3,00,000", "50k"), or None."""
    found = _amounts(text)
    return found[0][0] if found else None


def amount_from_quote(value: str, quote: str) -> int | None:
    """The amount for a money item, always taken from the user's own words.

    The model's reported value must match an amount in the quote (the same figure, or the same
    digits without the unit, as in "3" for "3 lakh"); otherwise the item is refused. If the
    model reported no amount, a quote with exactly one amount is used.
    """
    in_quote = _amounts(quote)
    reported = _amounts(value)
    if not reported:
        return in_quote[0][0] if len(in_quote) == 1 else None
    amount, (digits, unit) = reported[0]
    for quoted_amount, (quoted_digits, _) in in_quote:
        if quoted_amount == amount or (not unit and quoted_digits == digits):
            return quoted_amount
    return None


def _is_about_budget(quote: str, asked_topic: str | None, has_budget: bool) -> bool:
    # A quote can join a budget and a cost ("I have 3 lakh and rent is 25000"): judge each
    # part, or the cost words would hide the budget.
    parts = re.split(r";|,\s|\.\s| and | but ", quote)
    return any(_part_is_about_budget(p, asked_topic, has_budget) for p in parts)


def _part_is_about_budget(
    quote: str, asked_topic: str | None, has_budget: bool
) -> bool:
    if _BUDGET_WORDS.search(quote):
        return True
    if _COST_WORDS.search(quote):
        return False
    # A bare amount counts when it answers a question about money, restates a budget that
    # already exists (a correction), or says "I have ...".
    return bool(
        (asked_topic and _BUDGET_WORDS.search(asked_topic))
        or has_budget
        or _HAVE_WORDS.search(quote)
    )


def _verbatim(item: "ExtractedFact", haystack: str) -> str | None:
    """The quote as the user wrote it. The model sometimes joins two separate sentences into
    one quote; then the first sentence that is verbatim in the message and holds the value
    is used instead, so a fact is not lost and a quote is never one the user did not write."""
    quote = item.quote.strip()
    if quote and _normalize(quote) in haystack:
        return quote
    pieces = [p for p in re.split(r"(?<=[.!?])\s+", quote) if _normalize(p) in haystack]
    digits = re.sub(r"\D", "", item.value)
    for piece in pieces:
        if (
            not digits
            or digits in re.sub(r"\D", "", piece)
            or item.value.lower() in piece.lower()
        ):
            return piece.strip()
    # The model can garble a figure while copying ("1500,000" for "15000"). The person's own
    # sentence is used when it holds the reported value and the same words.
    words = set(re.findall(r"[^\W\d_]+", quote.lower()))
    for sentence in re.split(r"(?<=[.!?])\s+", haystack) if digits and words else []:
        if digits in re.findall(r"\d+", sentence.replace(",", "")) and words == set(
            re.findall(r"[^\W\d_]+", sentence)
        ):
            return sentence
    return None


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _system_prompt() -> str:
    return (
        "You read one message from someone planning a business and extract the facts they "
        "state. Reply with JSON only.\n"
        "Rules:\n"
        '- First fill "not_for_keeping" with every sentence, copied exactly, that pictures '
        "an imagined situation or that the person wants left unrecorded, whatever words they "
        "use. When they ask for something to be left unrecorded, copy the sentence they mean "
        "as well. Usually this list is empty.\n"
        "- Include a fact only if the message itself says it. Never guess or infer.\n"
        '- "quote" must be copied exactly from the message.\n'
        f"- Prefer these keys when they fit: {SUGGESTED_KEYS}.\n"
        "- Output every fact the message states, including ones that repeat or change an "
        "earlier answer; duplicates and corrections are handled for you.\n"
        "- Key meanings: location is the place (city or area); target_customers is the "
        "people who will buy; idea is what the business sells or does; experience is the "
        "user's own background.\n"
        "- Costs such as rent go under their own key (rent_inr), never under budget_inr.\n"
        "- Money amounts: copy the user's words into value (for example '4 lakh'); code "
        "converts them.\n"
        'Example: message "Actually my budget is 4 lakh, not 3." -> '
        '{"facts":[{"key":"budget_inr","value":"4 lakh","quote":"my budget is 4 lakh",'
        '"kind":"fact"}],"skipped":[]}\n'
        'Example: message "rent is around 25k a month" -> {"facts":[{"key":"rent_inr",'
        '"value":"25k","quote":"rent is around 25k a month","kind":"fact"}],"skipped":[]}\n'
        '- "kind" is one of: ' + ", ".join(FACT_KINDS) + ".\n"
        '- "stance" is "stated" only when the person says it is true of their own venture; '
        'use "hypothetical" for what-ifs, examples and imagined figures, and "question" '
        "for something they ask about.\n"
        '- "skipped" lists keys of topics the user declines to answer.\n'
        "- A figure of someone else (a friend, a competitor, another shop) is not a fact "
        "about this venture; leave it out and keep the person's own.\n"
        "- If the message states nothing new, return empty lists."
    )


def _user_prompt(text: str, known: list[VentureFact], asked: str | None) -> str:
    # Only the key names are shown, not the stored values: a value in view makes the model
    # skip restating or correcting it. Versioning is done in code.
    keys = ", ".join(f.key for f in known[:40]) or "(none)"
    asked_text = f"\nThe assistant just asked about: {asked}" if asked else ""
    return f"Keys already in use (reuse them for the same topic): {keys}{asked_text}\n\nMessage:\n{text}"


async def extract(
    model: ChatModel,
    text: str,
    known: list[VentureFact],
    asked_topic: str | None,
) -> Extraction | None:
    """Ask the model for structured items; None if its output is unusable."""
    raw = await model.complete_json(
        [
            {"role": "system", "content": _system_prompt()},
            {
                "role": "user",
                "content": _user_prompt(
                    intent.without_save_order(text), known, asked_topic
                ),
            },
        ],
        Extraction.model_json_schema(),
    )
    try:
        found = Extraction.model_validate(json.loads(raw))
    except (ValueError, ValidationError):
        return None
    # The small model sometimes files a sentence under the list's own name, as if it were a fact.
    misfiled = [f for f in found.facts if f.key == "not_for_keeping"]
    found.facts = [f for f in found.facts if f.key not in Extraction.model_fields]
    found.not_for_keeping += [text for f in misfiled for text in (f.quote, f.value)]
    found.not_for_keeping += await _imagined(model, text, found)
    return found


_IMAGINED_SCHEMA = {
    "type": "object",
    "properties": {"imagined": {"type": "array", "items": {"type": "integer"}}},
    "required": ["imagined"],
}


async def _imagined(model: ChatModel, text: str, found: Extraction) -> list[str]:
    """Quotes the model reads as imagined when that is all it is asked.

    Only sentences that do not open like a plain statement are checked, so an ordinary
    message costs no second call. An unusable answer keeps every checked quote out."""
    doubtful = [
        f.quote
        for f in found.facts
        if f.stance == "stated"
        and (clause := intent.clause_of(text, f.quote))
        and not clause.is_declarative
        and len(f.quote.split()) > 3
    ]
    if not doubtful:
        return []
    numbered = "\n".join(f"{i}. {quote}" for i, quote in enumerate(doubtful, 1))
    raw = await model.complete_json(
        [
            {
                "role": "system",
                "content": "Someone is describing their business. For each numbered "
                "sentence, decide whether it tells you how things are or are planned, or "
                "whether it only pictures a situation to think about. A plan, a goal, a "
                "short note or a price they charge is about the real business. Reply with JSON: "
                "the numbers of the sentences that only picture a situation.",
            },
            {"role": "user", "content": f"Message: {text}\n\nSentences:\n{numbered}"},
        ],
        _IMAGINED_SCHEMA,
    )
    try:
        numbers = {int(n) for n in json.loads(raw)["imagined"]}
    except (ValueError, KeyError, TypeError):
        return doubtful
    return [quote for i, quote in enumerate(doubtful, 1) if i in numbers]


def _is_money(sentence: str, found: tuple) -> bool:
    """A bare count ("we have 40 chairs") is not money: it needs a unit (lakh, k) or a currency."""
    return bool(found[1][1] or re.search(r"₹|\brs\b|\binr\b|rupee", sentence, re.I))


def _stated_budget(text: str, extraction: Extraction) -> list[ExtractedFact]:
    """A plain statement of the money available, when the model missed it.

    The small model sometimes returns nothing for "I have 4 lakh". The amount is read from the
    user's sentence by the same code that checks the model's items, so this adds no new
    way for a figure to enter memory; questions and what-ifs are left out by `apply`."""
    if any(f.key == "budget_inr" for f in extraction.facts):
        return []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        found = _amounts(sentence)
        if (
            len(found) == 1
            and _is_money(sentence, found[0])
            and _HAVE_OR_PUT.search(sentence)
            and intent.analyse_clause(sentence).is_declarative
        ):
            return [
                ExtractedFact(
                    key="budget_inr",
                    value=str(found[0][0]),
                    quote=sentence.strip(),
                )
            ]
    return []


# Only as the opening of its clause: "a version where we charge 650" is imagined.
_SELL_AT = re.compile(
    r"(?:^|(?<=[.,;!?] )|(?<=\band )|(?<=\bbut ))(?:i|we) (?:sell|charge)(?: it| them)?(?: (?:at|for))? "
    r"(?:rs\.?\s*|₹\s*|inr\s*)?\d[\d,.]*(?:\s*(?:lakhs?|lacs?|k|thousand))?",
    re.I,
)


def _stated_price(text: str, extraction: Extraction) -> list[ExtractedFact]:
    """ "I sell at 250", read from the user's own words when the model missed it. Like the
    budget, the figure is still checked by `apply`; the clause is the quote."""
    if any(f.key == "price_inr" for f in extraction.facts):
        return []
    match = _SELL_AT.search(text)
    found = _amounts(match.group(0)) if match else []
    if match is None or len(found) != 1:
        return []
    return [
        ExtractedFact(
            key="price_inr",
            value=str(_amounts(match.group(0))[0][0]),
            quote=match.group(0),
        )
    ]


_HAVE_OR_PUT = re.compile(
    rf"\b{_HELD}\b|\b(?:invest|spend|saved|(?:set|kept|laid) (?:aside|away|by)|put(?:ting)?)\b|"
    r"\b(?:my|our) (?:start-?up )?(?:money|budget|capital|savings) is\b",
    re.I,
)


def apply(
    db: Session,
    startup_id: uuid.UUID,
    user_id: uuid.UUID,
    message_id: uuid.UUID,
    text: str,
    extraction: Extraction | None,
    asked_topic: str | None = None,
) -> ExtractionOutcome:
    outcome = ExtractionOutcome(skipped=policy.declined_topics(text))
    if extraction is None:
        outcome.malformed = True
        return outcome
    outcome.set_aside = bool(extraction.not_for_keeping)
    haystack = _normalize(text)
    seen_keys: set[str] = set()
    for item in [
        *extraction.facts,
        *_stated_budget(text, extraction),
        *_stated_price(text, extraction),
    ]:
        if item.key in seen_keys:
            continue  # the model sometimes repeats an item many times
        quote = _verbatim(item, haystack)
        if quote is None:
            outcome.rejected += 1
            continue
        value = item.value
        try:
            key = memory.normalize_key(item.key)
            if key == "rent_inr" and _WAGES.search(quote) and not _RENT.search(quote):
                key = "wages_inr"  # "a helper gets 12000" has been filed as rent
            elif key in ("rent_inr", "monthly_costs_inr") and _COST_OF_EACH.search(
                quote
            ):
                key = "cost_per_sale_inr"
            elif (
                key == "rent_inr"
                and _RUNNING_COSTS.search(quote)
                and not _RENT.search(quote)
            ):
                key = "monthly_costs_inr"  # nor are "my monthly costs"
            elif (
                key == "rent_inr"
                and _BUYER_PAYS.search(quote)
                and not _RENT.search(quote)
            ):
                key = "price_inr"
            if key.endswith("_inr"):
                # Amounts are computed from the user's own words, never from the model.
                amount = amount_from_quote(item.value, quote)
                if amount is None or (
                    key == "budget_inr"
                    and not _is_about_budget(
                        quote,
                        asked_topic,
                        memory.current_fact(db, startup_id, key) is not None,
                    )
                ):
                    outcome.rejected += 1
                    continue
                value = str(amount)
            kind = item.kind if item.kind in FACT_KINDS else "fact"
            clause = intent.clause_of(text, quote)
            if policy.is_someone_elses(clause) or (
                key == "location"
                and asked_topic != "location"
                and policy.is_place_search(clause)
            ):
                outcome.rejected += 1
                continue
            if (
                key in ("idea", "decision") and policy.is_order(quote)
            ) or policy.user_fact_refusal(
                text, quote, item.stance, extraction.not_for_keeping
            ):
                outcome.scenario_only.append(key)
                continue
            seen_keys.add(item.key)
            result = memory.record_statement(
                db,
                startup_id,
                key,
                value,
                user_id=user_id,
                source=f"message:{message_id}",
                quote=quote,
                kind=kind,
                is_correction=bool(clause and clause.is_correction),
            )
        except memory.InvalidMemory:
            outcome.rejected += 1
            continue
        if result.status == "written" and result.fact is not None:
            outcome.written.append(result.fact)
        elif result.status == "proposed" and result.proposal is not None:
            outcome.proposed.append(result.proposal)
    logger.info(
        "assistant extraction: proposed=%s written=%s rejected=%d",
        [f.key for f in extraction.facts],
        [f.key for f in outcome.written],
        outcome.rejected,
    )
    for topic in extraction.skipped:
        try:
            key = memory.normalize_key(topic)
        except memory.InvalidMemory:
            continue
        if key not in outcome.skipped:
            outcome.skipped.append(key)
    return outcome
