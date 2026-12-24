"""A founder's answers to the seven discovery questions, stored as codes and numbers.

Every answer is optional and "unsure" is a real answer: it means undecided, never "no" and
never zero. `app.analysis.discovery` says what the answers mean for the rest of the platform."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

VentureType = Literal[
    "physical_business",
    "physical_product",
    "digital_product",
    "service",
    "marketplace",
    "research",
]
Customer = Literal[
    "consumers",
    "businesses",
    "education",
    "government",
    "communities",
    "multiple",
    "other",
    "unsure",
]
Operating = Literal[
    "online",
    "premises",
    "mobile",
    "manufacturing",
    "hybrid",
    "partners",
    "other",
    "unsure",
]
Resource = Literal[
    "savings",
    "team",
    "equipment",
    "technology",
    "investors",
    "expertise",
    "other",
    "nothing",
    "unsure",
]
Priority = Literal[
    "find_idea",
    "understand_market",
    "evaluate_costs",
    "design",
    "build",
    "find_partners",
    "launch",
    "grow",
    "other",
    "unsure",
]
Goal = Literal[
    "side_business",
    "full_time",
    "scalable",
    "research_led",
    "impact",
    "multi_market",
    "explore",
    "other",
    "unsure",
]
# Answers that say "none of these" cannot stand beside another answer.
EXCLUSIVE = frozenset({"unsure", "nothing"})
Words = Annotated[str, Field(max_length=200)]
Amount = Annotated[float, Field(ge=0, le=1e13)]


class _Answers(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Place(_Answers):
    label: str = Field(min_length=2, max_length=200)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


class Budget(_Answers):
    """What the founder expects to spend on starting. It is a limit they gave, not proof that
    the money is available: only the resources question says that."""

    kind: Literal["none", "range", "amount", "flexible", "unsure"]
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    minimum: Amount | None = None
    maximum: Amount | None = None  # None on a range means "and above"

    @model_validator(mode="after")
    def _bounds_fit_the_kind(self) -> "Budget":
        if self.kind == "amount" and (
            self.minimum is None or self.minimum != self.maximum
        ):
            raise ValueError("an exact amount needs the same lower and upper bound")
        if self.kind == "range":
            if self.minimum is None:
                raise ValueError("a range needs a lower bound")
            if self.maximum is not None and self.maximum <= self.minimum:
                raise ValueError("a range must end above where it starts")
        if self.kind in ("none", "flexible", "unsure") and (
            self.minimum is not None or self.maximum is not None
        ):
            raise ValueError("this budget answer has no amounts")
        return self


class Discovery(_Answers):
    venture_type: VentureType | Literal["combination", "different", "unsure"] | None = (
        None
    )
    venture_types: list[VentureType] = Field(default_factory=list, max_length=6)
    venture_type_other: Words = ""
    # False when the description was put together from the answers, not written by the founder.
    has_idea: bool = True
    stage: (
        Literal[
            "exploring",
            "idea",
            "validating",
            "building",
            "launching",
            "operating",
            "expanding",
            "unsure",
        ]
        | None
    ) = None
    customers: list[Customer] = Field(default_factory=list, max_length=8)
    customers_other: Words = ""
    operating: list[Operating] = Field(default_factory=list, max_length=8)
    operating_other: Words = ""
    location_need: (
        Literal["in_mind", "comparing", "find", "flexible", "unsure"] | None
    ) = None
    locations: list[Place] = Field(default_factory=list, max_length=4)
    coverage: (
        Literal["local", "nationwide", "international", "specific", "unsure"] | None
    ) = None
    coverage_other: Words = ""
    budget: Budget | None = None
    resources: list[Resource] = Field(default_factory=list, max_length=9)
    resources_other: Words = ""
    priorities: list[Priority] = Field(default_factory=list, max_length=10)
    priorities_other: Words = ""
    goals: list[Goal] = Field(default_factory=list, max_length=9)
    goals_other: Words = ""

    @model_validator(mode="after")
    def _no_contradictions(self) -> "Discovery":
        for name in ("customers", "operating", "resources", "priorities", "goals"):
            chosen = getattr(self, name)
            if len(chosen) > 1 and EXCLUSIVE & set(chosen):
                raise ValueError(f"{name}: an undecided answer stands on its own")
            if len(set(chosen)) != len(chosen):
                raise ValueError(f"{name}: an answer is repeated")
        if "online" in self.operating and {"premises", "hybrid"} & set(self.operating):
            raise ValueError(
                "operating: entirely online leaves no premises; use hybrid"
            )
        if self.venture_types and self.venture_type != "combination":
            raise ValueError("venture_types: only a combination has several types")
        return self
