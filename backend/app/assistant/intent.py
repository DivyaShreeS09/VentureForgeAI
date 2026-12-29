"""What a clause of a user message is doing: stating, correcting, asking or imagining.

Memory and routing both need this, and the cheap cases do not need a model. The rules are
deliberately conservative: a clause counts as a plain statement only when nothing in it looks
like a question, a request, a hypothesis or a correction. Anything unclear is reported as
such so the caller can ask the model or the person instead of guessing. English, Hinglish
and Tanglish question words are recognised; text in other scripts is never treated as a
plain statement.
"""

import re
from dataclasses import dataclass, replace

_WORD = r"[a-z']+"

_QUESTION_START = re.compile(
    r"^(?:(?:so|and|but|also|ok|okay|then|now)[, ]+)*"
    r"(?:what|whats|how|why|when|where|which|who|whom|whose|is|are|am|was|were|can|could|"
    r"will|would|should|shall|do|does|did|may|might|"
    # Hinglish and Tanglish question words
    r"kya|kitna|kitne|kitni|kaise|kaisa|kab|kahan|kaun|kyun|kyu|"
    r"enna|evlo|evvalavu|eppadi|epdi|enga|yen|yaar|ethana|"
    r"matlab|batao|bolo)\b",
    re.I,
)

# Words that make a clause something imagined or tried out, not something the person said
# about their venture. "would" and "could" alone are not here: "I would like to open..." is
# a statement.
_HYPOTHETICAL = re.compile(
    r"\b(?:what if|what about|how about|suppose|supposing|imagine|assuming|assume|"
    r"let'?s say|lets say|say i|say we|say an?|hypothetical(?:ly)?|in case|scenario|"
    r"just an? (?:example|illustration)|only an? (?:example|illustration)|"
    r"thought experiment|brainstorm(?:ing)?|thinking aloud|for fun|"
    r"try (?:it )?(?:with|at)|compare (?:with|to)|if|"
    # Hinglish and Tanglish: "agar", "maan lo", "-nu vechukko"
    r"agar|maan (?:lo|lijiye|le)|man lo|farz karo|vechu?kk?o(?:nga)?|vechuppom)\b",
    re.I,
)

# "Do not record it" or "just an example": nothing in such a message is saved, however the
# sentences are split.
_KEEP_OUT = re.compile(
    r"\b(?:do not|don'?t|no need to|must not|never)\b[^.?!]{0,30}"
    r"\b(?:save|record|keep|store|remember|update|change|note|jot|log|"
    r"write down|(?:write|put) (?:it|that|this|any))\b|"
    r"\b(?:keep|stays?|just|only)\b[^.?!]{0,20}\bbetween (?:us|you and me|ourselves)\b|"
    r"\boff the record\b|\bconfidential\b|"
    r"\b(?:save|store|record|note|yaad)\b[^.?!]{0,12}\b(?:mat|nahi|nahin|na|venda+m?|"
    r"venam|panna+dh?a|panna+dheenga)\b|\bmat (?:save|store|record|yaad)\b|"
    r"\bnot be (?:stored|saved|recorded|kept)\b|\bwithout (?:saving|recording)\b|"
    r"\b(?:just|only) an? (?:example|illustration)\b|\bthought experiment\b|"
    r"\bbrainstorm(?:ing)?\b|\bthinking aloud\b",
    re.I,
)


# "No need to ask me, just save it" says the opposite of "do not save it": what is waived is
# the asking. A saving word before the comma ("don't save it, just note it") is left alone.
_SAVE_NOW = re.compile(
    r"\b(?:do not|don'?t|no need|need not|needn'?t|never mind|without)\b"
    r"(?:(?!\b(?:sav|stor|record|keep|remember|not(?:e|ing)|log|writ|put))[^.?!,;—]){0,30}"
    r"[,;—]\s*(?:just|simply|go ahead(?: and)?)\s+(?:save|store|record|keep|note)\b"
    r"(?:\s+(?:it|this|that)\b)?",
    re.I,
)


