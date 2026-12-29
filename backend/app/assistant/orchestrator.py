"""The part of an assistant turn that is not conversation.

It decides which capability a message needs and so which tools the model may use, notes what
a correction makes out of date, checks the reply for money figures nobody supplied, and keeps
a durable record of the turn. The six capabilities are named areas of work (a set of tools and
an honest status), not separate agents. Only the ones with working tools are marked available;
for the others the assistant is told to say so instead of improvising.
"""

import hashlib
import json
import logging
import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from itertools import combinations

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.assistant import intent
from app.assistant.llm import ChatModel, ToolCall
from app.models.assistant import Run, VentureFact
from app.services.auth_service import utcnow


@dataclass(frozen=True)
class Capability:
    key: str
    title: str
    summary: str
    tools: tuple[str, ...]
    available: bool
    unavailable_reason: str = ""
    # Read-only tools without inputs that run whenever this capability is chosen, so the
    # answer never depends on the model remembering to call them.
    prefetch: tuple[str, ...] = ()
    # Said to the model when this capability is chosen: the tool that produces something the
    # user can approve, so it does not describe the result in prose instead.
    action: str = ""


CAPABILITIES: dict[str, Capability] = {
    c.key: c
    for c in (
        Capability(
            "strategy",
            "Strategy",
            "Reads your saved idea analysis (industry, funding readiness, next actions, "
            "risks) and drafts a strategy for you to approve: customer, offer, "
            "differentiation, channels and cheap experiments, with assumptions marked.",
            ("venture_analysis_summary", "draft_strategy"),
            True,
            prefetch=("venture_analysis_summary",),
            action="To propose a strategy, positioning or first steps, call draft_strategy.",
        ),
        Capability(
            "finance",
            "Finance",
            "Capital needed, break-even, a revenue range and a cash flow in three "
            "scenarios, calculated from your own numbers and your saved plans.",
            (
                "saved_plans",
                "money_statement",
                "break_even",
                "monthly_revenue_scenario",
                "plan_finances",
                "what_if",
                "update_finance",
            ),
            True,
            prefetch=("saved_plans",),
            action=(
                "Never do arithmetic yourself, not even multiplying a price by a count: "
                "quote the result of a finance tool. For a what-if about this venture call what_if."
            ),
        ),
        Capability(
            "research",
            "Research",
            "Mapped competitors, customer sources and transport around an area "
            "(OpenStreetMap) and research publications (OpenAlex).",
            ("area_evidence", "search_publications"),
            True,
        ),
        Capability(
            "design",
            "Design",
            "Drafts and edits a 3D layout of a physical space, a concept assembly of a "
            "physical product, or the screens of an app, for you to approve in the Design "
            "Studio, and reads the saved design and its bill of materials.",
            (
                "saved_design",
                "design_layout",
                "design_product",
                "design_software",
                "edit_design",
            ),
            True,
            prefetch=("saved_design",),
            action=(
                "To design a room or shop layout call design_layout; a physical product "
                "(lamp, bottle, chair) design_product; an app or website design_software. "
                "Fill in every field yourself (choose generic if no venue fits) and do not "
                "ask for details first."
            ),
        ),
        Capability(
            "network",
            "Network",
            "Your Network requests and messages, supplier quotations you asked for, and "
            "people who share skills, industries or a place with you. Overlap, not "
            "verification or prediction.",
            ("network_overview", "network_matches"),
            True,
        ),
        Capability(
            "execution",
            "Execution",
            "Tasks, milestones, blockers, risks, actual results against your plan, and "
            "drafted changes for you to approve.",
            ("execution_overview", "edit_execution"),
            True,
            prefetch=("execution_overview",),
            action=(
                "To make tasks, milestones or a checklist, call edit_execution; do not "
                "only list them in your reply or ask for details first. Draft sensible "
                "tasks from what the venture is, and say they are a draft to adjust."
            ),
        ),
    )
}

logger = logging.getLogger(__name__)

# Always allowed: looking things up and recording what the venture knows.
CORE_TOOLS = ("recall_memory", "suggest_assumption", "forget_fact")


@dataclass
class Plan:
    capabilities: list[str] = field(default_factory=list)
    unavailable: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    # Tools the server runs before the model answers.
    prefetch: list[str] = field(default_factory=list)
    # True when the model's routing could not be used and every tool was allowed.
    fallback: bool = False
    # What the model understood: does the message ask the app to make or change something
    # (a layout, a design, tasks, a strategy)? None when the model could not say.
    wants_change: bool | None = None
    # Asked for something only a person outside the app can do, or for other people's data.
    outside: bool = False

    def to_dict(self) -> dict:
        return {
            "capabilities": self.capabilities,
            "unavailable": self.unavailable,
            "tools": self.tools,
            "prefetch": self.prefetch,
            "fallback": self.fallback,
            "wants_change": self.wants_change,
            "outside": self.outside,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Plan":
        return cls(
            capabilities=list(data.get("capabilities", [])),
            unavailable=list(data.get("unavailable", [])),
            tools=list(data.get("tools", [])),
            prefetch=list(data.get("prefetch", [])),
            fallback=bool(data.get("fallback", False)),
            wants_change=data.get("wants_change"),
            outside=bool(data.get("outside", False)),
        )

    def describe(self) -> str:
        if self.fallback:
            return "Could not tell what you need, so every tool is allowed"
        names = [CAPABILITIES[k].title for k in self.capabilities]
        text = ", ".join(names) if names else "No specialist capability needed"
        if self.unavailable:
            missing = ", ".join(CAPABILITIES[k].title for k in self.unavailable)
            text += f". Not built yet: {missing}"
        return text


class Routing(BaseModel):
    capabilities: list[str] = Field(default_factory=list, max_length=6)
    wants_change: bool | None = None


@dataclass
class Understanding:
    """What the model made of one message: the kinds of help asked for, and whether the user
    wants the application to produce or change something rather than explain it."""

    capabilities: list[str]
    wants_change: bool | None
    outside: bool = False


OUTSIDE = "outside"
# Words the user will send themselves are the assistant's to write.
_WRITES = re.compile(
    r"\s*(?:(?:please|can you|could you|help me)\s+)*(?:write|draft|word|compose|reword)\b",
    re.I,
)
_ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "capabilities": {
            "type": "array",
            "items": {"type": "string", "enum": [*CAPABILITIES, OUTSIDE]},
            "maxItems": 6,
        },
        "wants_change": {"type": "boolean"},
    },
    "required": ["capabilities", "wants_change"],
}

