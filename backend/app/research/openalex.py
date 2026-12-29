"""Publication search through OpenAlex (open scholarly metadata, CC0).

Only the search words are sent. Each result keeps its identifiers (DOI, OpenAlex id), its
publication date and what kind of publication it is, so a preprint is never presented as a
peer-reviewed paper. OpenAlex describes what exists and how often it is cited; it does not say
whether a finding is true or whether something can be patented or sold.
"""

from datetime import datetime, timedelta

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.research import crossref, relevance
from app.research.records import Publication, PublicationSearch
from app.services import source_cache
from app.services.source_cache import SourceError

_SELECT = (
    "id,doi,title,publication_year,publication_date,type,cited_by_count,"
    "primary_location,authorships,is_retracted"
)


def classify(work: dict) -> tuple[str, str]:
    """How a work was published, and what that does and does not tell you."""
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    source_type = source.get("type")
    version = location.get("version")
    if work.get("type") == "preprint" or (
        source_type == "repository" and version == "submittedVersion"
    ):
        return (
            "preprint or repository copy",
            "Not peer reviewed unless a journal version is cited separately.",
        )
    if source_type == "journal":
        return (
            "journal publication",
            "Published in a journal; whether and how it was peer reviewed is not "
            "checked here.",
        )
    if source_type == "conference":
        return "conference paper", "Review standards vary by conference."
    if work.get("type") in ("book", "book-chapter", "dissertation", "report"):
        return work["type"].replace("-", " "), "Review standards vary."
    return "other or unclassified", "Publication status could not be determined."


def _parse(rows: list[dict]) -> list[Publication]:
    found = []
    for work in rows:
        if work.get("is_retracted") or not work.get("title"):
            continue
        kind, note = classify(work)
        location = work.get("primary_location") or {}
        found.append(
            Publication(
                openalex_id=str(work.get("id", "")),
                title=str(work["title"])[:300],
                year=work.get("publication_year"),
                date=work.get("publication_date"),
                doi=work.get("doi"),
                authors=[
                    str((a.get("author") or {}).get("display_name", ""))
                    for a in (work.get("authorships") or [])[:5]
                    if (a.get("author") or {}).get("display_name")
                ],
                venue=str((location.get("source") or {}).get("display_name") or ""),
                kind=kind,
                peer_review_note=note,
                cited_by=int(work.get("cited_by_count") or 0),
                open_access_url=str(location.get("landing_page_url") or ""),
                url=str(work.get("id", "")),
            )
        )
    return found


def _fetch(params: dict) -> dict:
    if not settings.research_enabled:
        raise SourceError("disabled", "Publication search is switched off here.")
    source_cache.wait_turn("openalex", settings.research_interval_seconds)
    request = dict(params)
    if settings.openalex_api_key:
        request["api_key"] = settings.openalex_api_key
    try:
        with source_cache.new_http() as http:
            response = http.get(settings.openalex_url, params=request)
    except httpx.HTTPError as exc:
        raise SourceError(
            "offline",
            "Publication search could not be reached. Saved searches still work.",
        ) from exc
    if response.status_code in (402, 429):
        raise SourceError(
            "quota",
            "The free daily allowance for publication search is used up for now. "
            "Try again later, or set OPENALEX_API_KEY (a free key from openalex.org).",
        )
    if response.status_code != 200:
        raise SourceError(
            "provider_error",
            f"Publication search answered with an error ({response.status_code}).",
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise SourceError(
            "provider_error", "Publication search sent an unreadable answer."
        ) from exc
    if not isinstance(data.get("results"), list):
        raise SourceError(
            "provider_error", "Publication search sent an unexpected answer."
        )
    return data


def search(
    db: Session,
    query: str,
    from_year: int | None = None,
    limit: int = 5,
    about: str = "",
) -> PublicationSearch:
    """`about` is what the venture is. It stays here and only decides which results fit."""
    limit = max(1, min(limit, 10))
    words = " ".join(query.split())[:200]
    if len(words) < 3:
        raise SourceError("bad_request", "Enter a few words to search for.")
    filters = ["is_retracted:false"]
    if from_year:
        filters.append(f"from_publication_date:{int(from_year)}-01-01")
    params = {
        "search": words,
        "filter": ",".join(filters),
        "per-page": str(relevance.POOL),
        "select": _SELECT,
    }
    key = source_cache.cache_key("openalex", params)

    def result(data: dict, when: datetime, **flags) -> PublicationSearch:
        shown, aside = relevance.sift(words, about, _parse(data["results"]), limit)
        return PublicationSearch(
            query=words,
            publications=shown,
            set_aside=aside,
            total_matches=int((data.get("meta") or {}).get("count") or 0),
            retrieved_at=when,
            **flags,
        )

    with source_cache.single_flight(key):
        entry, fresh = source_cache.load(db, key)
        if entry and fresh:
            return result(entry.payload, entry.fetched_at, from_cache=True)
        try:
            with source_cache.guarded("openalex", "OpenAlex"):
                data = _fetch(params)
        except SourceError as exc:
            if exc.kind in ("bad_request", "disabled"):
                raise
            if entry:
                return result(
                    entry.payload, entry.fetched_at, from_cache=True, stale=True
                )
            try:
                return crossref.search(db, words, from_year, limit, about)
            except SourceError:
                raise exc from None  # report the first choice's reason
        keep = {
            "meta": {"count": (data.get("meta") or {}).get("count")},
            "results": data["results"],
        }
        when = source_cache.save(
            db, key, "openalex", keep, timedelta(hours=settings.research_ttl_hours)
        )
    return result(keep, when)


def describe(found: PublicationSearch) -> str:
    """A plain-text reading of a search for the assistant: each work with how it was
    published, so the model cannot blur a preprint into a peer-reviewed paper."""
    if not found.publications:
        return (
            f"No publications matched '{found.query}' in {found.source}. That does not show "
            "the topic has no research; try different words."
        )
    lines = [
        f"{found.total_matches:,} {found.source} records match '{found.query}'; the top "
        f"{len(found.publications)}:"
    ]
    for i, p in enumerate(found.publications, 1):
        who = ", ".join(p.authors[:3]) + (" et al." if len(p.authors) > 3 else "")
        lines.append(
            f"{i}. {p.title} ({p.year or 'n.d.'}; {who or 'authors not listed'}; "
            f"{p.venue or 'venue not listed'}; {p.kind}; cited {p.cited_by} times; "
            f"{p.doi or p.url})"
        )
    if found.set_aside:
        lines.append(
            f"{len(found.set_aside)} more were left out as being on another subject."
        )
    lines.append(
        f"Retrieved {found.retrieved_at:%Y-%m-%d}"
        + (" (a saved copy; the service could not be reached)" if found.stale else "")
        + f". {found.license_note} {found.limitations}"
    )
    return "\n".join(lines)
