"""Local Ollama inference with JSON validation, bounded retries and optional model fallback."""

from __future__ import annotations

import json
import logging
import time

import httpx
from pydantic import ValidationError

from app.ai.base import LLMUnavailable
from app.ai.guardrails import (
    build_competitor_possibilities_prompt,
    build_idea_expansion_prompt,
    build_mentor_prompt,
    build_nature_prompt,
    build_ollama_founder_reasoning_prompt,
    build_positioning_prompt,
    build_prompt,
    build_strategic_opportunity_prompt,
    build_venture_profile_prompt,
    build_venture_profile_repair_prompt,
)
from app.ai.schemas import (
    CompetitorPossibilitiesContext,
    GeneratedCompetitorPossibilities,
    GeneratedIdeaExpansion,
    GeneratedMentorAdvice,
    GeneratedMentorAdviceItem,
    GeneratedPositioningRecommendation,
    GeneratedStrategicOpportunity,
    GeneratedUnifiedStrategicIntelligence,
    GeneratedVentureProfile,
    IdeaExpansionContext,
    IdeaText,
    MentorAdviceCategory,
    MentorAdviceDomain,
    MentorContext,
    NarrativeContext,
    NarrativeEnhancement,
    OllamaFounderReasoning,
    PositioningReviewContext,
    StrategicOpportunityContext,
    VentureProfileContext,
    VentureReading,
)

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 150.0

UNIFIED_REQUEST_TIMEOUT_SECONDS = REQUEST_TIMEOUT_SECONDS

# Deterministic, closed mapping from each flat OllamaFounderReasoning field to the
# domain/category tag app.ai.schemas.local modelMentorAdviceItem requires — the small model is never
# asked to produce these enums itself (see build_ollama_founder_reasoning_prompt's plain-sentence
# contract); the backend assigns them after generation, exactly as Step 2 of the Ollama Capability
# Hardening mission requires. Order here is also the order advice items are returned in.
_FOUNDER_REASONING_FIELD_TAGS: tuple[
    tuple[str, "MentorAdviceDomain", "MentorAdviceCategory"], ...
] = (
    (
        "opportunity",
        MentorAdviceDomain.FEATURE_IDEA,
        MentorAdviceCategory.AI_RECOMMENDATION,
    ),
    (
        "main_concern",
        MentorAdviceDomain.RISK_MITIGATION,
        MentorAdviceCategory.INFERENCE,
    ),
    (
        "first_experiment",
        MentorAdviceDomain.PILOT_STRATEGY,
        MentorAdviceCategory.EXPERIMENT_SUGGESTION,
    ),
    (
        "money_move",
        MentorAdviceDomain.EXECUTION_ADVICE,
        MentorAdviceCategory.AI_RECOMMENDATION,
    ),
    (
        "highest_upside_move",
        MentorAdviceDomain.GROWTH_EXPERIMENT,
        MentorAdviceCategory.AI_RECOMMENDATION,
    ),
    (
        "what_would_change_my_mind",
        MentorAdviceDomain.RISK_MITIGATION,
        MentorAdviceCategory.MARKET_ASSUMPTION,
    ),
)


def _map_founder_reasoning_to_unified_intelligence(
    reasoning: "OllamaFounderReasoning",
) -> "GeneratedUnifiedStrategicIntelligence":
    """Map founder reasoning to unified intelligence."""
    items = [
        GeneratedMentorAdviceItem(domain=domain, category=category, text=text)
        for field_name, domain, category in _FOUNDER_REASONING_FIELD_TAGS
        if (text := getattr(reasoning, field_name))
    ]
    return GeneratedUnifiedStrategicIntelligence(
        mentor_advice=GeneratedMentorAdvice(advice=items)
    )


_OOM_MEMORY_TTL_SECONDS = 60.0

_OOM_ERROR_MARKERS = (
    "cpu_repack",
    "unable to allocate",
    "out of memory",
    "out-of-memory",
)


def _looks_like_memory_exhaustion(text: str) -> bool:
    lowered = (text or "").lower()
    return any(marker in lowered for marker in _OOM_ERROR_MARKERS)