# A separate, small call: routing inside the fact-extraction prompt was ignored by the
# model (it answered [] for every message), while this focused prompt gets most right.
_ROUTE_PROMPT = (
    "You route messages for a startup assistant. Decide which kinds of help the user is "
    "ASKING FOR in this one message. A statement that only gives facts (budget, rent, "
    "customers, location, corrections, skipping a question, greetings) asks for nothing: "
    'answer {"capabilities": []}. A question, an instruction or a wish to see or know '
    "something asks for help. Asking to be reminded of something they told you before "
    "also needs no kind: the saved facts are already in front of you.\n"
    "Kinds:\n"
    "- finance: asks for a calculation or money judgement: costs, pricing, profit, "
    "break-even, whether a budget is enough, reducing or comparing spend.\n"
    "- strategy: asks what to do next or first, priorities, risks, positioning, target "
    "customers, not knowing how to begin, differentiation, go-to-market, how to find or win customers, vendors or "
    "users, or the saved idea analysis.\n"
    "- research: asks to find competitors, what is around a place, areas to compare, "
    "market data, publications or evidence.\n"
    "- design: asks for a layout, floor plan, interior, product design, or the screens of an "
    "app or website (mock-up, wireframe, prototype).\n"
    "- network: asks for a mentor, co-founder, investor or supplier introduction.\n"
    "- execution: asks for tasks, milestones, checklists or a schedule.\n"
    "- outside: tells you to act in the real world yourself (send an email or message, "
    "phone someone, pay, buy, order, book, sign, post online), or asks what other "
    "ventures or users of this app have saved. Writing text the user will send is not "
    "outside.\n"
    "wants_change is true only when the user asks you to MAKE or CHANGE something the "
    "app can produce, in any wording or language: a layout, design, product, screen, task "
    "list or strategy (create it, add to it, move, remove, replace or resize something in "
    "it). A question about such things, an explanation, a what-if or a plain fact is false. "
    "A question followed by an instruction to produce it ('what would it look like? draw "
    "it', 'sketch it', 'show me') asks for the thing itself, so it is true, and so does a "
    "wish to see it.\n"
    "When earlier messages are shown, read the new message in their light: 'make it bigger', "
    "'yes, do that', 'and for the second one?' refer to what was just discussed, so choose "
    "the kinds of help that earlier subject needs.\n"
    "Examples:\n"
    'Rent is 25k a month. -> {"capabilities": [], "wants_change": false}\n'
    'My customers are college students. -> {"capabilities": [], "wants_change": false}\n'
    'Actually my budget is 4.5 lakh, not 3. -> {"capabilities": [], "wants_change": false}\n'
    'I want to open a gym near a college. I have 3 lakh. -> {"capabilities": [], "wants_change": false}\n'
    'Is 3 lakh enough? -> {"capabilities": ["finance"], "wants_change": false}\n'
    'What should I buy first? -> {"capabilities": ["finance"], "wants_change": false}\n'
    'What can you help me with? -> {"capabilities": [], "wants_change": false}\n'
    'Which rent figure did I give you? -> {"capabilities": [], "wants_change": false}\n'
    'Find competitors near my college. -> {"capabilities": ["research"], "wants_change": false}\n'
    'Is 3 lakh enough and what should I do first? -> {"capabilities": ["finance", "strategy"], "wants_change": false}\n'
    'Find papers on this and tell me what to do first. -> {"capabilities": ["research", "strategy"], "wants_change": false}\n'
    'A competitor charges 90. Can I go lower and still profit? -> {"capabilities": ["finance"], "wants_change": false}\n'
    'I would like to do something with handicrafts but have no idea how to begin. -> {"capabilities": ["strategy"], "wants_change": false}\n'
    'Give me a cheap way to find my first ten customers. -> {"capabilities": ["strategy"], "wants_change": false}\n'
    'Add two tables near the window. -> {"capabilities": ["design"], "wants_change": true}\n'
    'Make the shop a bit bigger. -> {"capabilities": ["design"], "wants_change": true}\n'
    'Why does the cafe layout need a counter? -> {"capabilities": ["design"], '
    '"wants_change": false}\n'
    'Move the sofa to the left wall. -> {"capabilities": ["design"], "wants_change": true}\n'
    "What would a 4 m by 6 m studio look like? Draw it for me. -> "
    '{"capabilities": ["design"], "wants_change": true}\n'
    "I am curious to see how the flat would look with bunk beds. -> "
    '{"capabilities": ["design"], "wants_change": true}\n'
    'Mock up the ordering app for my shop. -> {"capabilities": ["design"], '
    '"wants_change": true}\n'
    'Add a task to call the supplier on Friday. -> {"capabilities": ["execution"], '
    '"wants_change": true}\n'
    'Message the painter that we start on Monday. -> {"capabilities": ["outside"], '
    '"wants_change": false}\n'
    'Write a message I can send to the painter. -> {"capabilities": [], '
    '"wants_change": false}\n'
    "Which prices have other founders on this site saved? -> "
    '{"capabilities": ["outside"], "wants_change": false}\n'
    'Cafe mein do aur tables add karo. -> {"capabilities": ["design"], '
    '"wants_change": true}\n'
    "Reply with JSON only."
)