def without_save_order(text: str) -> str:
    """The message without its "no need to ask, just save it"."""
    return _SAVE_NOW.sub("", text)


def asks_not_to_save(text: str) -> bool:
    return bool(_KEEP_OUT.search(without_save_order(text)))


_CORRECTION = re.compile(
    r"\b(?:actually|correction|i meant|i mean|sorry|rather|instead|my mistake|"
    r"it should be|it is actually|it's actually|that is wrong|that's wrong|"
    r"change (?:my|the|it)\b.*\bto|update (?:my|the|it)\b.*\bto|make (?:it|that|this)|"
    r"no[,.]? (?:it|my|the|i)|not (?:rs\.?|inr|₹)?\s*\d)",
    re.I,
)

# Clauses that ask the assistant to do something, even without a question mark.
_REQUEST_START = re.compile(
    r"^(?:(?:please|pls|kindly|ok|okay|so|and|also|now|then)[, ]+)*"
    r"(?:find|look(?: up| for)?|search|show|give|make|create|draw|design|calculate|compute|"
    r"work out|tell|suggest|compare|list|plan|write|help|introduce|recommend|estimate|"
    r"check|explain|generate|build|prepare|reduce|optimi[sz]e|update|recompute|redo|"
    r"rerun|summari[sz]e|analy[sz]e|identify|figure out|let me know|sketch|draft|outline|"
    r"schedule|set up|put together|lay out|mock up|rework|rank|pick|choose|decide|assign|"
    r"track|monitor|remind|forecast|simulate|convert|break|split|add|"
    r"remove|drop|raise|lower|cut|increase|decrease|don'?t|do not|never|stop|"
    r"batao|bata|dikhao|karo|seyyunga|sollunga|pannunga)\b",
    re.I,
)
_UNSURE = re.compile(
    r"\b(?:no|not|don'?t|do not|never)\b[^.?!]{0,15}\b(?:clue|idea|sure|know|certain)\b"
    r"[^.?!]{0,20}\b(?:what|where|how|which|next|first|start|begin)\b|"
    r"\b(?:feel|feeling|am|i'?m)\b[^.?!]{0,10}\b(?:stuck|lost|overwhelmed|confused)\b",
    re.I,
)
_REQUEST_ANYWHERE = re.compile(
    r"\b(?:can|could|would|will) you\b|\bi (?:need|want|would like|'d like) you to\b|"
    r"\bany (?:idea|ideas|advice|suggestion|suggestions)\b|\badvice\b|\brecommend|"
    # a wish to see or know something is a request; a wish to do something is a plan
    r"\bto (?:see|know|understand|learn|hear|look at|view|visuali[sz]e|compare)\b|"
    r"\bhelp me\b|\b(?:looking|hunting|searching|seeking|scouting) for\b|"
    r"\bi need (?:a|an|some|to know)\b|\bplease\b|"
    r"\bwhere (?:to|do i|should i) (?:start|begin)\b|\bno idea (?:what|where|how)\b|"
    r"\b(?:not sure|don'?t know) (?:what|where|how) to\b|"
    r"\b(?:need|want|require)s? (?:some )?(?:ideas|advice|tips|suggestions|help|guidance|"
    r"pointers|options)\b|\bideas (?:for|on|about)\b|"
    # imperative or "need" endings in Hindi and Tamil written in Latin letters
    r"\b(?:pannunga|seyyunga|sollunga|kudunga|paarunga|batao|bataiye|dikhao|dikhaiye|"
    r"kijiye|karo|chahiye)\b",
    re.I,
)