class OllamaProvider:
    def __init__(
        self,
        base_url: str,
        model: str,
        fallback_model: str = "",
        context_size: int = 8192,
        request_timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        if not base_url:
            raise ValueError("OllamaProvider requires a non-empty base_url")
        if not model:
            raise ValueError("OllamaProvider requires a non-empty model")
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._context_size = context_size
        self._request_timeout = request_timeout
        self._fallback_model = fallback_model or ""
        # Instance-scoped (not module-global): app.ai.factory.get_llm_provider is @lru_cache'd, so
        # in production there is exactly one long-lived OllamaProvider instance per process — this
        # state naturally persists across analyses within that TTL, which is the intended effect.
        self._primary_known_unavailable_until: float = 0.0

    def is_healthy(self) -> bool:
        """Is the Ollama server reachable AND does it actually have the configured model pulled?
        Used by app.api.v1.system_status and by the factory's own availability check — never
        called on the hot request path (a real generate() call already fails safely on its own if
        the server or model disappears mid-run)."""
        try:
            response = httpx.get(f"{self._base_url}/api/tags", timeout=5.0)
            response.raise_for_status()
        except httpx.HTTPError:
            return False
        try:
            available_models = {
                m.get("name") for m in response.json().get("models", [])
            }
        except (ValueError, AttributeError):
            return False
        # Ollama's /api/tags returns names with a ":tag" suffix (e.g. "llama3.2:3b") — match
        # either the exact configured name or its bare model-family prefix, since a user who ran
        # `ollama pull llama3.2` without a tag still has a usable model for `OLLAMA_MODEL=llama3.2`.
        return any(
            name == self._model or name.startswith(f"{self._model}:")
            for name in available_models
            if name
        )

    def _post_once(
        self,
        url: str,
        prompt: str,
        model: str,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> httpx.Response:
        response = httpx.post(
            url,
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "think": False,
                "options": {"temperature": 0.3, "num_ctx": self._context_size},
            },
            timeout=self._request_timeout
            if timeout == REQUEST_TIMEOUT_SECONDS
            else timeout,
        )
        response.raise_for_status()
        return response

    def _call_one_model(
        self, prompt: str, model: str, timeout: float
    ) -> tuple[dict | None, bool]:
        """Attempts exactly one model, with the existing retry-once-on-5xx/connect-error pattern.
        Returns `(parsed_json, is_memory_exhaustion)` — `parsed_json` is None on any failure,
        `is_memory_exhaustion` tells the caller whether it's worth trying a different (smaller)
        model rather than giving up entirely."""
        url = f"{self._base_url}/api/generate"
        try:
            response = self._post_once(url, prompt, model, timeout=timeout)
        except httpx.TimeoutException:
            return None, False
        except (httpx.HTTPStatusError, httpx.ConnectError) as exc:
            body = exc.response.text if isinstance(exc, httpx.HTTPStatusError) else ""
            logger.warning(
                "Ollama request failed (%s) for model %s, retrying once after a short pause: %s",
                type(exc).__name__,
                model,
                exc,
            )
            time.sleep(3.0)
            try:
                response = self._post_once(url, prompt, model, timeout=timeout)
            except httpx.TimeoutException:
                return None, False
            except httpx.HTTPStatusError as retry_exc:
                return None, _looks_like_memory_exhaustion(
                    body
                ) or _looks_like_memory_exhaustion(retry_exc.response.text)
            except httpx.HTTPError:
                return None, _looks_like_memory_exhaustion(body)
        except httpx.HTTPError:
            return None, False

        try:
            text = response.json()["response"]
        except (KeyError, TypeError, json.JSONDecodeError):
            return None, False
        try:
            return json.loads(text), False
        except json.JSONDecodeError:
            return None, False

    def _call(self, prompt: str, timeout: float = REQUEST_TIMEOUT_SECONDS) -> dict:
        """Call."""
        primary_failed = time.time() < self._primary_known_unavailable_until

        if not primary_failed:
            payload, was_memory_exhaustion = self._call_one_model(
                prompt, self._model, timeout
            )
            if payload is not None:
                return payload
            primary_failed = True
            if was_memory_exhaustion:
                self._primary_known_unavailable_until = (
                    time.time() + _OOM_MEMORY_TTL_SECONDS
                )
                logger.warning(
                    "Ollama model %s failed due to memory exhaustion — treating it as unavailable for the next %.0fs",
                    self._model,
                    _OOM_MEMORY_TTL_SECONDS,
                )

        if not self._fallback_model:
            raise LLMUnavailable(f"Ollama request to {self._model} failed")

        logger.info(
            "Trying configured fallback model %s after %s was unavailable",
            self._fallback_model,
            self._model,
        )
        payload, _ = self._call_one_model(prompt, self._fallback_model, timeout)
        if payload is None:
            raise LLMUnavailable(
                f"Both {self._model} and fallback model {self._fallback_model} failed"
            )
        return payload

    def _generate_validated(self, prompt: str, schema):
        payload = self._call(prompt)
        try:
            return schema.model_validate(payload)
        except ValidationError as exc:
            raise LLMUnavailable(
                f"Ollama response failed {schema.__name__} validation"
            ) from exc

    def generate_narrative(self, context: NarrativeContext) -> NarrativeEnhancement:
        return self._generate_validated(build_prompt(context), NarrativeEnhancement)

    def review_positioning(
        self, context: PositioningReviewContext
    ) -> GeneratedPositioningRecommendation:
        return self._generate_validated(
            build_positioning_prompt(context), GeneratedPositioningRecommendation
        )

    def suggest_competitor_possibilities(
        self, context: CompetitorPossibilitiesContext
    ) -> GeneratedCompetitorPossibilities:
        return self._generate_validated(
            build_competitor_possibilities_prompt(context),
            GeneratedCompetitorPossibilities,
        )

    def generate_mentor_advice(self, context: MentorContext) -> GeneratedMentorAdvice:
        return self._generate_validated(
            build_mentor_prompt(context), GeneratedMentorAdvice
        )

    def generate_idea_expansion(
        self, context: IdeaExpansionContext
    ) -> GeneratedIdeaExpansion:
        return self._generate_validated(
            build_idea_expansion_prompt(context), GeneratedIdeaExpansion
        )

    def generate_strategic_opportunity(
        self, context: StrategicOpportunityContext
    ) -> GeneratedStrategicOpportunity:
        return self._generate_validated(
            build_strategic_opportunity_prompt(context), GeneratedStrategicOpportunity
        )

    def generate_unified_strategic_intelligence(
        self,
        mentor_context: MentorContext,
        idea_expansion_context: IdeaExpansionContext,
        strategic_opportunity_context: StrategicOpportunityContext,
    ) -> GeneratedUnifiedStrategicIntelligence:
        """Generate unified strategic intelligence."""
        payload = self._call(
            build_ollama_founder_reasoning_prompt(mentor_context),
            timeout=UNIFIED_REQUEST_TIMEOUT_SECONDS,
        )
        try:
            reasoning = OllamaFounderReasoning.model_validate(payload)
        except ValidationError as exc:
            raise LLMUnavailable(
                f"Ollama founder-reasoning response failed schema validation: {exc}"
            ) from exc
        return _map_founder_reasoning_to_unified_intelligence(reasoning)

    def generate_venture_profile(
        self, context: VentureProfileContext
    ) -> GeneratedVentureProfile:
        """Same flat, bounded-string contract Generated answers (GeneratedVentureProfile has no nested
        enums or multi-level lists, unlike GeneratedUnifiedStrategicIntelligence) — confirmed
        appropriate for a small local model without needing a separate stripped-down schema the way
        OllamaFounderReasoning was needed for the richer 3-section unified call. One repair attempt
        on validation failure, same as Generated."""
        payload = self._call(build_venture_profile_prompt(context))
        try:
            return GeneratedVentureProfile.model_validate(payload)
        except ValidationError as exc:
            logger.info(
                "Ollama venture profile failed validation, retrying once with a repair prompt: %s",
                exc,
            )
            repaired_payload = self._call(
                build_venture_profile_repair_prompt(context, str(exc))
            )
            try:
                return GeneratedVentureProfile.model_validate(repaired_payload)
            except ValidationError as retry_exc:
                raise LLMUnavailable(
                    f"Ollama venture profile failed schema validation twice: {retry_exc}"
                ) from retry_exc

    def read_nature(self, context: IdeaText) -> VentureReading:
        return self._generate_validated(build_nature_prompt(context), VentureReading)