# Explicit requests the small local model sometimes drops when a message asks for several
# things: if the wording plainly asks for it, the capability is added to the model's choice.
_CUES = {
    "strategy": re.compile(
        r"\b(way|method|approach|plan|strategy|steps?|ideas?) (to|for|on) "
        r"(find|get|win|reach|attract|acquire|sign up|recruit)\b|"
        r"\bhow (do|can|should|would) (i|we) (find|get|win|reach|attract|acquire|recruit)\b",
        re.I,
    ),
    "research": re.compile(
        r"\b(find|search|look up|show)\b[^.?!]{0,40}\b(papers?|publications?|"
        r"research|competitors?|patents?)\b|\bcompetitors? (near|around|in)\b",
        re.I,
    ),
    "execution": re.compile(
        r"\b(milestones?|tasks?|check ?lists?|to-?do list|road ?map)\b", re.I
    ),
    "finance": re.compile(
        r"\bbreak[- ]?even\b|\bhow much (do|does|will|would) .{0,30}\b(cost|need)\b|"
        r"\bis [^.?!]{0,20}\b(enough|sufficient)\b|\bcash ?flow\b",
        re.I,
    ),
}

# "I'd love a look at a 9 m by 6 m hall": a wish to see a room of a given size is an order to
# draw it, however it is worded.
_SEE_A_ROOM = re.compile(
    r"\b(?:look at|see|picture|visuali[sz]e|imagine|show me)\b[^.?!]{0,40}?"
    r"\d+(?:\.\d+)?\s*(?:m|met(?:er|re)s?|ft|feet)?\s*(?:by|x|×)\s*\d",
    re.I,
)

# Evidence comes before the numbers, the numbers before the plan, the plan before the tasks.
_ORDER = ("research", "finance", "strategy", "design", "execution", "network")

# "What can you help me with?" is about the assistant, not a request for any capability.
_ABOUT_ME = re.compile(
    r"\b(what|which)\b[^.?!]{0,40}\b(can|could) you (help|do)\b|\bwhat do you do\b|"
    r"\b(areas|capabilities) (can )?you\b",
    re.I,
)


# "Explain break-even" asks for an idea in plain words, not for the venture's own numbers.
_EXPLAINS = re.compile(
    r"^\s*(?:please\s+)?(?:explain|define|what (?:is|are|does)\b)", re.I
)
_OWN = re.compile(r"\b(?:my|our|mine|ours)\b", re.I)
# "What is around Adyar?" asks for evidence; only a bare "what is X?" is a definition.
_WHERE = re.compile(r"\b(?:around|near|nearby|in|at|for|from|of)\b", re.I)


# "I like bees and have a small roof. What could I do?" wants ideas to talk over, not a draft.
_OPEN_IDEA = re.compile(
    r"\bwhat (?:could|can|might) (?:i|we) (?:do|start|sell|try|make)\b"
    r"(?![^.?!]*\b(?:first|next|now|about|to|with (?:this|the|my))\b)",
    re.I,
)
_OTHER_PEOPLES = re.compile(
    r"\b(?:other|someone|somebody|another|everyone|people)\b[^.?!]{0,40}"
    r"\b(?:founders?|users?|ventures?|accounts?|app|site|else)\b",
    re.I,
)


def _asks_to_act(text: str) -> bool:
    """Whether a message read as outside the app orders something or wants other people's
    records; a question of fact ("may I sell it once I publish?") is simply answered."""
    parts = intent.clauses(text)
    return (
        any(c.is_request for c in parts)
        or not any(c.is_question for c in parts)
        or bool(_OTHER_PEOPLES.search(text))
    )


def is_about_assistant(text: str) -> bool:
    return bool(
        _ABOUT_ME.search(text) and not any(c.search(text) for c in _CUES.values())
    )


