"""The tools the assistant may call.

Each tool has a typed input, a validated output, a read-only or state-changing flag and an
optional approval requirement. The model chooses a tool by name; everything else (argument
validation, permission, approval, time limit) is enforced here, not by the model. There is no
shell, SQL or file access.
"""

import asyncio
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import (
    design_layouts,
    design_product,
    design_scene,
    design_software,
    execution,
    finance,
    financial_model,
    ledger,
)
from app.analysis.location_evidence import Signals
from app.assistant import intent, memory, money, policy
from app.geo import categories
from app.geo.categories import CategoryId
from app.geo.client import GeoError, PlaceQuery
from app.models.analysis import Analysis
from app.models.startup import Startup
from app.models.user import User
from app.research import openalex
from app.schemas.venture_plans import AreaSpec, FinanceDocument, LocationSearch
from app.services import (
    blueprint,
    design,
    design_modes,
    documents,
    guidance,
    location,
    network,
    planning,
)
from app.services.auth_service import audit
from app.services.source_cache import SourceError

TOOL_TIMEOUT_SECONDS = 15.0

Track = Literal["physical_local", "ecommerce", "service", "digital", "general"]


@dataclass
class ToolContext:
    db: Session
    startup_id: uuid.UUID
    user: User
    # False for viewers; state-changing tools refuse to run.
    can_write: bool
    source: str = ""
    # What the user wrote this turn: an "assumption" may not repeat their own numbers.
    user_text: str = ""
    # The user's messages in this conversation, this one included.
    conversation_text: str = ""
    # The model read part of the message as imagined or not to be kept.
    imagined: bool = False


class ToolOutput(BaseModel):
    # What the model is told. Numbers come only from deterministic code.
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)
    # Where the result came from, shown to the user next to it.
    evidence: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    inputs: type[BaseModel]
    handler: Callable[[ToolContext, Any], ToolOutput]
    read_only: bool
    requires_approval: bool = False
    # Seconds the handler may run; map lookups need longer than the default.
    timeout: float = TOOL_TIMEOUT_SECONDS
    # Added to an invalid-input error so the model corrects the call instead of giving up.
    retry_hint: str = ""


@dataclass
class ToolResult:
    name: str
    arguments: dict
    # "ok", "error" or "needs_approval"
    status: str
    output: ToolOutput | None = None
    error: str | None = None
    call_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def for_model(self) -> str:
        if self.status == "ok" and self.output:
            return self.output.summary
        if self.status == "needs_approval":
            return (
                "This action needs the user's approval and has not run. "
                "Tell the user you have asked for approval."
            )
        return f"The tool failed: {self.error}"

    @classmethod
    def from_record(cls, record: dict) -> "ToolResult":
        """A finished call rebuilt from what was stored when it ran."""
        output = None
        if record.get("status") == "ok":
            output = ToolOutput(
                summary=record.get("summary") or "",
                data=record.get("data") or {},
                evidence=record.get("evidence") or [],
            )
        return cls(
            record["name"],
            record.get("arguments") or {},
            record["status"],
            output=output,
            error=record.get("error"),
            call_id=record["call_id"],
        )

    def to_record(self) -> dict:
        return {
            "call_id": self.call_id,
            "name": self.name,
            "arguments": self.arguments,
            "status": self.status,
            "summary": self.output.summary if self.output else None,
            "data": self.output.data if self.output else None,
            "evidence": self.output.evidence if self.output else [],
            "error": self.error,
        }


# --- inputs -------------------------------------------------------------------------------


class RevenueInput(BaseModel):
    track: Track = Field(
        description="physical_local (shop, cafe), ecommerce, service, digital or general"
    )
    price_per_unit: float = Field(
        gt=0, description="Average price of one sale, in rupees"
    )
    unit_count: float = Field(
        gt=0,
        description="How many sales in one sales_period",
    )
    sales_period: Literal["day", "month"] | None = Field(
        default=None,
        description="Whether unit_count is sales in a day or in a month, as the user said it",
    )
    operating_days_per_week: int | None = Field(default=None, ge=1, le=7)


class BreakEvenInput(BaseModel):
    fixed_monthly_costs: float = Field(
        ge=0, description="Rent, salaries, subscriptions"
    )
    price_per_unit: float = Field(gt=0)
    variable_cost_per_unit: float = Field(ge=0, description="Cost of making one sale")


class WhatIfInput(BaseModel):
    """Only what the user imagined changing; everything else stays as in the saved plan."""

    price_per_unit: float | None = Field(default=None, gt=0, description="New price")
    price_change_percent: float | None = Field(default=None, gt=-100, le=1000)
    units_per_month: float | None = Field(
        default=None, ge=0, description="New number of sales a month"
    )
    units_change_percent: float | None = Field(default=None, ge=-100, le=1000)
    variable_cost_per_unit: float | None = Field(
        default=None, ge=0, description="New cost of making one sale"
    )
    opening_cash: float | None = Field(
        default=None, ge=0, description="New amount of money available to start"
    )
    monthly_cost_name: str | None = Field(
        default=None, description="The saved monthly cost that changes, such as Rent"
    )
    monthly_cost_amount: float | None = Field(
        default=None, ge=0, description="What that cost becomes a month"
    )
    monthly_cost_change_percent: float | None = Field(default=None, ge=-100, le=1000)
    extra_monthly_cost: float | None = Field(
        default=None,
        gt=0,
        description="A new cost added every month, such as a salary; not a changed one",
    )
    extra_one_time_cost: float | None = Field(
        default=None, gt=0, description="A single cost added before opening"
    )

    @model_validator(mode="after")
    def _changes_something(self) -> "WhatIfInput":
        if not self.model_dump(exclude_none=True):
            raise ValueError("give the one figure the user imagined changing")
        new = (self.monthly_cost_amount, self.monthly_cost_change_percent)
        if bool(self.monthly_cost_name) != any(n is not None for n in new):
            raise ValueError("a changed monthly cost needs its name and its new amount")
        return self


class AreaEvidenceInput(BaseModel):
    areas: list[str] = Field(
        min_length=1,
        max_length=2,
        description="Places to look at, for example 'Adyar, Chennai'",
    )
    radius_m: int = Field(default=1500, ge=100, le=5000)
    competitors: list[CategoryId] = Field(
        default_factory=list,
        description="Kinds of place that compete with this venture",
    )
    substitutes: list[CategoryId] = Field(
        default_factory=list,
        description="Places that do not sell the same but can take the same spend",
    )
    demand: list[CategoryId] = Field(
        default_factory=list, description="Places that bring this venture its customers"
    )
    complements: list[CategoryId] = Field(default_factory=list)
    access: list[CategoryId] = Field(
        default_factory=list, description="Transport and access points"
    )
    suppliers: list[CategoryId] = Field(default_factory=list)


class PublicationSearchInput(BaseModel):
    query: str = Field(
        min_length=3,
        max_length=200,
        description="Topic words to search research publications for",
    )
    from_year: int | None = Field(default=None, ge=1900, le=2100)
    limit: int = Field(default=5, ge=1, le=8)


class RecallInput(BaseModel):
    query: str = Field(min_length=2, max_length=200)


