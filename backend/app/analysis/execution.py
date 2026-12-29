"""A venture's execution record: tasks, milestones, risks, actual results, customer feedback,
growth experiments, decisions, reviews, legal pointers and the pitch.

Everything here is what people entered. The summaries below are deterministic arithmetic over
those records: progress is done tasks over all tasks, risk order is likelihood times impact as the
person rated them (an ordering aid, not a probability), and variance sets entered actuals against
the finance plan's expected case. Nothing predicts success.
"""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.analysis import duties
from app.analysis.design_scene import Issue

Status = Literal["todo", "doing", "blocked", "done"]
Priority = Literal["low", "medium", "high"]
Short = Annotated[str, Field(max_length=80)]
Long = Annotated[str, Field(max_length=1000)]
Day = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class Task(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=120)
    detail: Long = ""
    status: Status = "todo"
    priority: Priority = "medium"
    due: Day | None = None
    assignee: Short = ""
    milestone: str | None = Field(default=None, max_length=40)
    depends_on: list[str] = Field(default_factory=list, max_length=20)
    evidence: Long = ""
    done_on: Day | None = None


class Milestone(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=120)
    detail: Long = ""
    due: Day | None = None


class Risk(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=1, max_length=300)
    category: Literal[
        "market", "financial", "operational", "legal", "people", "technical", "other"
    ] = "other"
    likelihood: int = Field(default=3, ge=1, le=5)  # as rated by the person
    impact: int = Field(default=3, ge=1, le=5)
    mitigation: Long = ""
    owner: Short = ""
    review_on: Day | None = None
    status: Literal["open", "mitigating", "accepted", "closed"] = "open"
    evidence: Long = ""


