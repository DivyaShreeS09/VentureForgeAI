"""Response cache."""

from __future__ import annotations

from collections import OrderedDict

_MAX_ENTRIES = 128
_cache: OrderedDict[tuple[str, str], object] = OrderedDict()


def _cache_key(method_name: str, context) -> tuple[str, str] | None:
    try:
        return (method_name, context.model_dump_json())
    except AttributeError:
        return None


def get_cached(method_name: str, context):
    key = _cache_key(method_name, context)
    if key is None or key not in _cache:
        return None, False
    _cache.move_to_end(key)
    return _cache[key], True


def store(method_name: str, context, result) -> None:
    key = _cache_key(method_name, context)
    if key is None:
        return
    _cache[key] = result
    _cache.move_to_end(key)
    while len(_cache) > _MAX_ENTRIES:
        _cache.popitem(last=False)


def clear() -> None:
    """Test-only: reset cache state between test cases."""
    _cache.clear()


_CACHED_METHOD_NAMES = (
    "generate_narrative",
    "review_positioning",
    "suggest_competitor_possibilities",
    "generate_mentor_advice",
    "generate_idea_expansion",
    "generate_strategic_opportunity",
    "generate_venture_profile",
    "read_nature",
)


class CachedProvider:
    """Cachedprovider."""

    def __init__(self, inner) -> None:
        self._inner = inner

    def _cached_call(self, method_name: str, context, *args):
        cached, hit = get_cached(method_name, context)
        if hit:
            return cached
        result = getattr(self._inner, method_name)(context, *args)
        store(method_name, context, result)
        return result

    def generate_narrative(self, context):
        return self._cached_call("generate_narrative", context)

    def review_positioning(self, context):
        return self._cached_call("review_positioning", context)

    def suggest_competitor_possibilities(self, context):
        return self._cached_call("suggest_competitor_possibilities", context)

    def generate_mentor_advice(self, context):
        return self._cached_call("generate_mentor_advice", context)

    def generate_idea_expansion(self, context):
        return self._cached_call("generate_idea_expansion", context)

    def generate_strategic_opportunity(self, context):
        return self._cached_call("generate_strategic_opportunity", context)

    def generate_venture_profile(self, context):
        return self._cached_call("generate_venture_profile", context)

    def read_nature(self, context):
        return self._cached_call("read_nature", context)

    def generate_unified_strategic_intelligence(
        self, mentor_context, idea_expansion_context, strategic_opportunity_context
    ):
        # Not run through the single-context cache above (that cache is keyed on exactly one
        # context object) — this call is itself the call-count optimization (see
        # app.analysis.ai_orchestration), so there is no intra-run repetition left to eliminate here.
        return self._inner.generate_unified_strategic_intelligence(
            mentor_context, idea_expansion_context, strategic_opportunity_context
        )