class AssumptionInput(BaseModel):
    key: str = Field(min_length=2, max_length=60)
    value: str = Field(min_length=1, max_length=500)
    reason: str = Field(default="", max_length=300)


class ForgetInput(BaseModel):
    key: str = Field(min_length=2, max_length=60)


class NoInput(BaseModel):
    """For tools that take no arguments."""


# --- handlers -----------------------------------------------------------------------------


def _remember(
    ctx: ToolContext,
    key: str,
    summary: str,
    tool: str,
    provenance: str = "calculated",
) -> None:
    if ctx.imagined or intent.is_scenario(ctx.user_text):
        return  # a what-if result must not replace what is known about the real venture
    memory.write_fact(
        ctx.db,
        ctx.startup_id,
        key,
        summary,
        provenance=provenance,
        kind="evidence",
        user_id=ctx.user.id,
        source=f"tool:{tool}",
    )


_DAILY = re.compile(r"\b(?:a|per|each|every) day\b|\bdaily\b", re.I)


def _revenue(ctx: ToolContext, args: RevenueInput) -> ToolOutput:
    track = args.track
    days = args.operating_days_per_week
    units, period = args.unit_count, args.sales_period
    daily = _DAILY.search(ctx.user_text) is not None
    if period == "month" and daily:
        raise ValueError(
            "the user gave sales per day: set sales_period to day and "
            "operating_days_per_week to the days they said"
        )
    if period == "day" or daily:
        track = "physical_local"
    elif period == "month" and track == "physical_local":
        track = (
            "ecommerce"  # price x sales a month: opening days are already in the count
        )
    if track == "physical_local" and days is None:
        raise ValueError(
            "daily sales need operating_days_per_week; ask the user, or set sales_period "
            "to month if the number they gave is for a month"
        )
    result = finance.build_revenue_formula(track, args.price_per_unit, units, days)
    if not result["available"]:
        return ToolOutput(summary=result["message"], data=result)
    s = result["monthly_scenarios"]
    if period == "month":
        s["expected"] = round(args.price_per_unit * units)  # exact: both were given
    summary = (
        f"These figures give {financial_model.rupees_text(s['expected'])} a month; say this "
        f"figure first. A cautious month would be {financial_model.rupees_text(s['conservative'])} and a "
        f"strong one {financial_model.rupees_text(s['strong'])}. "
        f"({result['formula_description']}; a planning range from the numbers given, "
        "not a forecast.)"
    )
    _remember(ctx, "revenue_scenario", summary, "monthly_revenue_scenario")
    return ToolOutput(
        summary=summary, data=result, evidence=["calculated from the user's inputs"]
    )


def _break_even(ctx: ToolContext, args: BreakEvenInput) -> ToolOutput:
    result = financial_model.break_even(
        args.fixed_monthly_costs, args.price_per_unit, args.variable_cost_per_unit
    )
    if not result["available"]:
        return ToolOutput(summary=result["reason"], data=result)
    summary = (
        f"Break-even is about {result['units_per_month']:,} sales a month "
        f"(roughly {financial_model.rupees_text(result['revenue_per_month'])} revenue), "
        f"because each sale contributes {financial_model.rupees_text(result['contribution_per_unit'])}."
    )
    _remember(ctx, "break_even", summary, "break_even")
    return ToolOutput(
        summary=summary, data=result, evidence=["calculated from the user's inputs"]
    )


def _plan_finances(ctx: ToolContext, args: financial_model.FinanceInputs) -> ToolOutput:
    result = financial_model.plan(args)
    summary = financial_model.summarize(result)
    if result["missing_inputs"]:
        summary += " Still missing: " + ", ".join(result["missing_inputs"]) + "."
    _remember(ctx, "finance_plan", summary, "plan_finances")
    return ToolOutput(
        summary=summary,
        data=result,
        evidence=[
            "calculated from the figures the user gave; none is a verified market price"
        ],
    )


def _money_statement(ctx: ToolContext, args: ledger.Ledger) -> ToolOutput:
    said = ctx.conversation_text.split("\n") if ctx.conversation_text else []
    result = money.check(
        args, money.sources(ctx.db, ctx.startup_id, ctx.user_text, said)
    )
    text, result["headline"] = ledger.render(result)
    if ctx.can_write and result["left_a_month"] is not None:
        _remember(ctx, "monthly_statement", text.split("\n")[0], money.TOOL)
    return ToolOutput(
        summary=text,
        data=result,
        evidence=[
            "added up by code from the figures you gave; every one is accounted for"
        ],
    )


def _imagined(
    inputs: financial_model.FinanceInputs,
    change: WhatIfInput,
    new_cost: str = "what-if cost",
) -> financial_model.FinanceInputs:
    data = inputs.model_dump()
    for name in (
        "price_per_unit",
        "units_per_month",
        "variable_cost_per_unit",
        "opening_cash",
    ):
        if (value := getattr(change, name)) is not None:
            data[name] = value
            if name == "opening_cash":
                data["opening_cash_confirmed"] = True
    for name, percent in (
        ("price_per_unit", change.price_change_percent),
        ("units_per_month", change.units_change_percent),
    ):
        if percent is not None and data[name] is not None:
            data[name] *= 1 + percent / 100
    if change.monthly_cost_name:
        wanted = change.monthly_cost_name.casefold()
        costs = data["monthly_fixed_costs"]
        same = [c for c in costs if c["name"].casefold() in wanted
                or wanted in c["name"].casefold()]  # fmt: skip
        if len(same) != 1:
            raise ValueError(
                f"no single saved monthly cost is called {change.monthly_cost_name}; saved: "
                f"{', '.join(c['name'] for c in costs) or 'none'}. For a new cost use "
                "extra_monthly_cost"
            )
        if change.monthly_cost_amount is not None:
            same[0]["amount"] = change.monthly_cost_amount
        else:
            same[0]["amount"] *= 1 + change.monthly_cost_change_percent / 100
    for name, amount in (
        ("monthly_fixed_costs", change.extra_monthly_cost),
        ("one_time_costs", change.extra_one_time_cost),
    ):
        if amount is not None:
            data[name].append({"name": new_cost, "amount": amount})
    return financial_model.FinanceInputs.model_validate(data)


_ADVICE = re.compile(
    r"\b(?:should|worth|wise|good idea|recommend\w*|advi[sc]e)\b", re.I
)


def _changes(args: WhatIfInput) -> str:
    return ", ".join(
        f"{k.replace('_', ' ')} "
        + (
            v
            if isinstance(v, str)
            else f"{v:,.10g}"
            if "percent" in k or "units" in k
            else financial_model.rupees_text(v)
        )
        for k, v in args.model_dump(exclude_none=True).items()
    ).replace("opening cash", "money available")


def _changed_plan(ctx: ToolContext, args: WhatIfInput) -> tuple[FinanceDocument, dict]:
    """The saved finance plan with the change made, and the result before it."""
    view = planning.finance_view(ctx.db, ctx.startup_id)
    if view.saved is None:
        raise ValueError("no finance plan is saved yet, so there is nothing to change")
    document = FinanceDocument.model_validate(view.document)
    inputs = _imagined(document.inputs, args, "Added cost")
    return document.model_copy(update={"inputs": inputs}), view.result


