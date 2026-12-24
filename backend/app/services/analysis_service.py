"""Business logic for creating startups and running/persisting their analysis pipeline."""

from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.analysis.business_plan import build_business_plan
from app.analysis.founder_dashboard import build_founder_dashboard
from app.analysis.idea_expansion import build_deterministic_idea_expansion
from app.analysis.idea_expansion_reviewer import (
    build_idea_expansion_context,
    generate_idea_expansion_safely,
)
from app.analysis.mentor_reviewer import build_mentor_context, review_mentor_safely
from app.analysis.mentor_synthesis import build_deterministic_mentor
from app.analysis.orchestrator import stream_pipeline
from app.analysis.stage_labels import stage_label_for
from app.analysis.strategic_opportunity import build_deterministic_strategic_opportunity
from app.analysis.strategic_opportunity_reviewer import (
    build_strategic_opportunity_context,
    generate_strategic_opportunity_safely,
)
from app.analysis.venture_positioning import (
    build_model_category,
    resolve_venture_positioning,
)
from app.ml.positioning_taxonomy import TAXONOMY_VERSION, score_taxonomy
from app.ml.revenue_scenario import estimate_revenue_scenario
from app.models.analysis import Analysis
from app.models.startup import Startup
from app.schemas.analysis import AnalysisResponse
from app.schemas.planning import PlanningOutputs
from app.schemas.startup import StartupCreateRequest
from app.services import analysis_events, planning
from app.services.advanced_insight_scoring import build_advanced_insights

logger = logging.getLogger(__name__)


def _regenerate_mentor_interpretation(
    analysis: Analysis, startup: Startup | None
) -> dict | None:
    """Regenerate mentor interpretation."""
    judge_summary = analysis.judge_summary
    if judge_summary is None:
        return None

    startup_name = startup.name if startup is not None else ""
    startup_description = startup.description if startup is not None else ""
    market_evidence = (startup.market_evidence if startup is not None else None) or {}

    baseline = build_deterministic_mentor(
        startup_name=startup_name,
        startup_description=startup_description,
        judge_summary=judge_summary,
        funding_assessment=analysis.funding_assessment or {},
        success_prediction=analysis.success_prediction,
        revenue_estimate=analysis.revenue_estimate,
        market_intelligence=analysis.market_intelligence,
        competitor_analysis=analysis.competitor_analysis,
        customer_personas=analysis.customer_personas,
        business_model=analysis.business_model,
        market_evidence=market_evidence,
    )
    context = build_mentor_context(
        startup_name,
        startup_description,
        baseline,
        business_archetype=(judge_summary.get("venture_positioning") or {}).get(
            "business_archetype"
        ),
        market_evidence=market_evidence,
        success_prediction=analysis.success_prediction,
    )
    return review_mentor_safely(context, baseline, startup_name, startup_description)


def _regenerate_idea_expansion(
    mentor_interpretation: dict | None,
    judge_summary: dict | None,
    startup: Startup | None,
) -> dict | None:
    """Regenerate idea expansion."""
    if mentor_interpretation is None:
        return None

    startup_name = startup.name if startup is not None else ""
    startup_description = startup.description if startup is not None else ""
    venture_positioning = (judge_summary or {}).get("venture_positioning") or {}
    feature_gap = mentor_interpretation.get("feature_gap_analysis") or {}
    mvp_recommendation = mentor_interpretation.get("mvp_recommendation") or {}
    funding_level = (mentor_interpretation.get("mentor_verdict") or {}).get(
        "readiness_level", "early_stage"
    )

    market_evidence = (startup.market_evidence if startup is not None else None) or {}
    baseline = build_deterministic_idea_expansion(
        venture_positioning, feature_gap, mvp_recommendation, market_evidence
    )
    context = build_idea_expansion_context(
        startup_name,
        startup_description,
        venture_positioning,
        feature_gap,
        mvp_recommendation,
        funding_level,
        business_archetype=venture_positioning.get("business_archetype"),
        market_evidence=market_evidence,
    )
    return generate_idea_expansion_safely(context, baseline)


