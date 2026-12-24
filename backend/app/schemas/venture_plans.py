"""Request and response shapes for the saved finance and procurement documents."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.analysis.financial_model import FinanceInputs
from app.analysis.location_evidence import AccessibilityNeed, Signals
from app.analysis.procurement import Item
from app.geo import categories
from app.geo.client import PlaceQuery


class FinanceDocument(BaseModel):
    inputs: FinanceInputs = Field(default_factory=FinanceInputs)
    # Add the chosen procurement options to the costs when a procurement plan exists.
    include_procurement: bool = True


class ProcurementDocument(BaseModel):
    items: list[Item] = Field(default_factory=list, max_length=200)
    horizon_months: int = Field(default=12, ge=1, le=60)


class VersionInfo(BaseModel):
    version: int
    created_at: datetime
    summary: str


class PlanView(BaseModel):
    """A saved document, what it calculates to now, and its earlier versions."""

    saved: VersionInfo | None
    document: dict[str, Any]
    result: dict[str, Any]
    summary: str
    versions: list[VersionInfo] = Field(default_factory=list)


class AreaSpec(BaseModel):
    """One candidate area: coordinates, or a place to look up."""

    label: str = Field(min_length=1, max_length=120)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    query: PlaceQuery | None = None

    @model_validator(mode="after")
    def _located(self) -> "AreaSpec":
        has_point = self.lat is not None and self.lon is not None
        if (self.lat is None) != (self.lon is None):
            raise ValueError("give both latitude and longitude, or neither")
        if not has_point and (self.query is None or self.query.is_empty()):
            raise ValueError("give coordinates or a place to search for")
        return self


class Preferences(BaseModel):
    """What the person wants of an area. Reported beside the map evidence, never scored."""

    # A place that matters to them (home, a supplier) and how far from it they would go.
    travel_from: str = Field(default="", max_length=150)
    max_travel_km: float | None = Field(default=None, gt=0, le=500)
    # The longest acceptable distance to a mapped bus stop or station.
    max_transport_m: int | None = Field(default=None, ge=100, le=5000)
    accessibility: list[AccessibilityNeed] = Field(default_factory=list, max_length=3)


class LocationSearch(BaseModel):
    areas: list[AreaSpec] = Field(min_length=1, max_length=4)
    radius_m: int = Field(default=1500, ge=100, le=5000)
    signals: Signals
    # How much each kind of place counts in the comparison; negative means fewer is better.
    weights: dict[str, float] = Field(default_factory=dict)
    preferences: Preferences = Field(default_factory=Preferences)
    # Competitor prices or remarks the person typed in, by place id ("node/123").
    competitor_notes: dict[str, str] = Field(default_factory=dict)

    @field_validator("weights")
    @classmethod
    def _weights(cls, weights: dict[str, float]) -> dict[str, float]:
        for role, value in weights.items():
            if role not in categories.ROLES:
                raise ValueError(f"unknown role '{role}'")
            if not -3 <= value <= 3:
                raise ValueError("weights must be between -3 and 3")
        return weights

    @field_validator("competitor_notes")
    @classmethod
    def _notes(cls, notes: dict[str, str]) -> dict[str, str]:
        if len(notes) > 200:
            raise ValueError("too many notes")
        for key, text in notes.items():
            if (
                not key.startswith(("node/", "way/", "relation/", "overture/"))
                or len(key) > 60
            ):
                raise ValueError(f"'{key}' is not a map place id")
            if len(text) > 200:
                raise ValueError("a note is limited to 200 characters")
        return notes

    @model_validator(mode="after")
    def _has_signals(self) -> "LocationSearch":
        if not self.signals.all_categories():
            raise ValueError("choose at least one kind of place to look for")
        return self