def _finance_change(ctx: ToolContext, args: WhatIfInput) -> ToolOutput:
    """What an update would do, shown while it waits for approval."""
    document, before = _changed_plan(ctx, args)
    after = planning.finance_result(
        document, planning.load_procurement(ctx.db, ctx.startup_id)
    )
    return ToolOutput(
        summary=_before_and_after(
            before,
            after,
            f"Approve this to save it in your finance plan: {_changes(args)}. Nothing "
            "has changed yet.",
        )
    )


def _update_finance(ctx: ToolContext, args: WhatIfInput) -> ToolOutput:
    saved = documents.current(ctx.db, ctx.startup_id, "finance")
    document, _ = _changed_plan(ctx, args)
    try:
        view = planning.save_finance(
            ctx.db, ctx.startup_id, document, ctx.user.id, saved.version
        )
    except documents.NewerVersion as exc:
        raise ValueError("the finance plan was just changed; ask again") from exc
    return ToolOutput(
        summary=f"Your finance plan is updated (version {view.saved.version}): "
        f"{_changes(args)}. {view.summary}",
        evidence=["your figures, saved after you approved the change"],
    )


def _what_if(ctx: ToolContext, args: WhatIfInput) -> ToolOutput:
    changed = _changes(args)
    view = planning.finance_view(ctx.db, ctx.startup_id)
    document = FinanceDocument.model_validate(view.document)
    imagined = document.model_copy(update={"inputs": _imagined(document.inputs, args)})
    after = planning.finance_result(
        imagined, planning.load_procurement(ctx.db, ctx.startup_id)
    )
    said = ctx.conversation_text or ctx.user_text
    if view.saved is None and len(re.findall(r"\d[\d,.]*", said)) > 2:
        raise ValueError(
            "no finance plan is saved, but the user gave figures in this conversation: call "
            "break_even with their price, unit cost and monthly costs, using the changed figure"
        )
    if view.saved is None:
        return ToolOutput(
            summary=(
                f"What-if noted for this answer only: {changed}. Its effect cannot be "
                "calculated yet, because no finance plan is saved. Needed: "
                + "; ".join(after["missing_inputs"])
                + ". Say which are needed, give no other figures and assume none."
            ),
            data={"changed": changed, "missing_inputs": after["missing_inputs"]},
        )
    return ToolOutput(
        summary=_before_and_after(
            view.result,
            after,
            f"This is only a what-if ({changed}); your saved plan is unchanged.",
        ),
        data={
            "changed": changed,
            "before": view.result,
            "after": after,
            "headline": abs(after["steady_month"]["left"])
            if after.get("steady_month")
            else None,
            # Advice needs the model's words around the figures.
            "asked": "advice" if _ADVICE.search(ctx.user_text or "") else "what_if",
        },
        evidence=["this venture's saved finance plan, recalculated with the change"],
    )


def _before_and_after(before: dict, after: dict, closing: str) -> str:
    rupees = financial_model.rupees_text
    lines = []
    if (now := before.get("steady_month")) and (then := after.get("steady_month")):
        lines.append(
            f"You would be left with {rupees(then['left'])} in an ordinary month before tax"
            + (
                f", instead of {rupees(now['left'])}."
                if then["left"] != now["left"]
                else ", as now."
            )
        )
    even = [(r.get("break_even") or {}).get("units_per_month") for r in (before, after)]
    if even[1]:
        lines.append(
            f"Break-even: {even[1]:,} "
            + (after.get("words") or {}).get("volume", "sales a month")
            + (f", instead of {even[0]:,}." if even[0] != even[1] else ", as now.")
        )
    elif even[0]:
        lines.append("Each sale would no longer cover its own cost.")

    def money_gap(result: dict) -> str:
        gap = result["capital"]["surplus_or_shortfall"]
        if gap is None:
            return "funding not yet confirmed"
        return f"{rupees(abs(gap))} {'short' if gap < 0 else 'to spare'}"

    have = after["capital"]["available"]
    lines.append(
        f"To open, you would need {rupees(after['capital']['total'])}"
        + ("" if have is None else f" and have {rupees(have)}")
        + f": {money_gap(after)} (now {money_gap(before)})."
    )
    lines.append(closing)
    return "\n".join(lines)


def _saved_plans(ctx: ToolContext, args: NoInput) -> ToolOutput:
    finance = planning.finance_view(ctx.db, ctx.startup_id)
    procurement = planning.procurement_view(ctx.db, ctx.startup_id)
    parts = []
    if finance.saved:
        parts.append(
            f"Saved finance plan (version {finance.saved.version}): "
            f"{records_line(ctx.db, ctx.startup_id)} {finance.summary}"
        )
        if finance.result["missing_inputs"]:
            parts.append(
                "Finance still missing: "
                + ", ".join(finance.result["missing_inputs"])
                + "."
            )
    else:
        parts.append("No finance plan has been saved for this venture yet.")
    if procurement.saved:
        parts.append(
            f"Saved procurement plan (version {procurement.saved.version}): {procurement.summary}"
        )
    else:
        parts.append("No procurement plan has been saved yet.")
    capital = (finance.result or {}).get("capital") or {}
    if (finance.saved or procurement.saved) and capital.get("total"):
        unpriced = procurement.result.get("needs_a_quote") or []
        priced = [i["name"] for i in procurement.result["items"] if i["chosen"]]
        parts.insert(
            0,
            f"Money needed so far: {financial_model.rupees_text(capital['total'])}; funds entered: "
            + (
                "not yet confirmed, so no shortfall can be stated."
                if capital["available"] is None
                else f"{financial_model.rupees_text(capital['available'])}; shortfall: "
                f"{financial_model.rupees_text(max(0, -capital['surplus_or_shortfall']))}."
            )
            + (
                f" Only {', '.join(priced) or 'other costs'} are priced; "
                f"{len(unpriced)} items have no price yet and are not in that total, so "
                "the real total is higher."
                if unpriced
                else ""
            ),
        )
    findings = [
        f"{c['area']}: {c['found']}"
        for c in planning.venture_checkup(ctx.db, ctx.startup_id)
        if c["status"] in ("gap", "watch")
    ]
    if findings:
        parts.append("Checkup findings from these records: " + " ".join(findings))
    return ToolOutput(
        summary=" ".join(parts),
        data={"finance": finance.result, "procurement": procurement.result},
        evidence=[
            "this venture's saved finance and procurement plans (figures entered by the user)"
        ],
    )


