import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONVariant, UUIDType


class Analysis(Base):
    """One full orchestrator run for a startup: industry prediction, funding readiness, and the
    Judge Agent's synthesis of both. See docs/ARCHITECTURE.md for the orchestration flow.
    """

    __tablename__ = "analyses"
    __table_args__ = (
        Index("ix_analyses_startup_id", "startup_id"),
        Index(
            "ux_analyses_one_running_per_startup",
            "startup_id",
            unique=True,
            postgresql_where=text("status = 'RUNNING'"),
            sqlite_where=text("status = 'RUNNING'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="PENDING")

    # Act IV (The Forging) live-progress fields â€” written incrementally by the background
    # analysis thread after every real orchestrator node completes (see
    # app.services.analysis_service._execute_analysis_stream), not just once at the end. Both
    # null until the first node of a run has completed; both stay at their last real value once
    # status reaches COMPLETED/FAILED (never cleared, so a late page load still shows where the
    # run finished). `current_stage` is `app.analysis.stage_labels.stage_label_for(current_node)`.
    current_node: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_stage: Mapped[str | None] = mapped_column(Text, nullable=True)

    industry_model_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    industry_prediction: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    funding_rubric_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    funding_assessment: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    success_model_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    success_prediction: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    revenue_engine_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    revenue_estimate: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    market_intelligence: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)
    competitor_analysis: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)
    customer_personas: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)
    business_model: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    judge_summary: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)
    workflow_trace: Mapped[list | None] = mapped_column(JSONVariant, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    positioning_correction_history: Mapped[list | None] = mapped_column(
        JSONVariant, nullable=True, default=list
    )

    # Production-hardening phase: auditable history of founder-initiated revenue-assumption edits
    # â€” see app.services.analysis_service.apply_revenue_assumptions_update. Each entry records the
    # previous and updated assumption dicts, which fields changed, and a timestamp. Never mutated
    # in place â€” only appended to, exactly like positioning_correction_history above.
    revenue_assumptions_history: Mapped[list | None] = mapped_column(
        JSONVariant, nullable=True, default=list
    )

    # Full Mentor Orchestration phase â€” see app.analysis.mentor_synthesis/mentor_reviewer. One
    # coherent MentorInterpretation dict per run; null only for a run whose judge node itself
    # failed, or a pre-existing analysis persisted before this phase.
    mentor_interpretation: Mapped[dict | None] = mapped_column(
        JSONVariant, nullable=True
    )

    idea_expansion: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    strategic_opportunity: Mapped[dict | None] = mapped_column(
        JSONVariant, nullable=True
    )

    student3_outputs: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    business_plan: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    founder_dashboard: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