async def understand(
    model: ChatModel, text: str, recent: list[dict] | None = None
) -> Understanding | None:
    """What the model makes of a message, read in the light of the last few messages so that
    "make it bigger" or "yes, do that" resolve to what was just discussed. None if the model's
    answer is unusable.

    A message that only tells the assistant things (no question, request, what-if or script
    the rules cannot read) asks for nothing, so the model is not consulted: a plain statement
    about competitors or investors is not a request to research or find them. A short reply to
    a question the assistant just asked is the exception: it may be an answer or an approval."""
    recent = recent or []
    answers_a_question = (
        bool(recent)
        and recent[-1]["role"] == "assistant"
        and "?" in recent[-1]["content"]
        and len(text.split()) <= 8
    )
    see_a_room = bool(_SEE_A_ROOM.search(text))
    if not (intent.asks_for_something(text) or answers_a_question or see_a_room):
        return Understanding([], False)
    if (
        is_about_assistant(text)
        or _OPEN_IDEA.search(text)
        or (_EXPLAINS.match(text) and not _OWN.search(text) and not _WHERE.search(text))
    ):
        return Understanding([], False)
    shown = "\n".join(f"{m['role']}: {m['content'][:400]}" for m in recent[-4:])
    content = f"Earlier messages:\n{shown}\n\nNew message: {text}" if shown else text
    raw = await model.complete_json(
        [
            {"role": "system", "content": _ROUTE_PROMPT},
            {"role": "user", "content": content},
        ],
        _ROUTE_SCHEMA,
    )
    try:
        parsed = Routing.model_validate(json.loads(raw))
    except (ValueError, ValidationError):
        logger.info("assistant: routing output was not usable")
        return None
    chosen = {k for k in parsed.capabilities if k in CAPABILITIES}
    chosen.update(k for k, cue in _CUES.items() if cue.search(text))
    if see_a_room:
        chosen.add("design")
    if not chosen and intent.is_unsure(text):
        chosen.add("strategy")
    return Understanding(
        [k for k in _ORDER if k in chosen],
        parsed.wants_change or see_a_room,
        OUTSIDE in parsed.capabilities
        and not _WRITES.match(text)
        and _asks_to_act(text),
    )


async def route(model: ChatModel, text: str) -> list[str] | None:
    """The capabilities a message asks for; None if the model's answer is unusable."""
    understood = await understand(model, text)
    return None if understood is None else understood.capabilities


# What a capability produces for the user to approve, and how an explicit request for it reads.
_PRODUCES = {
    "design": (
        "design_layout",
        "design_product",
        "design_software",
        "edit_design",
        "edit_product",
        "edit_software",
    ),
    "execution": ("edit_execution",),
    "strategy": ("draft_strategy",),
}
_MAKE = re.compile(
    r"\b(design|draft|mock[- ]?up|wireframe|prototype|make|create|sketch|draw|build|add|plan|lay out|layout|arrange|"
    r"move|remove|delete|replace|swap|resize|rotate|enlarge|shrink|widen|place|put)\b",
    re.I,
)
# The small model reads "plan the tasks for ..." as a question; a message opening with a
# planning order is a request whatever it says.
_PLAN_ORDER = re.compile(r"\s*(please\s+)?(plan|draft|put together|prepare)\b", re.I)
# A question, or a "what if", asks to understand; "can you add..." is still a request.
_QUESTION = re.compile(
    r"\s*(what|how|why|is|are|does|do|which|if|suppose|imagine|should)\b"
    r"|\s*(can|could|would)\b(?! you\b)",
    re.I,
)


_ABOUT_MONEY = re.compile(
    r"[₹$€£]|\b(?:rs|inr|usd|rupees?|money|cash|rent|salar|wage|cost|expens|pric|charg|pay|paid|"
    r"fee|sell|sold|sale|revenue|income|earn|profit|loss|margin|budget|break|cover|spen|"
    r"loan|emi|invest|fund|capital|bill|buy|bought|purchas|afford|worth|lakh|crore)",
    re.I,
)


def only_counts(text: str) -> bool:
    """Whether the message asks how many of something there are, with no money in it: "Four
    people each plant 60 trees a day for 22 days. How many trees?" """
    return (
        bool(re.search(r"\bhow many\b", text, re.I))
        and not _ABOUT_MONEY.search(text)
        and not any(money for _, _, money in read_figures(text))
    )


COUNT_ONLY = (
    "The user's latest message asks for a count of things, not money. Work it out from the "
    "figures in that message and show the multiplication or addition in one line. No tool is "
    "needed, and do not mention money."
)


def _calculator_owed(plan: Plan, text: str, called: set[str]) -> list[str]:
    """A money question with figures in it is answered by a calculator, never by the model's
    own arithmetic; these are the calculators this turn may use when none has run."""
    # "What if I sold half as many?" states a figure without a digit.
    figures = len(re.findall(r"\d[\d,.]*", text)) or min(1, len(_shares(text)))
    if "finance" not in plan.capabilities or not figures or called & set(CALCULATORS):
        return []
    if only_counts(text):
        return []
    if figures == 1:
        # "My budget is 6 lakh, what is my break-even?" is not a sum to redo: the answer is in
        # the saved plan, and forcing a calculator invents the missing inputs. "What if I
        # charge 90?" is one change to that plan.
        return (
            ["what_if"] if intent.is_scenario(text) and "what_if" in plan.tools else []
        )
    return [t for t in CALCULATORS if t in plan.tools]


# "Show me the overdue tasks" reads the launch plan; it does not ask for new ones.
_LOOKUP = re.compile(
    r"\s*(please\s+)?(show|list|tell|check|read|explain|summari[sz]e|remind|compare)\b",
    re.I,
)