def _area_evidence(ctx: ToolContext, args: AreaEvidenceInput) -> ToolOutput:
    chosen = {r: getattr(args, r) for r in categories.ROLES}
    # "Bakeries near X" asks for bakeries: kinds the user named are not widened to similar ones.
    chosen["competitors"] = (
        categories.suggest_roles(ctx.user_text)["competitors"] or chosen["competitors"]
    )
    chosen["substitutes"] = chosen["substitutes"] or [
        c
        for c in categories.suggest_roles(ctx.user_text).get("substitutes", [])
        if not any(c in ids for ids in chosen.values())
    ]
    if not any(chosen.values()):
        startup = ctx.db.get(Startup, ctx.startup_id)
        chosen = guidance.place_kinds(ctx.db, startup)["signals"]
    if not any(chosen.values()):
        raise ValueError(
            "Ask the user what kinds of places matter for this venture (for example "
            "competitors, or where its customers are) before searching the map."
        )
    search = LocationSearch(
        areas=[
            AreaSpec(label=a.strip()[:120], query=PlaceQuery(text=a.strip()))
            for a in args.areas
            if a.strip()
        ],
        radius_m=args.radius_m,
        signals=Signals(**chosen),
    )
    try:
        result = location.run_search(ctx.db, search)
    except GeoError as exc:
        return ToolOutput(
            summary=(
                f"The map lookup did not work ({exc.kind.replace('_', ' ')}): "
                f"{exc.message} No map evidence was gathered; do not guess it."
            ),
            data={"error": exc.kind},
        )
    summary = location.describe(result)
    _remember(ctx, "location_evidence", summary, "area_evidence", "retrieved")
    trimmed = {
        **result,
        "areas": [
            {**a, "places": [], "competitors": a["competitors"][:10]}
            for a in result["areas"]
        ],
    }
    return ToolOutput(
        summary=summary,
        data=trimmed,
        evidence=[f"{result['attribution']}; listed places only, not demand"],
    )


def _search_publications(ctx: ToolContext, args: PublicationSearchInput) -> ToolOutput:
    try:
        startup = ctx.db.get(Startup, ctx.startup_id)
        about = guidance.venture_text(ctx.db, startup) if startup else ""
        found = openalex.search(ctx.db, args.query, args.from_year, args.limit, about)
    except SourceError as exc:
        return ToolOutput(
            summary=(
                f"Publication search did not work ({exc.kind.replace('_', ' ')}): "
                f"{exc.message} No publications were found; do not invent any."
            ),
            data={"error": exc.kind},
        )
    summary = openalex.describe(found)
    _remember(ctx, "publication_evidence", summary, "search_publications", "retrieved")
    return ToolOutput(
        summary=summary,
        data=found.model_dump(mode="json"),
        evidence=[f"{found.source} records; a text search, not a systematic review"],
    )


def _recall(ctx: ToolContext, args: RecallInput) -> ToolOutput:
    facts = memory.current_facts(ctx.db, ctx.startup_id)
    text, omitted = memory.render_for_prompt(facts, args.query, 800)
    summary = text or "Nothing is remembered about this yet."
    if omitted:
        summary += f"\n({omitted} more items not shown.)"
    return ToolOutput(summary=summary, evidence=["this venture's saved memory"])


def _suggest_assumption(ctx: ToolContext, args: AssumptionInput) -> ToolOutput:
    refusal = policy.assumption_refusal(ctx.user_text, args.value)
    if refusal:
        return ToolOutput(
            summary=f"That was not recorded: {refusal}. Ask the user to confirm it if it is a real fact."
        )
    result = memory.write_fact(
        ctx.db,
        ctx.startup_id,
        args.key,
        args.value,
        provenance="assumption",
        user_id=ctx.user.id,
        source=ctx.source or "assistant",
        from_model=True,
    )
    if result.blocked:
        return ToolOutput(
            summary=(
                f"'{result.fact.key}' already has a value from the user "
                f"({result.fact.value}); it was not changed."
            )
        )
    return ToolOutput(
        summary=(
            f"Recorded an unverified assumption: {result.fact.key} = {result.fact.value}."
        ),
        data={"key": result.fact.key},
    )


def _forget(ctx: ToolContext, args: ForgetInput) -> ToolOutput:
    key = memory.normalize_key(args.key)
    removed = memory.delete_key(ctx.db, ctx.startup_id, key)
    audit(ctx.db, "memory.deleted", ctx.user.id, "startup", ctx.startup_id)
    return ToolOutput(
        summary=f"Removed '{key}' and its history ({removed} versions)."
        if removed
        else f"Nothing was stored under '{key}'.",
    )


def _analysis_summary(ctx: ToolContext, args: NoInput) -> ToolOutput:
    analysis = ctx.db.scalars(
        select(Analysis)
        .where(Analysis.startup_id == ctx.startup_id, Analysis.status == "COMPLETED")
        .order_by(Analysis.created_at.desc())
        .limit(1)
    ).first()
    if analysis is None:
        return ToolOutput(
            summary=(
                "No idea analysis has been run for this venture yet. Answer anyway "
                "from the founder's own description, with concrete guesses to test."
            ),
        )
    parts = [
        "What the saved records show now, which matters more than the first analysis:\n"
        f"{blueprint.standing(ctx.db, ctx.startup_id)}\n"
        f"First idea analysis, from {analysis.created_at:%d %b %Y}, written before those "
        "records.",
    ]
    industry = analysis.industry_prediction or {}
    if industry.get("predicted_industry"):
        if industry.get("is_uncertain"):
            # A label the classifier itself was unsure of is not stated as the industry.
            parts.append("The industry classifier was unsure which industry this is.")
        else:
            parts.append(
                f"A statistical classifier guessed the industry: "
                f"{industry['predicted_industry']} (a model claim, not verified)."
            )
    funding = analysis.funding_assessment or {}
    if "overall_score" in funding:
        parts.append(
            f"Funding readiness: {funding.get('level', 'unknown')}, "
            f"{funding['overall_score']:.0f} out of 100 on a scoring rubric (not a "
            "chance of success)."
        )
    plan = analysis.student3_outputs or {}
    actions = [a["title"] for a in (plan.get("ranked_actions") or [])[:3]]
    if actions:
        parts.append("Highest-priority next actions: " + "; ".join(actions) + ".")
    risks = [f"{r['title']} ({r['severity']})" for r in (plan.get("risks") or [])[:3]]
    if risks:
        parts.append("Main risks: " + "; ".join(risks) + ".")
    return ToolOutput(
        summary=" ".join(parts),
        data={"analysis_id": str(analysis.id)},
        evidence=[
            "the saved idea analysis for this venture (rules, a statistical model "
            "and the answers given then)"
        ],
    )


class DesignLayoutInput(BaseModel):
    brief: design.Brief
    request: str = Field(default="", max_length=300)


class DesignEditInput(BaseModel):
    # The same typed operations the studio accepts, so the model is told their shape.
    operations: list[design_scene.Operation] = Field(max_length=20)
    request: str = Field(default="", max_length=300)


def _proposal_output(
    proposal: dict,
    what: str,
    basis: str,
    place: str = "Design Studio",
    replaced: bool = False,
) -> ToolOutput:
    refused = proposal.get("refused") or []
    issues = proposal.get("issues") or []
    errors = [i for i in issues if i.get("severity") == "error"]
    summary = (
        f"{what} It is a proposal only: nothing was saved. Preview and approve it "
        f"in the {place}. Applied: {'; '.join(proposal.get('applied') or ['nothing'])}."
    )
    if refused:
        summary += f" Refused {len(refused)} change(s) that would break the layout."
    if errors:
        summary += f" {len(errors)} layout problem(s) remain."
    return ToolOutput(
        summary=summary,
        data={
            "applied": proposal.get("applied"),
            "refused": refused,
            "problems": len(errors),
            "replaced": replaced,
        },
        evidence=[basis],
    )