# A clause is treated as a declarative only if it starts like one: a subject or a number. A
# verb-first clause ("Arrange the equipment...", "Found two vendors...") or a name-first one is
# left to the model, because the rules cannot tell a command from an elided subject.
_DECLARATIVE_START = re.compile(
    r"^(?:(?:actually|honestly|also|and|but|so|well|sorry|currently|already|now|then|"
    r"basically|yes|yeah|no)[, ]+)*"
    r"(?:i|i'm|im|i've|ive|i'd|i'll|we|we're|we've|we'll|our|my|the|a|an|it|it's|its|this|"
    r"that|these|those|they|their|there|he|she|his|her|one|two|three|four|five|six|seven|"
    r"eight|nine|ten|\d[\d,.]*|"
    # Hinglish and Tanglish subjects
    r"hum|hamara|hamare|hamari|mera|meri|mere|main|maine|yeh|ye|woh|naan|naanga|nanga|"
    r"en|enga|namma|nam)\b",
    re.I,
)
# "Rent is 25k", "Monthly footfall has dropped": one or two words, then a copula or auxiliary.
_NOUN_THEN_COPULA = re.compile(
    r"^[\w'’-]+(?: [\w'’-]+)?(?: of [\w'’-]+)? (?:is|are|was|were|has|have|had|will be)\b",
    re.I,
)
_ACKNOWLEDGEMENT = re.compile(
    r"^(?:ok|okay|thanks|thank you|thx|hi|hello|hey|yes|yeah|no|nothing|nope|sure|cool|"
    r"great|fine|hmm+|alright|got it|makes sense|not now|maybe later|never mind|let me "
    r"think(?: about it)?)\b[\w ,.!]*$",
    re.I,
)