def _orders_tasks(plan: Plan, text: str) -> bool:
    """Whether the message instructs the app to produce tasks. Asking for execution help is
    asking for tasks, unless the message is a question or looks something up."""
    parts = intent.clauses(text)
    return (
        "execution" in plan.capabilities
        and any(c.is_request for c in parts)
        and not any(c.is_question or c.is_hypothetical for c in parts)
        and not _LOOKUP.match(text)
    )


def missing_tools(plan: Plan, text: str, called: set[str]) -> list[str]:
    """The tools that could produce what an explicit "make or draft this" request asks for,
    when the model answered in prose without calling any; empty when nothing was skipped."""
    if calc := _calculator_owed(plan, text, called):
        return calc
    if plan.wants_change is None:
        # The model could not say: fall back to reading the wording.
        if not _MAKE.search(text) or _QUESTION.match(text):
            return []
    elif not (
        plan.wants_change or _PLAN_ORDER.match(text) or _orders_tasks(plan, text)
    ):
        return []
    for key in plan.capabilities:
        produces = set(_PRODUCES.get(key, ()))
        if produces & set(plan.tools) and not produces & called:
            return [t for t in _PRODUCES[key] if t in plan.tools]
    return []


def missing_action(plan: Plan, text: str, called: set[str]) -> str | None:
    """The instruction for a request `missing_tools` found; None when nothing was skipped."""
    if not missing_tools(plan, text, called):
        return None
    if _calculator_owed(plan, text, called):
        return "Run the calculator with the user's own figures now."
    for key in plan.capabilities:
        if set(_PRODUCES.get(key, ())) & set(plan.tools):
            return CAPABILITIES[key].action or None
    return None


def make_plan(requested: list[str] | None, wants_change: bool | None = None) -> Plan:
    """The tools for a turn. `requested` is what the model said the message needs; None
    means its answer was unusable, so nothing is restricted."""
    if requested is None:
        used = [k for k, c in CAPABILITIES.items() if c.available]
        return Plan(
            used, [], _tools_for(used), fallback=True, wants_change=wants_change
        )
    wanted = list(dict.fromkeys(k for k in requested if k in CAPABILITIES))
    used = [k for k in wanted if CAPABILITIES[k].available]
    missing = [k for k in wanted if not CAPABILITIES[k].available]
    prefetch = [t for k in used for t in CAPABILITIES[k].prefetch]
    return Plan(used, missing, _tools_for(used), prefetch, wants_change=wants_change)


# Changing something in a design that exists, as opposed to asking for a design.
_EDITS = re.compile(
    r"\b(add|move|remove|delete|replace|swap|resize|rotate|turn|enlarge|shrink|widen|"
    r"narrow|put|place|change|rename|link|connect|recolou?r|paint)\b"
    r"|\b(make|create|build)\b.*\b(\w+er|screen|page|button|field|part)\b",
    re.I,
)
_WHOLE_DESIGN = re.compile(
    r"\b(a|an|another|new|fresh|different)\s+([\w-]+\s+){0,3}"
    r"(layout|design|app|website|product|mock[- ]?up|prototype|floor ?plan)\b"
    r"|\b(from scratch|start over|redesign|redraw|lay ?out (a|an|my|the))\b"
    r"|^\s*(please\s+)?(design|draft|sketch|mock up)\b",
    re.I,
)
_ABOUT_APP = re.compile(
    r"\b(screens?|pages?|app|website|buttons?|tabs?|menu bar|navigation)\b", re.I
)


def edit_saved_design(plan: Plan, text: str, saved: dict[str, list[str]]) -> Plan:
    """Give the turn one editing tool instead of the tools that draw a new design, when the
    message changes a saved one: "add one more table" must not redraw the room. `saved` maps
    a studio (space, product, software) to the names of what is in its design."""
    if (
        "design" not in plan.capabilities
        or not saved
        or not _EDITS.search(text)
        or _WHOLE_DESIGN.search(text)
    ):
        return plan
    drawing = set(_PRODUCES["design"])
    lowered = text.lower()
    if _ABOUT_APP.search(text):
        # Even with no app saved: the tool then says so, and the room stays as it is.
        kind = "software"
    elif "product" in saved and (
        "space" not in saved
        or re.search(r"\bproduct\b", lowered)
        or any(name.lower() in lowered for name in saved["product"])
    ):
        kind = "product"
    else:
        kind = "space" if "space" in saved else "software"
    editor = "edit_design" if kind == "space" else f"edit_{kind}"
    return replace(plan, tools=[t for t in plan.tools if t not in drawing] + [editor])


def editor_of(plan: Plan) -> str | None:
    """The editing tool, when this turn changes a saved design."""
    drawing = [t for t in plan.tools if t in _PRODUCES["design"]]
    return drawing[0] if len(drawing) == 1 else None


_REFUSES = re.compile(
    r"\b(?:can(?:no|['\u2019])t|can not|cannot|unable|not able|(?:don['\u2019]t|do not) have)\b",
    re.I,
)


def outside_note(plan: Plan, reply: str) -> str | None:
    """Said when the reply does not admit that the request is beyond the assistant."""
    if not plan.outside or _REFUSES.search(reply):
        return None
    return (
        "I can't do that: I work only inside this app and on this venture. I can't contact "
        "anyone, pay, order or book, or see other people's ventures."
    )