def _stated_sides(text: str, brief: design.Brief) -> design.Brief:
    """A room size the user wrote ("20 by 15 foot") wins over what the model put in the
    brief, which can leave it out or pass feet as metres. A seat count only fills a gap."""
    update = design.stated_size(text)
    if not brief.seats and (seats := design.stated_seats(text, brief.venue)):
        update["seats"] = seats
    return brief.model_copy(update=update) if update else brief


def _known_unit(known: str, brief: design.Brief) -> design.Brief:
    """The venture's own "500 square foot", when the model carried over the number and
    changed the unit."""
    size = design.stated_size(known)
    if size.get("area_value") and size["area_value"] == brief.area_value:
        return brief.model_copy(update=size)
    return brief


def _design_layout(ctx: ToolContext, args: DesignLayoutInput) -> ToolOutput:
    startup = ctx.db.get(Startup, ctx.startup_id)
    facts = memory.current_facts(ctx.db, ctx.startup_id)
    known = " ".join([startup.description or "", *(f.value for f in facts)])
    proposal = design.propose_layout(
        ctx.db,
        ctx.startup_id,
        ctx.user,
        _stated_sides(ctx.user_text, _known_unit(known, args.brief)),
        args.request or "layout",
    )
    return _proposal_output(
        proposal, "A layout was drafted.", "placed and checked by layout code"
    )


def _studio_start(
    ctx: ToolContext, mode: design_modes.Mode, brief: BaseModel, what: str
) -> ToolOutput:
    """A first product or software design from a brief the model filled in. The studio's own
    code builds the parts or screens and refuses a brief it cannot represent."""
    if brief.name in TOOLS:
        # The small model sometimes gives the tool's own name as the name of the design.
        startup = ctx.db.get(Startup, ctx.startup_id)
        brief = brief.model_copy(update={"name": startup.name[:80]})
    proposal = design_modes.propose_start(
        mode, ctx.db, ctx.startup_id, ctx.user, brief, ctx.user_text[:100]
    )
    return _proposal_output(proposal, what, "built and checked by design code")


def _design_product(ctx: ToolContext, args: design_product.Brief) -> ToolOutput:
    return _studio_start(
        ctx, design_modes.PRODUCT, args, "A product concept was drafted."
    )


def _design_software(ctx: ToolContext, args: design_software.Brief) -> ToolOutput:
    return _studio_start(
        ctx, design_modes.SOFTWARE, args, "A software design was drafted."
    )


async def read_design_change(
    model, tool: str, db: Session, startup_id: uuid.UUID, text: str
) -> dict:
    """The arguments of an editing tool, read from the message by the studio's own prompt,
    which shows the model only the saved design and the operations it may use."""
    if tool == "edit_design":
        saved, read = design.current_scene(db, startup_id), design.operations_from_text
        operations = await read(model, saved[0], text)
    else:
        mode = design_modes.PRODUCT if tool == "edit_product" else design_modes.SOFTWARE
        saved = design_modes.current(mode, db, startup_id)
        operations = saved and await design_modes.operations_from_text(
            mode, model, saved[0], text
        )
    return {"operations": operations or []}


def _design_edit(ctx: ToolContext, args: DesignEditInput) -> ToolOutput:
    replaced = design.pending_proposal(ctx.db, ctx.startup_id) is not None
    proposal = design.propose_operations(
        ctx.db,
        ctx.startup_id,
        ctx.user,
        design.placed_by_code(
            [op.model_dump(exclude_none=True) for op in args.operations]
        ),
        args.request or "edit",
    )
    return _proposal_output(
        proposal,
        "A change to the saved design was drafted.",
        "the request was read by the local model; positions checked by layout code",
        replaced=replaced,
    )


def _edit_studio(
    mode: design_modes.Mode, ctx: ToolContext, args: BaseModel
) -> ToolOutput:
    replaced = design_modes.pending(mode, ctx.db, ctx.startup_id) is not None
    proposal = design_modes.propose_operations(
        mode,
        ctx.db,
        ctx.startup_id,
        ctx.user,
        [op.model_dump(exclude_none=True) for op in args.operations],
        ctx.user_text[:100],
    )
    return _proposal_output(
        proposal,
        "A change to the saved design was drafted.",
        "the request was read by the local model and checked by design code",
        replaced=replaced,
    )


def _edit_product(ctx: ToolContext, args: design_product.OperationList) -> ToolOutput:
    return _edit_studio(design_modes.PRODUCT, ctx, args)


def _edit_software(ctx: ToolContext, args: design_software.OperationList) -> ToolOutput:
    return _edit_studio(design_modes.SOFTWARE, ctx, args)


def saved_design_names(db: Session, startup_id: uuid.UUID) -> dict[str, list[str]]:
    """Which studios hold a saved design, and the names of what is in each."""
    names = {}
    if scene := design.current_scene(db, startup_id):
        names["space"] = [o.label or o.asset for o in scene[0].objects]
    if product := design_modes.current(design_modes.PRODUCT, db, startup_id):
        names["product"] = [p.name for p in product[0].parts]
    if software := design_modes.current(design_modes.SOFTWARE, db, startup_id):
        names["software"] = [s.name for s in software[0].screens]
    return names


def records_line(db: Session, startup_id: uuid.UUID) -> str:
    """The saved figures and design contents in brief, so that no answer has to guess them."""
    parts = []
    finance = planning.finance_view(db, startup_id)
    if finance.saved:
        inputs = finance.document["inputs"]
        rupees = financial_model.rupees_text
        parts += [
            f"{label} {rupees(inputs[key])}"
            for key, label in (
                ("price_per_unit", "price of one sale"),
                ("variable_cost_per_unit", "cost of making one sale"),
                ("opening_cash", "money available"),
            )
            if inputs.get(key)
        ]
        if inputs.get("units_per_month"):
            parts.append(f"planned sales a month {inputs['units_per_month']:.10g}")
        for key, label in (
            ("monthly_fixed_costs", "a month"),
            ("one_time_costs", "once"),
        ):
            parts += [f"{c['name']} {rupees(c['amount'])} {label}" for c in inputs[key]]
    if current := design.current_scene(db, startup_id):
        parts.append(
            f"saved layout holds {_contents(design.bill(db, startup_id, current[0]))}"
        )
    return "; ".join(parts) + "." if parts else ""


def _contents(bill: dict) -> str:
    """Each kind of object with its count and price: counted by code, not by the model."""
    rupees = financial_model.rupees_text
    lines = [
        f"{g['quantity']} x {g['label']} "
        + (
            "(no price yet)"
            if g["unit_cost"] is None
            else f"({rupees(g['unit_cost'])} each, {rupees(g['total'])} in all)"
        )
        for g in bill["lines"]
    ]
    # "The tables" may be several kinds of table.
    kinds: dict[str, list[dict]] = {}
    for g in bill["lines"]:
        if asset := design_layouts.CATALOGUE.get(g["asset"]):
            kinds.setdefault(asset.kind, []).append(g)
    for kind, group in kinds.items():
        priced = [g["total"] for g in group if g["total"] is not None]
        if len(group) > 1 and priced:
            rest = "" if len(priced) == len(group) else " for those with a price"
            lines.append(
                f"every {kind} together: {sum(g['quantity'] for g in group)}, "
                f"{rupees(sum(priced))}{rest}"
            )
    return ", ".join(lines)