def _regenerate_strategic_opportunity(
    mentor_interpretation: dict | None,
    judge_summary: dict | None,
    startup: Startup | None,
    analysis: Analysis,
) -> dict | None:
    """Regenerate strategic opportunity."""
    if mentor_interpretation is None:
        return None

    startup_name = startup.name if startup is not None else ""
    startup_description = startup.description if startup is not None else ""
    venture_positioning = (judge_summary or {}).get("venture_positioning") or {}
    feature_gap = mentor_interpretation.get("feature_gap_analysis") or {}
    founder_guidance_items = mentor_interpretation.get("founder_guidance_items") or []
    funding_level = (mentor_interpretation.get("mentor_verdict") or {}).get(
        "readiness_level", "early_stage"
    )

    baseline = build_deterministic_strategic_opportunity(
        venture_positioning,
        analysis.market_intelligence,
        analysis.customer_personas,
        analysis.business_model,
        analysis.competitor_analysis,
        feature_gap,
        founder_guidance_items,
        analysis.funding_assessment or {},
    )
    context = build_strategic_opportunity_context(
        startup_name,
        startup_description,
        venture_positioning,
        analysis.market_intelligence,
        analysis.business_model,
        analysis.competitor_analysis,
        feature_gap,
        funding_level,
        business_archetype=venture_positioning.get("business_archetype"),
        market_evidence=(startup.market_evidence if startup is not None else None)
        or {},
    )
    return generate_strategic_opportunity_safely(context, baseline)


def _regenerate_business_plan(
    mentor_interpretation: dict | None,
    judge_summary: dict | None,
    market_evidence: dict | None,
    revenue_assumptions: dict | None,
    analysis: Analysis,
    startup_description: str | None = None,
) -> dict | None:
    """Rebuild `business_plan` from a just-regenerated `mentor_interpretation` — called after
    `_regenerate_mentor_interpretation` in both correction helpers below so a positioning/revenue
    correction never leaves a stale business plan (a money plan or blueprint built from the now-
    outdated archetype/revenue inputs) behind. Returns None if there is no mentor_interpretation to
    derive from yet."""
    if mentor_interpretation is None:
        analysis.founder_dashboard = None
        return None
    venture_positioning = (judge_summary or {}).get("venture_positioning") or {}
    business_archetype = venture_positioning.get("business_archetype") or {}
    market_intelligence = analysis.market_intelligence or {}
    funding_stage_ladder = mentor_interpretation.get("funding_stage_ladder") or {}
    plan = build_business_plan(
        business_archetype=business_archetype,
        market_evidence=market_evidence or {},
        revenue_assumptions=revenue_assumptions or {},
        capital_context=market_intelligence.get("capital_context"),
        capital_guidance=market_intelligence.get("capital_guidance"),
        current_stage_label=funding_stage_ladder.get("current_stage_label"),
        next_stage_label=funding_stage_ladder.get("next_stage_label"),
        risk_assessment=(analysis.student3_outputs or {}).get("risks"),
        startup_description=startup_description,
        current_stage=funding_stage_ladder.get("current_stage"),
        concise_verdict=(mentor_interpretation.get("mentor_verdict") or {}).get(
            "concise_verdict"
        ),
    )
    analysis.founder_dashboard = build_founder_dashboard(plan)
    return plan


def create_startup(
    db: Session, payload: StartupCreateRequest, owner_id: uuid.UUID
) -> Startup:
    now = datetime.now(timezone.utc)
    startup = Startup(
        owner_id=owner_id,
        name=payload.name,
        description=payload.description,
        funding_answers=payload.funding_answers.model_dump(),
        company_metrics=payload.company_metrics.model_dump(),
        revenue_assumptions=payload.revenue_assumptions.model_dump(),
        market_evidence=payload.market_evidence.model_dump(),
        customer_rfm=payload.customer_rfm.model_dump()
        if payload.customer_rfm
        else None,
        created_at=now,
        updated_at=now,
    )
    db.add(startup)
    db.commit()
    db.refresh(startup)
    return startup