def draft_note(records: list[dict], reply: str) -> str | None:
    """Said when a tool drafted something and the reply does not mention approval: the small
    model reports drafts as done."""
    drafted = {r["name"] for r in records if r["status"] == "ok"}
    if "approv" in reply.lower():
        return None
    for key, place in (
        ("execution", "launch plan"),
        ("strategy", "launch plan"),
        ("design", "design studio"),
    ):
        if drafted & set(_PRODUCES[key]):
            return f"This is a draft: nothing is saved until you approve it in the {place}."
    return None


def edit_reply(record: dict) -> str:
    """What was drafted, from the design code's own record: the small model has claimed
    changes it did not make."""
    if record["status"] != "ok":
        error = record.get("error") or ""
        reason = error.removeprefix("Nothing could be changed: ")
        if reason != error or error.startswith("There is no saved"):
            return f"I didn't change your design. {reason}"
        return (
            "I didn't change your design because I couldn't tell what to do. Try naming "
            "the item and the change, for example \u201cmake the counter 2.5 m wide\u201d."
        )
    data = record.get("data") or {}
    lines = ["I drafted this change to your saved design:", ""]
    lines += [f"- {a}" for a in data.get("applied") or []]
    lines += [f"- Not done: {r['reason']}" for r in data.get("refused") or []]
    lines += ["", "Nothing is saved until you approve it in the design studio."]
    if data.get("replaced"):
        lines.append(
            "It takes the place of the earlier suggestion you had not approved."
        )
    if count := data.get("problems"):
        lines.append(
            f"The layout has {count} problem{'s' if count > 1 else ''} to fix; the studio "
            "marks where."
        )
    return "\n".join(lines)


def _tools_for(capabilities: list[str]) -> list[str]:
    tools = list(CORE_TOOLS)
    for key in capabilities:
        tools.extend(CAPABILITIES[key].tools)
    return tools


# "Which side do I sign up first?" wants an answer; the drafting tools answered it with a
# whole strategy document.
_WHAT_WOULD = re.compile(
    r"\b(?:what|which|who|how)\b[^.?!]*\b(?:would|should|must|do|does|can)\b", re.I
)
_DRAFTS = ("draft_strategy", "edit_execution")
_ADVISE = (
    "The user asks for advice, not for a document. Begin with the answer itself. If they "
    "offer a choice, or ask which or who, choose one, say why for this venture, and what "
    "would change your mind. If they ask what is needed or what can wait, list specific "
    "items for this venture. If they suppose something ('if I had 50 lakh'), say what you "
    "would still test first, what it would let them bring forward, and what it would not "
    "change; do not answer that you cannot say. To find out whether people will pay, propose asking for money, "
    "a deposit or a signed order: whom, how many, and which result means yes and which "
    "means no; name no rupee amount the user or the records did not give. Views, enquiries, polls and praise do not show that anyone will pay. Say "
    "which parts are your guesses. Do not mention whether an analysis has been run."
)


def answer_only(plan: Plan, text: str) -> Plan:
    """A question about the plan is answered, not turned into a draft."""
    asks = bool(_WHAT_WOULD.search(text)) and not _MAKE.search(text)
    if (
        not (plan.wants_change is False or asks)
        or not {"strategy", "execution"} & set(plan.capabilities)
        or _PLAN_ORDER.match(text)
        or _orders_tasks(plan, text)
    ):
        return plan
    return replace(plan, tools=[t for t in plan.tools if t not in _DRAFTS])


def plan_note(plan: Plan) -> str:
    """Added to the model's instructions: the order of several steps, and anything not built."""
    steps = ""
    if len(plan.capabilities) > 1:
        titles = " -> ".join(CAPABILITIES[k].title for k in plan.capabilities)
        steps = (
            f"The user asked for several things. Do them in this order: {titles}. Call "
            "the tool for each before answering, use what an earlier step found in the "
            "later ones, then give one combined answer with a section per step."
        )
    actions = " ".join(
        CAPABILITIES[k].action
        for k in plan.capabilities
        if CAPABILITIES[k].action
        and not (k == "design" and editor_of(plan))
        and (k not in _PRODUCES or set(_PRODUCES[k]) & set(plan.tools))
    )
    steps = f"{steps} {actions}".strip()
    if "strategy" in plan.capabilities and "draft_strategy" not in plan.tools:
        steps = f"{steps} {_ADVISE}".strip()
    if plan.outside:
        steps = (
            "The user asks for something you cannot do. Say first that you cannot, then "
            f"offer to help another way, such as writing the text. {steps}"
        ).strip()
    if not plan.unavailable:
        return steps
    missing = "; ".join(
        f"{CAPABILITIES[k].title} ({CAPABILITIES[k].unavailable_reason})"
        for k in plan.unavailable
    )
    have = ", ".join(c.title for c in CAPABILITIES.values() if c.available)
    return (
        f"The user is asking for something that is not built yet: {missing}. Tell them "
        "plainly that it is not available yet. Do not pretend, and do not invent "
        f"results. Offer what you can do now: {have}, and remembering their answers. {steps}"
    ).strip()


