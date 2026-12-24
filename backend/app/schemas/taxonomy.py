"""Response contract for `GET /api/v1/taxonomy` (production-hardening phase)."""

from __future__ import annotations

from pydantic import BaseModel


class TaxonomyDomain(BaseModel):
    """Taxonomydomain."""

    id: str
    label: str
    description: str
    deployment_sectors: list[str]


class TaxonomyResponse(BaseModel):
    taxonomy_version: str
    domains: list[TaxonomyDomain]
    # Every domain is a valid secondary-domain choice too; exposed as its own field so a future
    # taxonomy revision could restrict secondary-eligible domains to a subset without breaking this
    # response shape.
    allowed_secondary_domains: list[str]