def get_startup(db: Session, startup_id: uuid.UUID) -> Startup | None:
    return db.get(Startup, startup_id)


def analysis_view(db: Session, analysis: Analysis) -> AnalysisResponse:
    """The analysis as served: a v2 business plan has its money sections filled from the
    venture's current finance and procurement documents. The stored row is not changed."""
    view = AnalysisResponse.model_validate(analysis)
    plan = planning.apply_documents(db, analysis.startup_id, view.business_plan)
    if plan is not view.business_plan:
        view.business_plan = plan
        view.founder_dashboard = build_founder_dashboard(plan)
        view.advanced_insights = build_advanced_insights(
            view.industry_prediction,
            view.success_prediction,
            view.funding_assessment,
            plan,
        )
    return view


def get_analysis(db: Session, analysis_id: uuid.UUID) -> Analysis | None:
    return db.get(Analysis, analysis_id)


def reconcile_stale_running_analyses(db: Session) -> int:
    """Marks every `Analysis` row still `status='RUNNING'` as `FAILED`."""
    now = datetime.now(timezone.utc)
    stale = (
        db.execute(select(Analysis).where(Analysis.status == "RUNNING")).scalars().all()
    )
    for analysis in stale:
        analysis.status = "FAILED"
        analysis.error_message = "Interrupted by a server restart — please retry."
        analysis.updated_at = now
        db.add(analysis)
    if stale:
        db.commit()
    return len(stale)


def start_analysis_for_startup(
    db: Session, startup: Startup, session_factory: sessionmaker
) -> Analysis:
    """Start analysis for startup."""
    now = datetime.now(timezone.utc)
    analysis = Analysis(
        startup_id=startup.id, status="RUNNING", created_at=now, updated_at=now
    )
    db.add(analysis)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.execute(
            select(Analysis).where(
                Analysis.startup_id == startup.id, Analysis.status == "RUNNING"
            )
        ).scalar_one()
        return existing
    db.refresh(analysis)

    thread = threading.Thread(
        target=_execute_analysis_stream,
        args=(
            analysis.id,
            startup.name,
            startup.description,
            startup.funding_answers,
            startup.company_metrics,
            startup.revenue_assumptions,
            startup.market_evidence,
            startup.customer_rfm,
            session_factory,
        ),
        daemon=True,
    )
    thread.start()
    return analysis


def _execute_analysis_stream(
    analysis_id: uuid.UUID,
    startup_name: str,
    startup_description: str,
    funding_answers: dict[str, Any],
    company_metrics: dict[str, Any],
    revenue_assumptions: dict[str, Any],
    market_evidence: dict[str, Any],
    customer_rfm: dict[str, float] | None,
    session_factory: sessionmaker,
) -> None:
    """Execute analysis stream."""
    db = session_factory()
    accumulated: dict[str, Any] = {"trace": []}
    try:
        for node_name, delta in stream_pipeline(
            startup_name=startup_name,
            startup_description=startup_description,
            funding_answers=funding_answers,
            company_metrics=company_metrics,
            revenue_assumptions=revenue_assumptions,
            market_evidence=market_evidence,
            customer_rfm=customer_rfm,
        ):
            for key, value in delta.items():
                if key == "trace":
                    accumulated.setdefault("trace", []).extend(value)
                else:
                    accumulated[key] = value
            _persist_progress(db, analysis_id, node_name, accumulated)
            analysis_events.publish(str(analysis_id), {"node": node_name})
            # The only node after "persistence" formats a trace entry. Stopping here
            # avoids a race with callers who see the final status and tear down their
            # resources.
            if node_name == "persistence":
                break
    except Exception as exc:  # noqa: BLE001 - a background thread must never crash silently and
        # leave an analysis permanently stuck "RUNNING"; this is the one intentional bare-except
        # here, mirroring orchestrator.py's own single bare-except for the optional LLM layer.
        logger.exception(
            "Unexpected error during background analysis run for %s", analysis_id
        )
        analysis = db.get(Analysis, analysis_id)
        if analysis is not None:
            analysis.status = "FAILED"
            analysis.error_message = f"Unexpected error: {exc}"
            analysis.updated_at = datetime.now(timezone.utc)
            db.add(analysis)
            db.commit()
        analysis_events.publish(str(analysis_id), {"node": "error"})
    finally:
        db.close()