def proposal_notes(proposals) -> list[tuple[str, str]]:
    """(note for the model, note for the user) for each change held for the person's decision."""
    out = []
    for p in proposals:
        user = (
            f"I kept {p.key} as '{p.current_value}'. Your message suggested "
            f"'{p.proposed_value}', but it was not marked as a correction. Apply it or keep "
            "the current value in the Memory panel."
        )
        model = (
            f"NOT SAVED: the user's message suggested {p.key} = '{p.proposed_value}', "
            f"but {p.key} is still '{p.current_value}'. Do not treat the new value as "
            "confirmed. Briefly ask whether they want to change it, and keep using the "
            "current value until they do."
        )
        out.append((model, user))
    return out


def scenario_note(keys: list[str]) -> str:
    """Numbers that appeared only in a question or a what-if are for that answer alone."""
    return (
        f"The user's message mentioned values for {', '.join(keys)} only inside a question "
        "or a what-if. They were NOT saved as facts about the venture. Use them for this "
        "answer, and do not call them the user's budget, price or plan."
    )


def adaptation(
    changed: list[VentureFact],
    before: dict[str, str],
    calculated: list[VentureFact],
) -> tuple[str, str]:
    """(note for the model, note for the user) when this message corrected earlier facts.

    Earlier calculated results may have used the old values, so they are called out as
    possibly outdated and the model is told to recompute with the tools."""
    corrections = [
        f"{f.key}: {before[f.key]} -> {f.value}"
        for f in changed
        if f.version > 1 and f.key in before and before[f.key] != f.value
    ]
    if not corrections:
        return "", ""
    text = "Corrected: " + "; ".join(corrections) + "."
    model = (
        text
        + " Earlier answers that relied on the old values are out of date. Say what "
        "changed and recompute with the tools where it matters."
    )
    if calculated:
        names = ", ".join(f.key for f in calculated)
        text += f" Earlier calculations ({names}) may be out of date."
    return model, text


# --- checking the reply -------------------------------------------------------------------

_MULTIPLIER = {
    "crore": 10_000_000,
    "crores": 10_000_000,
    "cr": 10_000_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "thousand": 1_000,
    "k": 1_000,
}
_FIGURE = re.compile(
    r"(?P<cur>₹|(?<![a-z])rs\.?|(?<![a-z])inr)?[ \t]*(?P<num>\d(?:[\d,]*\d)?(?:\.\d+)?)\s*"
    r"(?P<unit>crores?|cr|lakhs?|lacs?|thousand|k|rupees?)?\b",
    re.IGNORECASE,
)
# How far a figure may be from a supplied one and still count as the same number: rounding
# has to show ("about 1.9 lakh" for 187,000), or a rent of 24,000 would pass for 25,000.
_TOLERANCE = 0.05
_EXACT = 0.005
_ROUNDED = re.compile(
    r"\b(?:about|around|roughly|nearly|almost|approximately|approx\.?|over|under|just|"
    r"lagbhag|kareeb|sumaar)\s*$|[~≈]\s*$",
    re.I,
)


def read_figures(text: str) -> Iterator[tuple[re.Match, float, bool]]:
    """Each number in the text, its value (lakh and k written out), and whether it is marked
    as money or an amount."""
    for m in _FIGURE.finditer(text):
        unit = (m.group("unit") or "").lower()
        value = float(m.group("num").replace(",", "")) * _MULTIPLIER.get(unit, 1)
        yield m, value, bool(m.group("cur") or unit)


def _figures(text: str, *, money_only: bool) -> list[tuple[str, int]]:
    return [
        (m.group(0).strip(), int(round(value)))
        for m, value, money in read_figures(text)
        if value >= 1 and (money or not money_only)
    ]


def supplied_numbers(texts: list[str]) -> set[int]:
    """Every number in the given texts: what the user said, saved facts, tool results."""
    return {n for t in texts for _, n in _figures(t, money_only=False)}


def untraced_figures(reply: str, supplied: set[int], limit: int = 5) -> list[str]:
    """Money figures in `reply` that match nothing the user or a tool supplied.

    A sum the model did itself is reported too: with enough records on file almost any wrong
    figure is the sum or product of two of them."""
    out: list[str] = []
    for m, value, money in read_figures(reply):
        if value < 1 or not money:
            continue
        raw = m.group(0).strip()
        rounded = m.group("unit") or _ROUNDED.search(reply[: m.start()])
        near = _TOLERANCE if rounded else _EXACT
        if any(abs(value - s) <= near * max(value, s) for s in supplied):
            continue
        if raw not in out:
            out.append(raw)
        if len(out) == limit:
            break
    return out


def redact_figures(reply: str, figures: list[str]) -> str:
    """The reply with each untraced figure replaced, so no uncalculated money figure is shown
    as if it were a result. Used only after the model has been asked to rewrite without them."""
    for raw in figures:
        reply = reply.replace(raw, "[figure not calculated]")
    return reply


def text_tool_call(text: str, allowed) -> tuple[str, ToolCall] | None:
    """A tool call the model wrote as JSON in its reply instead of making it.

    Returns the reply without the JSON, and the call; only for tools this turn allows."""
    decoder = json.JSONDecoder()
    for start in (m.start() for m in re.finditer(r"\{", text)):
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            continue
        arguments = obj.get("arguments", {}) if isinstance(obj, dict) else None
        if isinstance(arguments, dict) and obj.get("name") in allowed:
            return (text[:start] + text[end:]).strip(), ToolCall(obj["name"], arguments)
    return None