def _saved_design(ctx: ToolContext, args: NoInput) -> ToolOutput:
    parts, data = [], {}
    if current := design.current_scene(ctx.db, ctx.startup_id):
        scene, version = current
        bill = design.bill(ctx.db, ctx.startup_id, scene)
        parts.append(
            f"Saved design version {version} holds {_contents(bill)}. "
            f"Positions: {design.describe_scene(scene)}"
        )
        data = {"version": version, "bill": bill}
    for mode in (design_modes.PRODUCT, design_modes.SOFTWARE):
        if saved := design_modes.current(mode, ctx.db, ctx.startup_id):
            parts.append(
                f"Saved {mode.name} design version {saved[1]}:\n{mode.describe(saved[0])}"
            )
    if not parts:
        return ToolOutput(summary="No design has been saved for this venture yet.")
    return ToolOutput(
        summary="\n\n".join(parts),
        data=data,
        evidence=["this venture's saved design; costs are only those the user entered"],
    )


class ExecutionEditInput(BaseModel):
    operations: list[execution.Operation] = Field(min_length=1, max_length=20)
    request: str = Field(default="", max_length=300)


def _execution_overview(ctx: ToolContext, args: NoInput) -> ToolOutput:
    mode = design_modes.EXECUTION
    saved = design_modes.current(mode, ctx.db, ctx.startup_id)
    if saved is None:
        return ToolOutput(
            summary="No execution record has been saved for this venture yet."
        )
    doc, version = saved
    shown = mode.extra(doc, ctx.db, ctx.startup_id)["summary"]
    issues = [i.model_dump() for i in execution.check(doc)]
    return ToolOutput(
        summary=(
            f"Execution record version {version}.\n{execution.describe(doc)}\n"
            f"This week: {shown['this_week']}\nBlocked: {shown['blocked']}\nWaiting for earlier tasks: {shown['waiting']}\n"
            f"Variance: {shown['variance']}\nChecks: {issues or 'none'}"
        ),
        data={"version": version, **shown},
        evidence=[
            "this venture's saved execution record; risk order is likelihood times "
            "impact as rated by the user, actuals are entered by the user"
        ],
    )


_STATUS_WORDS = {
    "todo": ("not started", "pending", "to do", "planned", "open", "new"),
    "doing": ("in progress", "started", "ongoing", "active"),
    "done": ("complete", "completed", "finished"),
}


def _clean_item(item: dict, user_text: str) -> dict:
    """The small model fills a task with plausible but unasked-for details: a made-up due
    date, a person's name, a milestone by name (it must be an id), a status of its own
    wording. Words are mapped to the allowed values; anything the user did not say or the
    schema cannot hold is left out, so a draft is not refused for its decoration."""
    item = dict(item)
    status = str(item.get("status", "")).strip().lower()
    if status in {"todo", "doing", "blocked", "done"}:
        pass
    elif mapped := next((k for k, v in _STATUS_WORDS.items() if status in v), None):
        item["status"] = mapped
    else:
        item.pop("status", None)
    if str(item.get("priority", "")).lower() not in {"low", "medium", "high"}:
        item.pop("priority", None)
    for key in ("due", "assignee"):
        if str(item.get(key, "")) not in user_text:
            item.pop(key, None)
    item.pop("milestone", None)
    return item


def _execution_edit(ctx: ToolContext, args: ExecutionEditInput) -> ToolOutput:
    operations = [op.model_dump(exclude_none=True) for op in args.operations]
    for op in operations:
        if isinstance(op.get("item"), dict) and op.get("collection") in (
            "tasks",
            "milestones",
        ):
            op["item"] = _clean_item(op["item"], ctx.user_text)
    proposal = design_modes.propose_operations(
        design_modes.EXECUTION,
        ctx.db,
        ctx.startup_id,
        ctx.user,
        operations,
        args.request or "edit",
    )
    return _proposal_output(
        proposal,
        "A change to the execution record was drafted.",
        "the request was read by the local model; the record was checked by code",
        "Execution page",
    )


class Claim(BaseModel):
    text: str = Field(min_length=3, max_length=300)
    basis: Literal["user_said", "researched", "assumption"] = Field(
        description="Where it comes from. Use assumption for anything the user did not say"
    )

    @model_validator(mode="before")
    @classmethod
    def _tolerate_loose_claims(cls, data):
        """The local model often sends a bare string or its own field names. Only the exact
        words user_said and researched keep their meaning; anything else is an assumption."""
        if isinstance(data, str):
            return {"text": data, "basis": "assumption"}
        if isinstance(data, dict):
            text = data.get("text") or data.get("value") or data.get("claim")
            if text is not None and not isinstance(text, str):
                text = str(text)
            basis = data.get("basis")
            return {
                "text": text,
                "basis": basis
                if basis in ("user_said", "researched")
                else "assumption",
            }
        return data


class StrategyInput(BaseModel):
    target_customer: str = Field(min_length=3, max_length=400, description="Who buys")
    problem: str = Field(
        min_length=3, max_length=500, description="What they struggle with"
    )
    offer: str = Field(
        min_length=3, max_length=500, description="What the venture sells"
    )
    differentiation: str = Field(
        min_length=3, max_length=500, description="Why choose it"
    )
    business_model: str = Field(
        min_length=3, max_length=500, description="How it earns"
    )
    channels: list[str] = Field(default_factory=list, max_length=5)
    assumptions: list[Claim] = Field(default_factory=list, max_length=12)
    experiments: list[str] = Field(
        default_factory=list,
        max_length=4,
        description="Cheap tests of the riskiest assumptions, one sentence each",
    )
    request: str = Field(default="", max_length=300)


def _draft_strategy(ctx: ToolContext, args: StrategyInput) -> ToolOutput:
    """Turns a drafted strategy into pitch text and experiments the user can approve.

    Pitch sections the user already wrote are kept, never overwritten."""
    saved = design_modes.current(design_modes.EXECUTION, ctx.db, ctx.startup_id)
    if saved is None:
        return ToolOutput(
            summary=(
                "There is no execution record to hold the strategy yet. Offer to draft "
                "a first task plan, then draft the strategy."
            )
        )
    written = saved[0].pitch
    unverified = [c.text for c in args.assumptions if c.basis == "assumption"]
    sections = {
        "target_market": args.target_customer,
        "problem": args.problem,
        "solution": args.offer,
        "differentiation": args.differentiation,
        "business_model": " ".join(
            [args.business_model]
            + ([f"Channels: {', '.join(args.channels)}."] if args.channels else [])
            + (
                [f"Assumes (unverified): {'; '.join(unverified)}."]
                if unverified
                else []
            )
        ),
    }
    operations = [
        {"op": "set_pitch", "section": name, "text": text}
        for name, text in sections.items()
        if not written.get(name)
    ]
    operations += [
        {"op": "add_item", "collection": "experiments", "item": {"hypothesis": text}}
        for text in args.experiments
    ]
    kept = [name for name in sections if written.get(name)]
    if not operations:
        return ToolOutput(summary="Every pitch section is already written; no change.")
    proposal = design_modes.propose_operations(
        design_modes.EXECUTION,
        ctx.db,
        ctx.startup_id,
        ctx.user,
        operations,
        args.request or ctx.user_text[:100] or "strategy",
    )
    output = _proposal_output(
        proposal,
        "A strategy was drafted into the pitch sections and planned experiments.",
        "drafted by the local model from the venture's memory; claims marked "
        "assumption are unverified",
        "Execution page",
    )
    if kept:
        output.summary += f" Kept the user's own text for: {', '.join(kept)}."
    output.summary += (
        " This is a proposal: call every section proposed, never confirmed. Only what the "
        "user said is confirmed."
    )
    if unverified:
        output.summary += (
            " Tell the user these are assumptions, not facts, and what would check "
            f"them: {'; '.join(unverified)}."
        )
    return output