class Actual(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    month: int = Field(ge=1, le=120)  # operating month, 1 = the first month trading
    revenue: float = Field(default=0, ge=0, le=1e10)
    expenses: float = Field(default=0, ge=0, le=1e10)
    customers: int | None = Field(default=None, ge=0, le=10_000_000)
    note: Long = ""


class Feedback(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    on: Day
    source: Short = ""
    text: str = Field(min_length=1, max_length=1000)
    sentiment: Literal["positive", "neutral", "negative"] = "neutral"


class Experiment(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    hypothesis: str = Field(min_length=1, max_length=300)
    metric: Short = ""
    started_on: Day | None = None
    ended_on: Day | None = None
    status: Literal["planned", "running", "finished", "abandoned"] = "planned"
    result: Long = ""
    decision: Literal["", "adopt", "change", "drop"] = ""
    # What question it answers and which way the result points, as the person judged it.
    tests: Literal["", "problem", "interest", "payment", "use", "delivery"] = ""
    learned: Literal["", "supports", "mixed", "against"] = ""
    from_task: str | None = Field(default=None, max_length=40)


class Decision(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    on: Day
    decision: str = Field(min_length=1, max_length=300)
    reason: Long = ""


class Review(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    on: Day
    kind: Literal["weekly", "milestone", "business"] = "weekly"
    notes: Long = ""


class LegalPointer(BaseModel):
    """A place to check a requirement, never a statement of what the requirement is."""

    id: str = Field(min_length=1, max_length=40)
    topic: str = Field(min_length=1, max_length=120)
    jurisdiction: Short = "India"
    source_name: Short = ""
    source_url: str = Field(default="", max_length=300, pattern=r"^(https://[^\s]+)?$")
    checked_on: Day | None = None  # the date the person read the source
    note: Long = ""


PITCH_SECTIONS = (
    "problem",
    "solution",
    "target_market",
    "business_model",
    "financial_assumptions",
    "differentiation",
    "progress",
    "team",
    "funding_ask",
    "evidence",
)


class Execution(BaseModel):
    tasks: list[Task] = Field(default_factory=list, max_length=300)
    milestones: list[Milestone] = Field(default_factory=list, max_length=50)
    risks: list[Risk] = Field(default_factory=list, max_length=100)
    actuals: list[Actual] = Field(default_factory=list, max_length=120)
    feedback: list[Feedback] = Field(default_factory=list, max_length=300)
    experiments: list[Experiment] = Field(default_factory=list, max_length=100)
    decisions: list[Decision] = Field(default_factory=list, max_length=200)
    reviews: list[Review] = Field(default_factory=list, max_length=200)
    legal: list[LegalPointer] = Field(default_factory=list, max_length=50)
    pitch: dict[str, Long] = Field(default_factory=dict)


COLLECTIONS: dict[str, type[BaseModel]] = {
    "tasks": Task, "milestones": Milestone, "risks": Risk, "actuals": Actual, "feedback": Feedback,
    "experiments": Experiment, "decisions": Decision, "reviews": Review, "legal": LegalPointer,
}  # fmt: skip
STEMS = {"tasks": "task", "milestones": "milestone", "risks": "risk", "actuals": "actual", "feedback": "feedback", "experiments": "experiment", "decisions": "decision", "reviews": "review", "legal": "legal"}  # fmt: skip


# ---- checks -------------------------------------------------------------------------------


def _day(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def check(doc: Execution, today: date | None = None) -> list[Issue]:
    today = today or date.today()
    issues: list[Issue] = []

    def add(severity, code, message, ids=()):
        issues.append(
            Issue(severity=severity, code=code, message=message, ids=list(ids))
        )

    ids = {t.id for t in doc.tasks}
    milestones = {m.id: m for m in doc.milestones}
    by_id = {t.id: t for t in doc.tasks}
    for t in doc.tasks:
        for dep in t.depends_on:
            if dep not in ids:
                add(
                    "error",
                    "missing_dependency",
                    f"'{t.title}' depends on a task that does not exist.",
                    [t.id],
                )
        if t.milestone and t.milestone not in milestones:
            add(
                "error",
                "missing_milestone",
                f"'{t.title}' belongs to a milestone that does not exist.",
                [t.id],
            )
        elif t.milestone and t.status != "done":
            goal = milestones[t.milestone]
            if t.due and goal.due and t.due > goal.due:
                add(
                    "warning",
                    "after_milestone",
                    f"'{t.title}' is due on {t.due}, after its milestone '{goal.title}' "
                    f"on {goal.due}.",
                    [t.id, goal.id],
                )
        first = [by_id[d] for d in t.depends_on if d in by_id and by_id[d].due]
        later = max(first, key=lambda x: x.due, default=None)
        if later and t.due and t.status != "done" and later.due > t.due:
            add(
                "warning",
                "dates_out_of_order",
                f"'{t.title}' is due on {t.due}, before '{later.title}' on {later.due}, "
                "which it waits for.",
                [t.id, later.id],
            )
        if t.status == "done" and not t.evidence.strip():
            add(
                "warning",
                "no_evidence",
                f"'{t.title}' is done but has no completion evidence.",
                [t.id],
            )
        due = _day(t.due)
        if t.status != "done" and due and due < today:
            add("warning", "overdue", f"'{t.title}' was due on {t.due}.", [t.id])
        if t.status in ("doing", "done") and any(
            d in by_id and by_id[d].status != "done" for d in t.depends_on
        ):
            add(
                "warning",
                "dependency_not_done",
                f"'{t.title}' started before its dependencies were done.",
                [t.id],
            )
    for live, late in duties.too_early(doc.tasks):
        add(
            "warning",
            "duty_first",
            f"'{live.title}' comes before '{late[0].title}'. Finish that first.",
            [live.id, *(d.id for d in late)],
        )
    for t in doc.tasks:  # a loop of dependencies can never finish
        seen, stack = set(), list(t.depends_on)
        while stack:
            cur = stack.pop()
            if cur == t.id:
                add(
                    "error",
                    "cycle",
                    f"'{t.title}' depends on itself through other tasks.",
                    [t.id],
                )
                break
            if cur in seen or cur not in by_id:
                continue
            seen.add(cur)
            stack.extend(by_id[cur].depends_on)
    for r in doc.risks:
        review = _day(r.review_on)
        if r.status in ("open", "mitigating") and review and review < today:
            add(
                "warning",
                "risk_review_due",
                f"The review of risk '{r.description[:50]}' is overdue.",
                [r.id],
            )
    for e in doc.experiments:
        if e.status == "finished" and not e.result.strip():
            add(
                "warning",
                "no_result",
                f"Experiment '{e.hypothesis[:50]}' finished without a recorded result.",
                [e.id],
            )
    for p in doc.legal:
        if p.source_url and not p.source_url.startswith("https://"):
            add(
                "error",
                "bad_source",
                f"'{p.topic}' needs an https source link.",
                [p.id],
            )
    return issues


# ---- deterministic summaries ---------------------------------------------------------------


def milestone_progress(doc: Execution) -> list[dict]:
    out = []
    for m in doc.milestones:
        tasks = [t for t in doc.tasks if t.milestone == m.id]
        done = sum(1 for t in tasks if t.status == "done")
        out.append(
            {
                "id": m.id,
                "title": m.title,
                "due": m.due,
                "tasks": len(tasks),
                "done": done,
                "percent": round(100 * done / len(tasks)) if tasks else None,
            }
        )
    return out


def in_order(tasks: list[Task]) -> list[Task]:
    """The order to do things in: earliest due date first, then priority."""
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(tasks, key=lambda t: (_day(t.due) or date.max, rank[t.priority]))


def stuck(doc: Execution) -> list[dict]:
    """Open tasks that cannot move yet, each with its `kind`: "blocked" when the person marked
    it so, "waiting" when an earlier task is not done. The two are counted apart."""
    by_id = {t.id: t for t in doc.tasks}
    first = duties.holding(doc.tasks)
    out = []
    for t in in_order(doc.tasks):
        if t.status == "done":
            continue
        waiting = [
            by_id[d].title
            for d in t.depends_on
            if d in by_id and by_id[d].status != "done"
        ] + [d.title for d in first.get(t.id, [])]
        if t.status == "blocked" or waiting:
            out.append(
                {
                    "id": t.id,
                    "title": t.title,
                    "kind": "blocked" if t.status == "blocked" else "waiting",
                    "reason": "waiting for: " + ", ".join(waiting)
                    if waiting
                    else "marked blocked",
                }
            )
    return out


def this_week(doc: Execution, today: date | None = None) -> list[dict]:
    """Open, unblocked tasks that are already started or due within seven days, most urgent first."""
    today = today or date.today()
    held = {b["id"] for b in stuck(doc)}
    picked = []
    for t in doc.tasks:
        if t.status in ("done", "blocked") or t.id in held:
            continue
        due = _day(t.due)
        if t.status == "doing" or (due and (due - today).days <= 7):
            picked.append(t)
    return [
        {
            "id": t.id,
            "title": t.title,
            "due": t.due,
            "priority": t.priority,
            "status": t.status,
        }
        for t in in_order(picked)
    ]


def risk_order(doc: Execution) -> list[dict]:
    live = [r for r in doc.risks if r.status in ("open", "mitigating")]
    live.sort(key=lambda r: (-(r.likelihood * r.impact), r.id))
    return [
        {
            "id": r.id,
            "description": r.description,
            "rating": r.likelihood * r.impact,
            "status": r.status,
            "mitigation": r.mitigation,
        }
        for r in live
    ]


def variance(doc: Execution, expected_months: list[dict]) -> list[dict]:
    """Entered actuals beside the plan's expected case for the same operating month."""
    plan = {m["month"]: m for m in expected_months}
    rows = []
    for a in sorted(doc.actuals, key=lambda a: a.month):
        p = plan.get(a.month)
        row = {
            "month": a.month,
            "actual_revenue": a.revenue,
            "actual_expenses": a.expenses,
            "actual_profit": round(a.revenue - a.expenses, 2),
        }
        if p:
            planned_exp = p["variable_costs"] + p["fixed_costs"] + p.get("tax", 0)
            row |= {
                "planned_revenue": p["revenue"],
                "planned_expenses": planned_exp,
                "revenue_difference": round(a.revenue - p["revenue"], 2),
                "expense_difference": round(a.expenses - planned_exp, 2),
            }
        else:
            row["planned_revenue"] = None
        rows.append(row)
    return rows


def summary(
    doc: Execution, expected_months: list[dict] | None = None, today: date | None = None
) -> dict:
    return {
        "this_week": this_week(doc, today),
        "blocked": [b for b in stuck(doc) if b["kind"] == "blocked"],
        "waiting": [b for b in stuck(doc) if b["kind"] == "waiting"],
        "milestones": milestone_progress(doc),
        "risks": risk_order(doc)[:5],
        "variance": variance(doc, expected_months or []),
        "counts": {k: len(getattr(doc, k)) for k in COLLECTIONS},
        "note": "Risk order is likelihood times impact as you rated them, not a probability. Variance compares entered actuals with your saved plan.",
    }


def describe(doc: Execution) -> str:
    lines = []
    for t in doc.tasks:
        lines.append(
            f"task {t.id}: {t.title} [{t.status}, {t.priority}] due={t.due} assignee={t.assignee} depends_on={t.depends_on} milestone={t.milestone}"
        )
    lines += [f"milestone {m.id}: {m.title} due={m.due}" for m in doc.milestones]
    lines += [
        f"risk {r.id}: {r.description} (likelihood {r.likelihood}, impact {r.impact}, {r.status})"
        for r in doc.risks
    ]
    lines += [
        f"experiment {e.id}: {e.hypothesis} [{e.status}]" for e in doc.experiments
    ]
    return "\n".join(lines) or "(nothing recorded yet)"


# ---- operations ---------------------------------------------------------------------------


class AddItem(BaseModel):
    op: Literal["add_item"]
    collection: Literal[
        "tasks",
        "milestones",
        "risks",
        "actuals",
        "feedback",
        "experiments",
        "decisions",
        "reviews",
        "legal",
    ]
    item: dict = Field(
        description="Fields of the new item; its id is assigned for you."
    )


class UpdateItem(BaseModel):
    op: Literal["update_item"]
    collection: Literal[
        "tasks",
        "milestones",
        "risks",
        "actuals",
        "feedback",
        "experiments",
        "decisions",
        "reviews",
        "legal",
    ]
    id: str
    changes: dict


class RemoveItem(BaseModel):
    op: Literal["remove_item"]
    collection: Literal[
        "tasks",
        "milestones",
        "risks",
        "actuals",
        "feedback",
        "experiments",
        "decisions",
        "reviews",
        "legal",
    ]
    id: str


class SetPitch(BaseModel):
    op: Literal["set_pitch"]
    section: Literal[
        "problem",
        "solution",
        "target_market",
        "business_model",
        "financial_assumptions",
        "differentiation",
        "progress",
        "team",
        "funding_ask",
        "evidence",
    ]
    text: Long


Operation = Annotated[
    AddItem | UpdateItem | RemoveItem | SetPitch, Field(discriminator="op")
]


class OperationList(BaseModel):
    operations: list[Operation] = Field(max_length=40)


def new_id(doc: Execution, collection: str) -> str:
    taken = {i.id for i in getattr(doc, collection)}
    n = 1
    while f"{STEMS[collection]}-{n}" in taken:
        n += 1
    return f"{STEMS[collection]}-{n}"


def _apply(doc: Execution, op, today: date) -> str:
    if isinstance(op, SetPitch):
        doc.pitch[op.section] = op.text
        return f"Wrote the pitch section on {op.section.replace('_', ' ')}."
    items = getattr(doc, op.collection)
    model = COLLECTIONS[op.collection]
    if isinstance(op, AddItem):
        item = model.model_validate({**op.item, "id": new_id(doc, op.collection)})
        items.append(item)
        return f"Added to {op.collection}: {getattr(item, 'title', None) or getattr(item, 'description', None) or getattr(item, 'hypothesis', None) or getattr(item, 'topic', None) or item.id}."
    found = next((i for i in items if i.id == op.id), None)
    if found is None:
        raise KeyError(f"There is no {STEMS[op.collection]} '{op.id}'.")
    if isinstance(op, RemoveItem):
        items.remove(found)
        if op.collection == "tasks":
            for t in doc.tasks:
                t.depends_on = [d for d in t.depends_on if d != op.id]
        if op.collection == "milestones":
            for t in doc.tasks:
                if t.milestone == op.id:
                    t.milestone = None
        return f"Removed {op.id}."
    changes = {k: v for k, v in op.changes.items() if k != "id"}
    updated = model.model_validate({**found.model_dump(), **changes})
    if op.collection == "tasks" and updated.status == "done" and not updated.done_on:
        updated.done_on = today.isoformat()
    items[items.index(found)] = updated
    return f"Updated {op.id}."


class Outcome(BaseModel):
    document: Execution
    applied: list[str] = Field(default_factory=list)
    refused: list[dict] = Field(default_factory=list)


def apply_operations(doc: Execution, raw: list, today: date | None = None) -> Outcome:
    """Apply what is valid, in order, to a copy. A change that creates a new error (a missing
    link, a dependency loop) is refused with its reason."""
    today = today or date.today()
    work = doc.model_copy(deep=True)
    applied, refused = [], []
    for item in raw:
        try:
            op = OperationList.model_validate({"operations": [item]}).operations[0]
        except ValidationError as exc:
            first = exc.errors()[0]
            refused.append(
                {
                    "operation": item if isinstance(item, dict) else {},
                    "reason": f"{'.'.join(str(p) for p in first['loc'][2:])}: {first['msg']}",
                }
            )
            continue
        trial = work.model_copy(deep=True)
        try:
            done = _apply(trial, op, today)
            Execution.model_validate(trial.model_dump())
            before = {i.message for i in check(work, today) if i.severity == "error"}
            new = [
                i
                for i in check(trial, today)
                if i.severity == "error" and i.message not in before
            ]
            if new:
                raise ValueError(new[0].message)
        except (KeyError, ValueError, ValidationError) as exc:
            reason = (
                exc.args[0] if isinstance(exc, KeyError) else str(exc).split("\n")[0]
            )
            refused.append({"operation": op.model_dump(), "reason": str(reason)})
            continue
        applied.append(done)
        work = trial
    return Outcome(document=work, applied=applied, refused=refused)


# ---- a starting point from what the venture already has ------------------------------------


class Goal(BaseModel):
    """One outcome the person wants, broken into steps for them to review."""

    title: str = Field(min_length=1, max_length=120)
    steps: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        default_factory=list, max_length=6
    )
    # Numbers (from 1) of earlier goals that must be finished before this one starts.
    after: list[int] = Field(default_factory=list, max_length=8)


class Brief(BaseModel):
    """What the model reads from the venture's memory; code turns it into starter records."""

    goals: list[Goal] = Field(default_factory=list, max_length=8)
    risks: list[Annotated[str, Field(max_length=200)]] = Field(
        default_factory=list, max_length=6
    )

    @field_validator("goals", mode="before")
    @classmethod
    def _plain_goals(cls, goals):
        return [{"title": g} if isinstance(g, str) else g for g in goals]


# Places to check, not requirements. The person reads each source and records the date.
INDIA_POINTERS = (
    (
        "Business registration options",
        "Ministry of Corporate Affairs",
        "https://www.mca.gov.in/",
    ),
    (
        "Udyam (MSME) registration",
        "Udyam Registration portal",
        "https://udyamregistration.gov.in/",
    ),
    ("GST registration and returns", "GST portal", "https://www.gst.gov.in/"),
    (
        "Recognition and schemes for startups",
        "Startup India",
        "https://www.startupindia.gov.in/",
    ),
    (
        "Approvals and licences for your kind of business",
        "National Single Window System",
        "https://www.nsws.gov.in/",
    ),
)


def _plan_goals(doc: Execution, goals: list[Goal]) -> None:
    """A goal with steps becomes a milestone holding a chain of tasks; one without stays a
    single task. A goal that comes after another waits for that goal's last task."""
    last_task: list[str] = []
    for number, goal in enumerate(goals, start=1):
        milestone = None
        if goal.steps:
            milestone = f"milestone-{len(doc.milestones) + 1}"
            doc.milestones.append(Milestone(id=milestone, title=goal.title))
        # Only earlier goals count, so the plan can never wait on itself.
        waits_for = [
            last_task[n - 1] for n in sorted(set(goal.after)) if 0 < n < number
        ]
        for step in duties.steps_in_order(goal.steps) or [goal.title]:
            task = Task(
                id=f"task-{len(doc.tasks) + 1}",
                title=step,
                detail="Suggested step. Change it to fit." if goal.steps else "",
                milestone=milestone,
                depends_on=waits_for,
            )
            doc.tasks.append(task)
            waits_for = [task.id]
        last_task.append(task.id)


def starter(brief: Brief, today: date | None = None) -> Execution:
    today = today or date.today()
    doc = Execution()
    _plan_goals(doc, brief.goals)
    duties.put_first(doc.tasks)
    for risk in brief.risks:
        doc.risks.append(Risk(id=f"risk-{len(doc.risks) + 1}", description=risk))
    for n, (topic, source, url) in enumerate(INDIA_POINTERS, start=1):
        doc.legal.append(
            LegalPointer(
                id=f"legal-{n}",
                topic=topic,
                source_name=source,
                source_url=url,
                note="Pointer only. Read the source and record the date you checked it; this app does not state what applies to you.",
            )
        )
    return doc