def _persist_progress(
    db: Session, analysis_id: uuid.UUID, node_name: str, state: dict[str, Any]
) -> None:
    """Persist progress."""
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return

    analysis.current_node = node_name
    analysis.current_stage = stage_label_for(node_name)

    if "industry_prediction" in state:
        industry = state.get("industry_prediction")
        analysis.industry_prediction = industry
        analysis.industry_model_version = (
            industry.get("model_version") if industry else None
        )
    if "funding_assessment" in state:
        funding = state.get("funding_assessment")
        analysis.funding_assessment = funding
        analysis.funding_rubric_version = (
            funding.get("rubric_version") if funding else None
        )
    if "success_prediction" in state:
        success_prediction = state.get("success_prediction")
        analysis.success_prediction = success_prediction
        analysis.success_model_version = (
            success_prediction.get("model_version") if success_prediction else None
        )
    if "revenue_estimate" in state:
        revenue_estimate = state.get("revenue_estimate")
        analysis.revenue_estimate = revenue_estimate
        analysis.revenue_engine_version = (
            revenue_estimate.get("engine_version") if revenue_estimate else None
        )
    if "market_intelligence" in state:
        analysis.market_intelligence = state.get("market_intelligence")
    if "competitor_analysis" in state:
        analysis.competitor_analysis = state.get("competitor_analysis")
    if "customer_personas" in state:
        analysis.customer_personas = state.get("customer_personas")
    if "business_model" in state:
        analysis.business_model = state.get("business_model")
    if "judge_summary" in state:
        analysis.judge_summary = state.get("judge_summary")
    if "mentor_interpretation" in state:
        analysis.mentor_interpretation = state.get("mentor_interpretation")
    if "idea_expansion" in state:
        analysis.idea_expansion = state.get("idea_expansion")
    if "strategic_opportunity" in state:
        analysis.strategic_opportunity = state.get("strategic_opportunity")
    if "business_plan" in state:
        analysis.business_plan = state.get("business_plan")
    if "founder_dashboard" in state:
        analysis.founder_dashboard = state.get("founder_dashboard")

    customer_segment = state.get("customer_segment")
    if customer_segment is not None:
        analysis.student3_outputs = PlanningOutputs(
            customer_segment=customer_segment,
            ranked_actions=state.get("ranked_actions") or [],
            innovation_opportunities=state.get("innovation_opportunities") or [],
            risks=state.get("risk_assessment") or [],
            growth_strategy=state.get("growth_strategy") or [],
            pitch_deck=state.get("pitch_deck") or [],
            executive_summary=[
                (state.get("judge_summary") or {}).get("overall_assessment", "")
            ],
        ).model_dump()

    analysis.workflow_trace = state.get("trace")
    if state.get("error"):
        analysis.error_message = state.get("error")

    # The "persistence" node is the single place the graph decides the terminal status (see
    # orchestrator.py's `_make_persistence_node`) — its own delta always carries the real,
    # authoritative COMPLETED/FAILED value.
    if node_name == "persistence":
        analysis.status = state.get("status", "FAILED")

    analysis.updated_at = datetime.now(timezone.utc)
    db.add(analysis)
    db.commit()