def _network_overview(ctx: ToolContext, args: NoInput) -> ToolOutput:
    requests = network.list_requests(ctx.db, ctx.user)
    waiting = [
        r for r in requests if r["direction"] == "received" and r["status"] == "pending"
    ]
    quotes = [
        {
            "request": r["id"],
            "item": r["payload"].get("item"),
            "status": r["status"],
            "supplier": r["other"]["name"],
            "quote": r["payload"].get("quote"),
            "in_procurement": bool(r["payload"].get("applied_version")),
        }
        for r in requests
        if r["kind"] == "quotation" and r["direction"] == "sent"
    ]
    profile = network.get_profile(ctx.db, ctx.user)
    return ToolOutput(
        summary=(
            f"Profile listed: {profile['listed']}. Requests: {len(requests)} "
            f"({len(waiting)} waiting for the user's answer, "
            f"{sum(r['unread'] for r in requests)} unread messages). "
            f"Quotations asked for: {quotes or 'none'}. Quotes are entered by suppliers and "
            "not verified; adding one to procurement needs the user's approval on the "
            "Network page."
        ),
        data={"waiting": waiting, "quotations": quotes},
        evidence=["the user's own Network requests and profile"],
    )


def _network_matches(ctx: ToolContext, args: NoInput) -> ToolOutput:
    found = network.matches(ctx.db, ctx.user)[:8]
    lines = [
        f"{p['name']} ({', '.join(p['roles'])}): {' '.join(p['reasons'])}"
        for p in found
    ]
    return ToolOutput(
        summary=(
            "People who share something with the user's profile: "
            + ("; ".join(lines) or "none, or the profile has little filled in")
            + ". These are overlaps in what both typed in, not predictions or verification."
        ),
        data={
            "matches": [
                {"user_id": p["user_id"], "reasons": p["reasons"]} for p in found
            ]
        },
        evidence=["listed Network profiles; nothing verified"],
    )


NUMBERS_HINT = (
    "Give each amount as a plain number (25000, not an object). Use only numbers the user "
    "gave or saved facts hold; leave out anything else."
)

TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool(
            "monthly_revenue_scenario",
            "Compute a conservative/expected/strong monthly revenue range from a price and "
            "volume the user gave. Never invent the numbers.",
            RevenueInput,
            _revenue,
            read_only=False,
            retry_hint=NUMBERS_HINT,
        ),
        Tool(
            money.TOOL,
            "Add up income, costs, savings and sales the user gave: what is left, "
            "break-even, how long money lasts.",
            ledger.Ledger,
            _money_statement,
            # Its result is also remembered, but only for people who may change the venture.
            read_only=True,
        ),
        Tool(
            "break_even",
            "Compute monthly break-even sales from fixed costs, price and variable cost "
            "the user gave.",
            BreakEvenInput,
            _break_even,
            read_only=False,
            retry_hint=NUMBERS_HINT,
        ),
        Tool(
            "plan_finances",
            "Work out capital needed, margins, break-even, a 12-month cash flow in three "
            "scenarios and ways to fit a budget, from costs and prices the user gave. "
            "Leave out anything the user has not said; it is reported as missing, never "
            "estimated.",
            financial_model.FinanceInputs,
            _plan_finances,
            read_only=False,
            retry_hint=NUMBERS_HINT,
        ),
        Tool(
            "what_if",
            "Recalculate this venture's saved finance plan with one or two figures changed "
            "(price, sales, unit cost, money available, an added cost) and compare it with "
            "the plan as it is. For any 'what if', 'suppose' or 'could we' about money. "
            "Saves nothing.",
            WhatIfInput,
            _what_if,
            read_only=True,
            retry_hint=NUMBERS_HINT,
        ),
        Tool(
            "update_finance",
            "Change figures in this venture's saved finance plan when the user says a "
            "figure is now different and asks to update the plan. Shows the effect and "
            "waits for approval.",
            WhatIfInput,
            _update_finance,
            read_only=False,
            requires_approval=True,
            retry_hint=NUMBERS_HINT,
        ),
        Tool(
            "area_evidence",
            "Look up real mapped places around one or two areas (competitors, customer "
            "sources such as colleges or offices, transport) from OpenStreetMap. Choose "
            "the place kinds that matter for this venture. Counts are what is mapped, "
            "not demand.",
            AreaEvidenceInput,
            _area_evidence,
            read_only=False,
            timeout=120.0,
        ),
        Tool(
            "search_publications",
            "Search research publications (OpenAlex, or Crossref if it is down) on a topic. "
            "Returns real records "
            "with DOI, year, venue and whether each is a journal paper or a preprint. "
            "Never describe a paper that was not returned.",
            PublicationSearchInput,
            _search_publications,
            read_only=False,
            timeout=60.0,
        ),
        Tool(
            "saved_plans",
            "Read this venture's saved finance and procurement plans: capital needed, "
            "break-even, costs, what still needs a price and the checkup findings "
            "(for example a funding gap) that follow from them. Use it to explain "
            "what changed after a design or procurement update.",
            NoInput,
            _saved_plans,
            read_only=True,
        ),
        Tool(
            "saved_design",
            "Read the saved designs: the room, its objects and bill of materials, the product and the app.",
            NoInput,
            _saved_design,
            read_only=True,
        ),
        Tool(
            "design_layout",
            "Draft an initial layout for a physical space from its size, venue type and "
            "seating. Only a proposal: the user approves it in the Design Studio.",
            DesignLayoutInput,
            _design_layout,
            read_only=False,
        ),
        Tool(
            "design_product",
            "Draft a concept assembly of simple shapes for a physical product (a lamp, "
            "chair, bottle, enclosure). Not manufacturing CAD. If the request cannot be "
            "built from shapes, set names_a_physical_object false and put the question to "
            "ask in question. Only a proposal: the user approves it in the Design Studio.",
            design_product.Brief,
            _design_product,
            read_only=False,
            retry_hint=(
                "Every part except the first needs attached_to naming an earlier part and "
                "a side of it. Use at most 8 parts and keep names short."
            ),
        ),
        Tool(
            "design_software",
            "Draft screens and navigation for an app or website: its name, kind, "
            "platform, the things people do in it (features), a one-sentence summary and "
            "up to three example list rows. Only a proposal: the user approves it in the "
            "Design Studio.",
            design_software.Brief,
            _design_software,
            read_only=False,
            retry_hint=(
                "Keep the summary under 200 characters, each feature and example row "
                "under 60, and give at most 6 features and 3 example rows."
            ),
        ),
        Tool(
            "edit_design",
            "Draft changes to the saved design (move, add, resize, remove objects, add "
            "seating). Use object ids from the saved design. add_object takes an asset "
            f"from: {', '.join(design_layouts.CATALOGUE)}; give no position for new "
            "objects. Only a proposal: the user approves it in the Design Studio.",
            DesignEditInput,
            _design_edit,
            read_only=False,
        ),
        Tool(
            "edit_product",
            "Draft changes to the saved product design (add, resize, move or remove "
            "parts, change a material). Use part ids from the saved design; sizes are "
            "millimetres. Only a proposal: the user approves it in the Design Studio.",
            design_product.OperationList,
            _edit_product,
            read_only=False,
        ),
        Tool(
            "edit_software",
            "Draft changes to the saved app design (add or rename screens, add, change or "
            "link components). Use screen and component ids from the saved design. Only a "
            "proposal: the user approves it in the Design Studio.",
            design_software.OperationList,
            _edit_software,
            read_only=False,
        ),
        Tool(
            "execution_overview",
            "Read the saved execution record: tasks, milestones, blockers, this week's "
            "work, risks, and actual results compared with the saved finance plan.",
            NoInput,
            _execution_overview,
            read_only=True,
        ),
        Tool(
            "edit_execution",
            "Draft changes to the execution record (add, update or remove tasks, "
            "milestones, risks, actuals, experiments, decisions, reviews, legal pointers "
            "or pitch text). Use ids from the saved record. Never invent dates, amounts "
            "or completion evidence. Only a proposal: the user approves it. "
            "A task item has only these fields: title, detail, status (todo, doing, "
            "blocked or done), priority (low, medium or high), due (YYYY-MM-DD), "
            "assignee and milestone (a milestone id). A milestone item has title, detail "
            "and due. Use the field name title, never task or name.",
            ExecutionEditInput,
            _execution_edit,
            read_only=False,
            retry_hint=(
                "Call edit_execution again. Every item needs a title; a task may also have "
                "detail, status, priority, due as YYYY-MM-DD, assignee and milestone. Leave "
                "a field out rather than inventing it."
            ),
        ),
        Tool(
            "draft_strategy",
            "Draft the venture's strategy. Always give every field, never empty "
            "arguments: where the user has not said, propose something fitting and list "
            "it under assumptions. Fields: target customer, problem, offer, "
            "differentiation, business model, channels and cheap experiments. Base it on "
            "what the venture memory and saved analysis say, and mark every guess as an "
            "assumption, including customer groups and prices the user did not state. "
            "Existing pitch text is kept. Only a proposal: the user approves "
            "it on the Execution page.",
            StrategyInput,
            _draft_strategy,
            read_only=False,
            retry_hint=(
                "Call draft_strategy again now with every field written out. Do not ask "
                "the user first: propose a sensible draft from what you know and list "
                "each guess under assumptions."
            ),
        ),
        Tool(
            "network_overview",
            "Read the user's Network requests, messages waiting, and supplier quotations "
            "they asked for with their status.",
            NoInput,
            _network_overview,
            read_only=True,
        ),
        Tool(
            "network_matches",
            "List listed people who share skills, industries or location with the user, "
            "with the reasons. Overlap only; nothing is verified.",
            NoInput,
            _network_matches,
            read_only=True,
        ),
        Tool(
            "venture_analysis_summary",
            "Summarize this venture's saved idea analysis: industry, funding "
            "readiness, top next actions and main risks.",
            NoInput,
            _analysis_summary,
            read_only=True,
        ),
        Tool(
            "recall_memory",
            "Look up what is remembered about this venture on a topic.",
            RecallInput,
            _recall,
            read_only=True,
        ),
        Tool(
            "suggest_assumption",
            "Record a planning assumption you are making. It is stored as unverified and "
            "never replaces something the user said.",
            AssumptionInput,
            _suggest_assumption,
            read_only=False,
        ),
        Tool(
            "forget_fact",
            "Permanently delete one remembered item and its history. Only when the user "
            "asks you to forget something.",
            ForgetInput,
            _forget,
            read_only=False,
            requires_approval=True,
        ),
    )
}


