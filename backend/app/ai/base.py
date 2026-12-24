"""Provider-neutral interface for the optional LLM narrative layer.

Any provider (Generated today; other hosted or local models later, if ever added) implements this Protocol.
Nothing outside `backend/app/ai/` imports a specific provider — callers only ever see
`LLMProvider` and go through `backend/app/ai/factory.py` to get one (or None).
"""

from __future__ import annotations

from typing import Protocol

from app.ai.schemas import (
    CompetitorPossibilitiesContext,
    GeneratedCompetitorPossibilities,
    GeneratedIdeaExpansion,
    GeneratedMentorAdvice,
    GeneratedPositioningRecommendation,
    GeneratedStrategicOpportunity,
    GeneratedUnifiedStrategicIntelligence,
    GeneratedVentureProfile,
    IdeaExpansionContext,
    MentorContext,
    NarrativeContext,
    NarrativeEnhancement,
    PositioningReviewContext,
    StrategicOpportunityContext,
    VentureProfileContext,
)


class LLMUnavailable(RuntimeError):
    """Raised by any provider for every failure mode: missing/invalid key, timeout, rate limit,
    network error, malformed JSON, or a response that fails schema validation. Callers only ever
    need to catch this one exception type to fall back to the deterministic path."""


class LLMProvider(Protocol):
    def generate_narrative(self, context: NarrativeContext) -> NarrativeEnhancement:
        """Return a validated narrative enhancement, or raise LLMUnavailable."""
        ...

    def review_positioning(
        self, context: PositioningReviewContext
    ) -> GeneratedPositioningRecommendation:
        """Return a validated, schema-constrained positioning recommendation, or raise
        LLMUnavailable. Purely advisory — see app.analysis.venture_positioning for how the Judge
        Agent (the sole final authority) weighs this."""
        ...

    def suggest_competitor_possibilities(
        self, context: CompetitorPossibilitiesContext
    ) -> GeneratedCompetitorPossibilities:
        """Return a validated, sanitized list of category-level competitor possibilities, or raise
        LLMUnavailable. Never a named company — see app.analysis.competitors."""
        ...

    def generate_mentor_advice(self, context: MentorContext) -> GeneratedMentorAdvice:
        """Generate mentor advice."""
        ...

    def generate_idea_expansion(
        self, context: IdeaExpansionContext
    ) -> GeneratedIdeaExpansion:
        """Return a validated, schema-bounded set of additional Idea Expansion possibilities, or
        raise LLMUnavailable. Purely additive and advisory — see app.analysis.idea_expansion_reviewer,
        which appends only safety-checked items onto the deterministic Idea Expansion baseline;
        nothing here can replace or alter venture positioning, funding readiness, or any other
        Judge-owned field."""
        ...

    def generate_strategic_opportunity(
        self, context: StrategicOpportunityContext
    ) -> GeneratedStrategicOpportunity:
        """Return a validated, schema-bounded set of additional adjacent-market/future-expansion
        reasoning and strategic risks, or raise LLMUnavailable. Purely additive and advisory — see
        app.analysis.strategic_opportunity_reviewer, which appends only safety-checked items onto the
        deterministic Strategic Opportunity baseline; `primary_opportunity` and every Judge-owned
        field remain entirely deterministic regardless of this response."""
        ...

    def generate_unified_strategic_intelligence(
        self,
        mentor_context: MentorContext,
        idea_expansion_context: IdeaExpansionContext,
        strategic_opportunity_context: StrategicOpportunityContext,
    ) -> GeneratedUnifiedStrategicIntelligence:
        """AI Call-Site Consolidation: one request that answers what would otherwise be three
        separate calls (generate_mentor_advice + generate_idea_expansion + generate_strategic_
        opportunity), returning all three sections in one structured response, or raising
        LLMUnavailable. Callers (see app.analysis.ai_orchestration.fetch_unified_intelligence_safely)
        fall back to the three individual calls above whenever this fails for any reason — this
        method is a call-count optimization, never a new capability or a new trust boundary."""
        ...

    def generate_venture_profile(
        self, context: VentureProfileContext
    ) -> GeneratedVentureProfile:
        """Generate venture profile."""
        ...

    def read_nature(self, context):
        """Say what kind of venture a description is (see app.analysis.nature)."""
        ...