# Tools whose result is only as good as the numbers put in. Their inputs must come from the
# user or the venture's saved facts, never from the model.
SHARES = {
    r"\b(?:doubl|twice|dugn)": 100,
    r"\btripl": 200,
    r"\b(?:hal(?:f|v)|aadh)": 50,
    r"\bthird": 33,
    r"\bquarter": 25,
}


def imagined_numbers(texts: list[str]) -> set[int]:
    """The numbers a what-if may use: the user's own, with "double" and "half" as percents."""
    return supplied_numbers(texts) | _shares(" ".join(texts))


def _shares(text: str) -> set[int]:
    return {n for words, n in SHARES.items() if re.search(words, text, re.I)}


CALCULATORS = ("monthly_revenue_scenario", "break_even", "plan_finances", "what_if")


def untraced_inputs(arguments, supplied: set[int], limit: int = 5) -> list[str]:
    """Numbers of 10 or more among a calculator's arguments that the user never supplied.

    Smaller ones (days a week, months of cover) are settings, not figures to trace. A total of
    two or three figures the user gave ("rent 15000 and a helper 9000" -> 24000) is theirs too."""
    figures = sorted(s for s in supplied if s >= 10)[:30]
    sums = {a + b for a, b in combinations(figures, 2)}
    sums |= {a + b + c for a, b, c in combinations(figures, 3)}
    return _untraced(arguments, supplied | sums, limit)


def _untraced(arguments, supplied: set[int], limit: int) -> list[str]:
    if isinstance(arguments, dict):
        arguments = list(arguments.values())
    if isinstance(arguments, list):
        found = [n for item in arguments for n in _untraced(item, supplied, limit)]
        return found[:limit]
    if isinstance(arguments, bool) or not isinstance(arguments, int | float):
        return []
    value = int(round(arguments))
    if value < 10 or any(
        abs(value - s) <= _TOLERANCE * max(value, s) for s in supplied
    ):
        return []
    return [f"{arguments:g}"]


_LINK = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.I)


def untraced_links(reply: str, sources: str, limit: int = 3) -> list[str]:
    """Web addresses in `reply` that neither the user nor a tool result contains.

    The model has no web access of its own, so an address it writes was made up or
    remembered, and is not evidence that the page exists."""
    known = sources.lower()
    out: list[str] = []
    for found in _LINK.findall(reply):
        link = found.rstrip(".,;:'\"")
        if link.lower() not in known and link not in out:
            out.append(link)
        if len(out) == limit:
            break
    return out


def figure_note(untraced: list[str], links: list[str] | None = None) -> str:
    notes = []
    if untraced:
        notes.append(
            "Not from your answers or a calculation: "
            + ", ".join(untraced)
            + ". These were taken out of the reply; ask for a calculation if you need one."
        )
    if links:
        notes.append(
            "Web addresses no tool returned and you did not give: "
            + ", ".join(links)
            + ". They may not exist; check before relying on them."
        )
    return " ".join(notes)


# --- the durable record -------------------------------------------------------------------


# The status of a run is its own vocabulary; messages keep their older one.
_RUN_STATUS = {
    "complete": "completed",
    "cancelled": "cancelled",
    "error": "failed",
    "awaiting_approval": "waiting_for_confirmation",
}
RESUMABLE = ("interrupted", "failed")


def call_key(name: str, arguments: dict) -> str:
    """The same tool with the same arguments, however the model ordered them."""
    canonical = json.dumps(arguments, sort_keys=True, default=str)
    return hashlib.sha256(f"{name}:{canonical}".encode()).hexdigest()[:24]


class RunRecorder:
    """Writes the turn's plan, steps and notes as they happen.

    A run is "pending" until it holds the inference slot, then "running". Every finished
    tool call is stored with a key, so a resumed run can reuse it instead of running it
    again."""

    def __init__(
        self,
        db: Session,
        conversation_id: uuid.UUID,
        user_message_id: uuid.UUID,
        resumed_from: uuid.UUID | None = None,
    ):
        self.db = db
        self.run = Run(
            conversation_id=conversation_id,
            user_message_id=user_message_id,
            status="pending",
            plan={},
            steps=[],
            notes=[],
            calls=[],
            resumed_from=resumed_from,
            started_at=utcnow(),
        )
        db.add(self.run)
        db.commit()

    def start(self) -> None:
        self.run.status = "running"
        self.db.commit()

    def checkpoint(self, key: str, record: dict) -> None:
        """Remember a finished tool call (in the same commit as its effects)."""
        self.run.calls = [*self.run.calls, {"key": key, "record": record}]
        self.db.commit()

    def step(self, name: str, status: str = "done", detail: str = "") -> dict:
        """Record one step and return the progress event to stream."""
        entry = {
            "name": name,
            "status": status,
            "detail": detail,
            "at": utcnow().isoformat(),
        }
        self.run.steps = [*self.run.steps, entry]
        self.db.commit()
        return {"type": "step", **entry}

    def set_plan(self, plan: Plan) -> None:
        self.run.plan = plan.to_dict()
        self.db.commit()

    def note(self, text: str) -> dict | None:
        if not text:
            return None
        self.run.notes = [*self.run.notes, text]
        self.db.commit()
        return {"type": "note", "text": text}

    def finish(self, status: str, assistant_message_id: uuid.UUID | None) -> None:
        self.run.status = _RUN_STATUS.get(status, status)
        self.run.assistant_message_id = assistant_message_id
        self.run.finished_at = utcnow()
        self.db.commit()