_CLAUSE_SPLIT = re.compile(
    r"(?<=[.!?])\s+|\n+|;\s*|,\s+(?=(?:and |but |so |then )?\w)|\s+[-—]\s+"
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass(frozen=True)
class Clause:
    text: str
    is_question: bool
    is_hypothetical: bool
    is_correction: bool  # a correction word anywhere in the clause's sentence
    is_request: bool
    is_declarative: bool = False

    @property
    def is_plain_statement(self) -> bool:
        """Says something about the venture, asks nothing, imagines nothing."""
        return not (self.is_question or self.is_hypothetical or self.is_request)

    @property
    def is_recognised_statement(self) -> bool:
        """A plain statement that also reads like a declarative sentence."""
        return self.is_plain_statement and self.is_declarative


def _has_other_script(text: str) -> bool:
    """True for letters outside Latin script (Devanagari, Tamil...): the rules above do not
    cover them, so such text is never called a plain statement."""
    return any(ch.isalpha() and ord(ch) > 0x024F for ch in text)


def analyse_clause(text: str, *, ends_sentence_with_question: bool = False) -> Clause:
    body = text.strip().strip("\"'")
    low = body.lower()
    question = (
        ends_sentence_with_question
        or body.endswith("?")
        or bool(_QUESTION_START.match(low))
    )
    return Clause(
        text=body,
        is_question=question,
        is_hypothetical=bool(_HYPOTHETICAL.search(low)),
        is_correction=bool(_CORRECTION.search(low)),
        is_request=bool(_REQUEST_START.match(low) or _REQUEST_ANYWHERE.search(low))
        or _has_other_script(body),
        is_declarative=bool(
            _DECLARATIVE_START.match(low)
            or _NOUN_THEN_COPULA.match(low)
            or (len(low.split()) <= 6 and _ACKNOWLEDGEMENT.match(low))
        ),
    )


def clauses(message: str) -> list[Clause]:
    """The message cut into clauses, each analysed on its own.

    A question mark at the end of a sentence makes that sentence's last clause a question; an
    earlier clause ("I have 3 lakh, is that enough?") stays a statement."""
    out: list[Clause] = []
    for sentence in filter(None, (s.strip() for s in _SENTENCE_SPLIT.split(message))):
        parts = [p for p in _CLAUSE_SPLIT.split(sentence) if p and p.strip()]
        corrected = bool(_CORRECTION.search(sentence.lower()))
        # A sentence that opens like a declarative stays one across its commas
        # ("Our rival, a big chain, sells a latte for 180").
        opens_declaratively = bool(parts) and analyse_clause(parts[0]).is_declarative
        for index, part in enumerate(parts):
            last = index == len(parts) - 1
            clause = analyse_clause(
                part, ends_sentence_with_question=last and sentence.endswith("?")
            )
            out.append(
                replace(
                    clause,
                    is_correction=corrected,
                    is_declarative=clause.is_declarative or opens_declaratively,
                )
            )
    return out


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def clause_of(message: str, quote: str) -> Clause | None:
    """The clause an extracted quote came from, or the whole sentence when the quote spans
    several clauses. None if the quote is not in the message."""
    wanted = squash(quote)
    if not wanted:
        return None
    for clause in clauses(message):
        if wanted in squash(clause.text):
            return clause
    for sentence in filter(None, (s.strip() for s in _SENTENCE_SPLIT.split(message))):
        if wanted in squash(sentence):
            return analyse_clause(
                sentence, ends_sentence_with_question=sentence.endswith("?")
            )
    # A quote covering several clauses ("What if I charged 499? Just curious.") is not a
    # plain statement if any clause inside it is a question or a what-if.
    inside = [c for c in clauses(message) if squash(c.text) in wanted]
    return next((c for c in inside if c.is_question or c.is_hypothetical), None)


def asks_for_something(message: str) -> bool:
    """False only when every clause is a recognisable plain statement; the model decides about
    everything else (questions, requests, what-ifs, unfamiliar scripts or sentence shapes)."""
    parts = clauses(message)
    return (
        not parts
        or is_unsure(message)
        or bool(_SAVE_NOW.search(message))
        or any(not c.is_recognised_statement for c in parts)
    )


def is_unsure(message: str) -> bool:
    """The person says they do not know what to do: a request for direction, though it is
    worded as a statement."""
    return bool(_UNSURE.search(message))


def is_small_talk(message: str) -> bool:
    """A greeting, thanks or acknowledgement: nothing to analyse, remember or ask about."""
    text = message.strip().lower()
    return (
        len(text.split()) <= 4
        and "?" not in text
        and bool(_ACKNOWLEDGEMENT.match(text))
    )


# Opens an imagined situation that lasts until the end of the message.
FRAME = re.compile(
    r"\b(?:suppose|supposing|imagine|let'?s say|lets say|what if|assum(?:e|ing)|"
    r"hypothetical(?:ly)?|thought experiment|brainstorm\w*|thinking aloud|for fun|"
    r"for example|for instance|(?:just |only )?an? (?:example|illustration))\b",
    re.I,
)


def is_scenario(text: str) -> bool:
    """True when nothing in this message should be remembered as the venture's real state."""
    return (
        asks_not_to_save(text)
        or bool(FRAME.search(text))
        or any(c.is_hypothetical for c in clauses(text))
    )


# Amounts as written in Indian scripts: "3 லட்சம்", "५० हज़ार". Endings vary ("లక్షల్లో"), so
# the whole word after the stem goes with it.
_UNITS = (
    (r"(?:இலட்ச|லட்ச|लाख|లక్ష)", "lakh"),
    (r"(?:கோடி|करोड़|करोड़|కోటి|కోట్ల)", "crore"),
    (r"(?:ஆயிர|हज़ार|हज़ार|हजार|వేల|వెయ్యి)", "thousand"),
)
_SCRIPT_UNITS = [
    (re.compile(rf"(\d)\s*{stem}[\u0900-\u097f\u0b80-\u0bff\u0c00-\u0c7f]*"), name)
    for stem, name in _UNITS
]
_RUPEE_WORD = re.compile(r"(?:ரூபாய்|ரூ\.?|रुपये|रुपए|रु\.?|రూపాయలు|రూ\.?)\s*(?=\d)")
_DIGITS = str.maketrans("०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯౦౧౨౩౪౫౬౭౮౯", "0123456789" * 3)


def plain_amounts(text: str) -> str:
    """The text with its amounts written the way the readers of figures know them."""
    text = _RUPEE_WORD.sub("₹", text.translate(_DIGITS))
    for pattern, name in _SCRIPT_UNITS:
        text = pattern.sub(rf"\1 {name}", text)
    return text
