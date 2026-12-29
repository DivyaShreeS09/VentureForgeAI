"""Publication metadata from Crossref, the second source when OpenAlex cannot answer.

Only the search words are sent; no key and no contact address. Crossref holds what publishers
registered: it has no abstracts here, and retractions are not checked."""

from datetime import datetime, timedelta

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.research import relevance
from app.research.records import Publication, PublicationSearch
from app.services import source_cache
from app.services.source_cache import SourceError

_KINDS = {
    "journal-article": (
        "journal publication",
        "Published in a journal; whether and how it was peer reviewed is not checked here.",
    ),
    "proceedings-article": ("conference paper", "Review standards vary by conference."),
    "posted-content": (
        "preprint or repository copy",
        "Not peer reviewed unless a journal version is cited separately.",
    ),
    "book": ("book", "Review standards vary."),
    "book-chapter": ("book chapter", "Review standards vary."),
    "report": ("report", "Review standards vary."),
    "dissertation": ("dissertation", "Review standards vary."),
}
_UNKNOWN = ("other or unclassified", "Publication status could not be determined.")
LICENSE_NOTE = "Bibliographic metadata from Crossref."
LIMITATIONS = (
    "OpenAlex could not answer, so these come from Crossref. A text match is not a "
    "systematic review, retractions are not checked, citation counts show attention rather "
    "than quality, and nothing here assesses correctness, novelty or patentability."
)


def _first(value) -> str:
    return str(value[0]) if isinstance(value, list) and value else ""


def _parse(items: list[dict]) -> list[Publication]:
    found = []
    for item in items:
        title, doi = _first(item.get("title")), item.get("DOI")
        if not title or not doi:
            continue
        kind, note = _KINDS.get(item.get("type"), _UNKNOWN)
        parts = ((item.get("issued") or {}).get("date-parts") or [[]])[0]
        year = parts[0] if parts and isinstance(parts[0], int) else None
        link = f"https://doi.org/{doi}"
        found.append(
            Publication(
                title=title[:300],
                year=year,
                date="-".join(f"{p:02d}" for p in parts) if year else None,
                doi=link,
                authors=[
                    " ".join(n for n in (a.get("given"), a.get("family")) if n)
                    for a in (item.get("author") or [])[:5]
                    if a.get("family")
                ],
                venue=_first(item.get("container-title")),
                kind=kind,
                peer_review_note=note,
                cited_by=int(item.get("is-referenced-by-count") or 0),
                url=link,
            )
        )
    return found


def _fetch(params: dict) -> dict:
    source_cache.wait_turn("crossref", settings.research_interval_seconds)
    try:
        with source_cache.new_http() as http:
            response = http.get(settings.crossref_url, params=params)
    except httpx.HTTPError as exc:
        raise SourceError("offline", "Crossref could not be reached.") from exc
    if response.status_code != 200:
        kind = "rate_limited" if response.status_code == 429 else "provider_error"
        raise SourceError(kind, f"Crossref answered {response.status_code}.")
    try:
        message = response.json()["message"]
        items, total = message["items"], message.get("total-results")
    except (ValueError, KeyError, TypeError) as exc:
        raise SourceError(
            "provider_error", "Crossref sent an unexpected answer."
        ) from exc
    return {"items": items, "total": total}


def search(
    db: Session, words: str, from_year: int | None, limit: int, about: str = ""
) -> PublicationSearch:
    params = {
        "query.bibliographic": words,
        "rows": str(relevance.POOL),
        "select": "DOI,title,author,issued,container-title,type,is-referenced-by-count",
    }
    if from_year:
        params["filter"] = f"from-pub-date:{int(from_year)}-01-01"
    key = source_cache.cache_key("crossref", params)
    entry, fresh = source_cache.load(db, key)

    def result(data: dict, when: datetime, **flags) -> PublicationSearch:
        shown, aside = relevance.sift(words, about, _parse(data["items"]), limit)
        return PublicationSearch(
            query=words,
            publications=shown,
            set_aside=aside,
            total_matches=int(data.get("total") or 0),
            retrieved_at=when,
            source="Crossref",
            license_note=LICENSE_NOTE,
            limitations=LIMITATIONS,
            **flags,
        )

    if entry and fresh:
        return result(entry.payload, entry.fetched_at, from_cache=True)
    with source_cache.guarded("crossref", "Crossref"):
        data = _fetch(params)
    ttl = timedelta(hours=settings.research_ttl_hours)
    return result(data, source_cache.save(db, key, "crossref", data, ttl))
