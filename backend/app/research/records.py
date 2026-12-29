"""What a publication search returns, whichever service answered."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.research.relevance import SetAside


class Publication(BaseModel):
    # Empty for records that did not come from OpenAlex.
    openalex_id: str = ""
    title: str
    year: int | None = None
    date: str | None = None
    doi: str | None = None
    authors: list[str] = Field(default_factory=list)
    venue: str = ""
    kind: str  # how it was published, in plain words
    peer_review_note: str
    cited_by: int = 0
    open_access_url: str = ""
    url: str = ""
    # The search words its title contains, so a loose match can be seen for what it is.
    mentions: list[str] = Field(default_factory=list)


class PublicationSearch(BaseModel):
    query: str
    publications: list[Publication]
    set_aside: list[SetAside] = Field(default_factory=list)
    total_matches: int
    retrieved_at: datetime
    from_cache: bool = False
    stale: bool = False
    source: str = "OpenAlex"
    license_note: str = "Bibliographic data from OpenAlex (CC0)."
    limitations: str = (
        "A search returns what OpenAlex indexes, ranked by text match; it is not a "
        "systematic review. Citation counts show attention, not quality. This does not "
        "assess whether work is correct, novel, patentable or legally free to use."
    )