def apply_industry_correction(
    db: Session,
    analysis_id: uuid.UUID,
    primary_domain: str,
    secondary_domains: list[str],
) -> Analysis | None:
    """Apply industry correction."""
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return None
    startup = db.get(Startup, analysis.startup_id)

    judge_summary = dict(analysis.judge_summary or {})
    previous_positioning = judge_summary.get("venture_positioning")
    model_category = judge_summary.get("model_category") or build_model_category(
        analysis.industry_prediction
    )

    taxonomy_result = score_taxonomy(startup.description if startup is not None else "")
    resolution = resolve_venture_positioning(
        taxonomy_result,
        model_category,
        provider_recommendation=None,
        user_override=primary_domain,
    )
    new_positioning = resolution["venture_positioning"]
    if secondary_domains:
        new_positioning["secondary_domains"] = secondary_domains

    now = datetime.now(timezone.utc)
    history_entry = {
        "previous_positioning": previous_positioning,
        "override": {
            "primary_domain": primary_domain,
            "secondary_domains": secondary_domains,
        },
        "taxonomy_version": TAXONOMY_VERSION,
        "corrected_at": now.isoformat(),
    }

    judge_summary["venture_positioning"] = new_positioning
    judge_summary["positioning_correction_rationale"] = resolution[
        "correction_rationale"
    ]
    analysis.judge_summary = judge_summary
    analysis.positioning_correction_history = [
        *(analysis.positioning_correction_history or []),
        history_entry,
    ]
    analysis.mentor_interpretation = _regenerate_mentor_interpretation(
        analysis, startup
    )
    analysis.idea_expansion = _regenerate_idea_expansion(
        analysis.mentor_interpretation, judge_summary, startup
    )
    analysis.strategic_opportunity = _regenerate_strategic_opportunity(
        analysis.mentor_interpretation, judge_summary, startup, analysis
    )
    analysis.business_plan = _regenerate_business_plan(
        analysis.mentor_interpretation,
        judge_summary,
        startup.market_evidence if startup else None,
        startup.revenue_assumptions if startup else None,
        analysis,
        startup.description if startup else None,
    )
    analysis.updated_at = now
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis


def apply_revenue_assumptions_update(
    db: Session, analysis_id: uuid.UUID, updates: dict[str, float | None]
) -> Analysis | None:
    """Persist a partial (or complete) edit to the founder's revenue assumptions and recompute the conservative/base/optimistic scenarios server-side."""
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return None
    startup = db.get(Startup, analysis.startup_id)

    previous_assumptions = (
        dict(startup.revenue_assumptions or {}) if startup is not None else {}
    )
    updated_assumptions = dict(previous_assumptions)
    for field, value in updates.items():
        if value is None:
            updated_assumptions.pop(field, None)
        else:
            updated_assumptions[field] = value

    judge_summary = analysis.judge_summary or {}
    venture_positioning = judge_summary.get("venture_positioning") or {}
    model_category = judge_summary.get("model_category") or {}

    new_revenue_estimate = estimate_revenue_scenario(
        updated_assumptions.get("price_per_customer_usd"),
        updated_assumptions.get("initial_customers"),
        updated_assumptions.get("monthly_growth_rate_pct"),
        updated_assumptions.get("gross_margin_pct"),
        primary_domain=venture_positioning.get("primary_domain"),
        model_category_label=model_category.get("label"),
    )

    now = datetime.now(timezone.utc)
    history_entry = {
        "previous_assumptions": previous_assumptions,
        "updated_assumptions": updated_assumptions,
        "changed_fields": sorted(updates.keys()),
        "updated_at": now.isoformat(),
    }

    if startup is not None:
        startup.revenue_assumptions = updated_assumptions
        startup.updated_at = now
        db.add(startup)

    analysis.revenue_estimate = new_revenue_estimate
    analysis.revenue_engine_version = new_revenue_estimate.get("engine_version")
    analysis.revenue_assumptions_history = [
        *(analysis.revenue_assumptions_history or []),
        history_entry,
    ]
    analysis.mentor_interpretation = _regenerate_mentor_interpretation(
        analysis, startup
    )
    analysis.idea_expansion = _regenerate_idea_expansion(
        analysis.mentor_interpretation, judge_summary, startup
    )
    analysis.strategic_opportunity = _regenerate_strategic_opportunity(
        analysis.mentor_interpretation, judge_summary, startup, analysis
    )
    analysis.business_plan = _regenerate_business_plan(
        analysis.mentor_interpretation,
        judge_summary,
        startup.market_evidence if startup else None,
        updated_assumptions,
        analysis,
        startup.description if startup else None,
    )
    analysis.updated_at = now
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis
