"""Finance and procurement documents: one place that turns saved inputs into results, used by
the REST endpoints and by the assistant's tools so both give the same numbers."""

import copy
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis import checkup, financial_model, procurement
from app.analysis.execution import Execution
from app.analysis.financial_model import rupees_text
from app.models.evidence import VentureEvidence
from app.models.startup import Startup
from app.models.workspace import VentureDocument
from app.schemas.venture_plans import (
    FinanceDocument,
    PlanView,
    ProcurementDocument,
    VersionInfo,
)
from app.services import documents, guidance
from app.services.auth_service import audit


def load_procurement(db: Session, startup_id: uuid.UUID) -> ProcurementDocument | None:
    saved = documents.current(db, startup_id, "procurement")
    return ProcurementDocument.model_validate(saved.data) if saved else None


def procurement_result(document: ProcurementDocument) -> dict:
    return procurement.plan(document.items, document.horizon_months)


def finance_result(
    document: FinanceDocument, procured: ProcurementDocument | None
) -> dict:
    """The finance plan, with procurement costs added when the document asks for them."""
    inputs = document.inputs
    result_extra: dict = {}
    if document.include_procurement and procured and procured.items:
        plan = procurement_result(procured)
        inputs = procurement.merged_inputs(inputs, plan)
        result_extra = {
            "procurement_included": {
                **plan["totals"],
                "needs_a_quote": plan["needs_a_quote"],
                "for_one_unit": any(
                    procurement.for_one_unit(i.specification) for i in procured.items
                ),
                "counted_twice": procurement.counted_twice(
                    document.inputs, procured.items
                ),
            }
        }
    return {**financial_model.plan(inputs), **result_extra}


def _versions(rows: list[VentureDocument]) -> list[VersionInfo]:
    return [
        VersionInfo(version=r.version, created_at=r.created_at, summary=r.summary)
        for r in rows
    ]


# How such a venture usually earns, until the founder picks something else in Finance.
_USUALLY_EARNS = {"digital_product": "subscription", "service": "service"}


def _first_finance(db: Session, startup_id: uuid.UUID) -> FinanceDocument:
    document = FinanceDocument()
    evidence = db.get(Startup, startup_id).market_evidence or {}
    kind = (evidence.get("discovery") or {}).get("venture_type")
    document.inputs.revenue_model = _USUALLY_EARNS.get(kind, "sale")
    return document


def finance_view(db: Session, startup_id: uuid.UUID) -> PlanView:
    saved = documents.current(db, startup_id, "finance")
    document = (
        FinanceDocument.model_validate(saved.data)
        if saved
        else _first_finance(db, startup_id)
    )
    result = finance_result(document, load_procurement(db, startup_id))
    versions = documents.history(db, startup_id, "finance")
    return PlanView(
        saved=_versions([saved])[0] if saved else None,
        document=document.model_dump(mode="json"),
        result=result,
        summary=financial_model.summarize(result),
        versions=_versions(versions),
    )


def save_finance(
    db: Session,
    startup_id: uuid.UUID,
    document: FinanceDocument,
    user_id: uuid.UUID,
    base: int | None = None,
) -> PlanView:
    result = finance_result(document, load_procurement(db, startup_id))
    documents.save(
        db,
        startup_id,
        "finance",
        document.model_dump(mode="json"),
        financial_model.summarize(result),
        user_id,
        base=base,
    )
    audit(db, "finance.saved", user_id, "startup", startup_id)
    return finance_view(db, startup_id)


def procurement_view(db: Session, startup_id: uuid.UUID) -> PlanView:
    saved = documents.current(db, startup_id, "procurement")
    document = (
        ProcurementDocument.model_validate(saved.data)
        if saved
        else ProcurementDocument()
    )
    result = procurement_result(document)
    return PlanView(
        saved=_versions([saved])[0] if saved else None,
        document=document.model_dump(mode="json"),
        result=result,
        summary=procurement.summarize(result),
        versions=_versions(documents.history(db, startup_id, "procurement")),
    )


_SOURCE_WORDS = {
    "user_entered": "your figure",
    "estimate": "your estimate",
    "quote": "a supplier quote",
}


def _lines_note(lines: list) -> str:
    counts = {}
    for line in lines:
        counts[line.source] = counts.get(line.source, 0) + 1
    return ", ".join(f"{n} {_SOURCE_WORDS[k]}" for k, n in sorted(counts.items()))


def _allocation(inputs, capital: dict, currency: str, based_on: dict) -> dict:
    """The budget as the person's own figures: one-time costs by line, plus the working
    capital and reserve their settings imply. No category split comes from outside."""
    total = capital["total"]
    parts = [
        (
            "Setup (one-time)",
            capital["one_time_costs"],
            f"Your one-time costs ({_lines_note(inputs.one_time_costs)}).",
            [
                {
                    "item": f"{line.name} ({rupees_text(round(line.amount))})",
                    "why": f"From {_SOURCE_WORDS[line.source]}.",
                    "priority": "Essential" if line.essential else "Useful later",
                }
                for line in inputs.one_time_costs
            ],
        ),
        (
            "Working capital",
            capital["working_capital"],
            f"{inputs.working_capital_months:g} months of running costs, from your settings.",
            [],
        ),
        (
            "Emergency reserve",
            capital["emergency_reserve"],
            f"{inputs.emergency_reserve_months:g} months of fixed costs kept aside, from your settings.",
            [],
        ),
    ]
    categories = [
        {
            "name": name,
            "pct": round(amount / total * 100) if total else 0,
            "amount": amount,
            "why": why,
            "buy_items": items,
        }
        for name, amount, why, items in parts
        if amount
    ]
    return {
        "available": bool(categories),
        "currency": currency,
        "total": total,
        "categories": categories,
        "note": (
            "Built from your Finance and Procurement documents, not from typical proportions. "
            "None of these figures is a verified market price."
        ),
        "based_on": based_on,
    }


def _feasibility(capital: dict) -> tuple[str, str]:
    have, need = capital["available"], capital["total"]
    if have is None:
        return (
            "needs_more_cost_info",
            f"Your own figures say you need about {rupees_text(need)}. Enter the money you "
            "have in the Finance workspace to compare.",
        )
    gap = capital["surplus_or_shortfall"]
    if gap >= 0:
        return (
            "enough_info",
            f"By your own figures you need {rupees_text(need)} and have {rupees_text(have)}: "
            f"{rupees_text(gap)} to spare. This holds only if your cost figures do.",
        )
    return (
        "lean_pilot_recommended",
        f"By your own figures you need {rupees_text(need)} and have {rupees_text(have)}: "
        f"{rupees_text(-gap)} short. The Finance workspace lists ways to close the gap.",
    )


def apply_documents(
    db: Session, startup_id: uuid.UUID, plan: dict | None
) -> dict | None:
    """Fill a v2 business plan's money sections from the venture's saved finance and
    procurement documents. Older plans are returned as stored. Nothing is saved."""
    if not plan or plan.get("business_plan_version") != "v2":
        return plan
    finance_row = documents.current(db, startup_id, "finance")
    procurement_row = documents.current(db, startup_id, "procurement")
    if not finance_row and not procurement_row:
        return plan
    document = (
        FinanceDocument.model_validate(finance_row.data)
        if finance_row
        else FinanceDocument()
    )
    procured = load_procurement(db, startup_id)
    result = finance_result(document, procured)
    inputs = document.inputs
    if document.include_procurement and procured and procured.items:
        inputs = procurement.merged_inputs(inputs, procurement_result(procured))
    plan = copy.deepcopy(plan)
    money = plan["money_plan"]
    currency = (money.get("available_capital") or {}).get("currency") or "INR"
    based_on = {
        "finance_version": finance_row.version if finance_row else None,
        "procurement_version": procurement_row.version if procurement_row else None,
    }
    money["budget_allocation"] = _allocation(
        inputs, result["capital"], currency, based_on
    )
    money["launch_feasibility"], money["launch_feasibility_text"] = _feasibility(
        result["capital"]
    )
    be = result.get("break_even")
    if be and be["available"]:
        money["break_even"] = {
            "available": True,
            "text": f"Break-even: {be['units_per_month']:,} {result['words']['volume']} (about "
            f"{rupees_text(be['revenue_per_month'])} revenue), from your price and costs.",
        }
    else:
        needed = result["missing_inputs"] or [be["reason"] if be else "a price"]
        money["break_even"] = {
            "available": False,
            "text": "Break-even is not calculated yet: " + "; ".join(needed) + ".",
        }
    steps = []
    if result["missing_inputs"]:
        steps.append(
            {
                "action": "Fill in the missing figures in the Finance workspace: "
                + ", ".join(result["missing_inputs"])
                + ".",
                "why": "Break-even and cash flow cannot be calculated without them.",
                "done": "The Finance workspace shows a break-even and a cash-flow table.",
            }
        )
    if procured:
        for name in procurement_result(procured)["needs_a_quote"]:
            steps.append(
                {
                    "action": f"Get a price for {name} and enter it in Procurement.",
                    "why": "It is not in your budget until it has a price.",
                    "done": f"{name} has a price marked as your estimate or a supplier quote.",
                }
            )
    plan["do_this_first"] = [*plan.get("do_this_first", []), *steps][:5]
    if procured and procured.items:
        plan["what_you_need"]["to_buy"] = [
            f"{item.name} x{item.quantity:g}"
            + (" (optional)" if not item.essential else "")
            for item in procured.items
        ][:12]
    return plan


def venture_checkup(
    db: Session, startup_id: uuid.UUID, demand: dict | None = None
) -> list[dict]:
    """Rule-based findings over this venture's saved records; never a score or a prediction."""
    view = finance_view(db, startup_id)
    saved_execution = documents.current(db, startup_id, "execution")
    plan = (
        Execution.model_validate(saved_execution.data)
        if saved_execution
        else Execution()
    )
    files = db.scalar(
        select(func.count())
        .select_from(VentureEvidence)
        .where(VentureEvidence.startup_id == startup_id)
    )
    saved = {
        kind
        for kind in ("procurement", "design_scene", "design_product", "design_software")
        if documents.current(db, startup_id, kind)
    }
    startup = db.get(Startup, startup_id)
    answers = guidance.answers_of(startup)
    return checkup.run(
        view.document["inputs"],
        view.result,
        plan,
        files or 0,
        saved,
        needs=guidance.described(db, startup).get("needs"),
        budget=answers.budget if answers else None,
        demand=demand,
    )