def ollama_specs(names: list[str] | None = None) -> list[dict]:
    """The tool list in the format Ollama expects; `names` limits it to the planned tools."""
    specs = []
    for tool in TOOLS.values():
        if names is not None and tool.name not in names:
            continue
        schema = tool.inputs.model_json_schema()
        schema.pop("title", None)
        specs.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": schema,
                },
            }
        )
    return specs


def _nothing_to_forget(ctx: ToolContext, name: str, parsed: BaseModel) -> bool:
    """Forgetting asks approval because it deletes; with nothing stored there is nothing to delete."""
    return (
        name == "forget_fact"
        and memory.current_fact(
            ctx.db, ctx.startup_id, memory.normalize_key(parsed.key)
        )
        is None
    )


async def execute(
    ctx: ToolContext,
    name: str,
    raw_arguments: Any,
    *,
    approved: bool = False,
    allowed: list[str] | None = None,
) -> ToolResult:
    """Validate and run one tool call. Never raises; failures come back as a result.

    `allowed` is the plan's tool list: a tool outside it is refused even if the model
    asks for it."""
    arguments = raw_arguments if isinstance(raw_arguments, dict) else {}
    tool = TOOLS.get(name)
    if tool is None:
        return ToolResult(name, arguments, "error", error=f"Unknown tool '{name}'.")
    if allowed is not None and name not in allowed:
        return ToolResult(
            name,
            arguments,
            "error",
            error=f"'{name}' is not part of this turn's plan.",
        )
    try:
        parsed = tool.inputs.model_validate(arguments)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
        )
        return ToolResult(
            name,
            arguments,
            "error",
            error=f"Invalid input: {problems}. {tool.retry_hint}".strip(),
        )
    if not tool.read_only and not ctx.can_write:
        return ToolResult(
            name,
            arguments,
            "error",
            error="You do not have permission to change this venture.",
        )
    if name == "forget_fact" and not approved:
        refusal = policy.forget_refusal(ctx.user_text)
        if refusal:
            return ToolResult(name, arguments, "error", error=f"Not done: {refusal}.")
    if (
        tool.requires_approval
        and not approved
        and not _nothing_to_forget(ctx, name, parsed)
    ):
        try:
            shown = _finance_change(ctx, parsed) if name == "update_finance" else None
        except ValueError as exc:
            return ToolResult(name, arguments, "error", error=str(exc))
        return ToolResult(name, arguments, "needs_approval", output=shown)
    try:
        output = await asyncio.wait_for(
            asyncio.to_thread(tool.handler, ctx, parsed), tool.timeout
        )
        ctx.db.commit()
    except TimeoutError:
        ctx.db.rollback()
        return ToolResult(name, arguments, "error", error="The tool timed out.")
    except (ValueError, memory.InvalidMemory) as exc:
        ctx.db.rollback()
        return ToolResult(name, arguments, "error", error=str(exc))
    return ToolResult(name, parsed.model_dump(), "ok", output=output)
