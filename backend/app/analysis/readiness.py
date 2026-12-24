"""Technology readiness levels 1 to 9, judged from what the person ticked and the evidence
attached to each level.

The level descriptions paraphrase the widely used NASA and European Commission scale. The
result is arithmetic over the person's own statements: no model is involved, nobody has
verified it and it is not a certification."""

from typing import Annotated

from pydantic import BaseModel, Field, field_validator

# level -> (title, criteria, evidence that would usually support it)
LEVELS: dict[int, tuple[str, list[str], str]] = {
    1: (
        "Basic principles observed",
        [
            "The scientific or technical principle is described",
            "Prior work on the principle has been reviewed",
        ],
        "Publications, literature notes",
    ),
    2: (
        "Technology concept formulated",
        [
            "A practical application of the principle is defined",
            "The expected benefit and the main unknowns are written down",
        ],
        "Concept description, early analysis",
    ),
    3: (
        "Experimental proof of concept",
        [
            "The critical function has been shown to work in an experiment or calculation",
            "The result was compared with what the concept predicted",
        ],
        "Experiment record, measurements, calculations",
    ),
    4: (
        "Validated in a laboratory",
        [
            "The main components work together in a laboratory or bench set-up",
            "Performance was measured against stated targets",
        ],
        "Bench test report, photographs of the set-up",
    ),
    5: (
        "Validated in a relevant environment",
        [
            "The integrated components were tested in conditions close to real use",
            "Differences between test and real conditions are written down",
        ],
        "Test report that describes the conditions",
    ),
    6: (
        "Demonstrated in a relevant environment",
        [
            "A prototype close to the final form was demonstrated in conditions close to real use",
            "Known safety and regulatory requirements were identified",
        ],
        "Demonstration record, list of applicable requirements",
    ),
    7: (
        "Prototype demonstrated in real use",
        [
            "A near-final prototype was used in its real setting",
            "Feedback or faults from that use were recorded",
        ],
        "Pilot report, user feedback, fault log",
    ),
    8: (
        "Complete and qualified",
        [
            "The final product passed its own acceptance tests",
            "Required approvals or certificates were obtained, or shown not to apply",
        ],
        "Acceptance tests, certificates",
    ),
    9: (
        "Proven in normal operation",
        [
            "The product is in regular use by its intended users",
            "Performance in use is being recorded",
        ],
        "Usage or sales records, maintenance records",
    ),
}
NOTE = (
    "This is a self-assessment worked out from what you ticked and attached. It is not an "
    "official certification, and the evidence has not been checked by anyone."
)
Link = Annotated[str, Field(max_length=500, pattern=r"^https?://\S+$")]


class LevelClaim(BaseModel):
    met: list[bool] = Field(default_factory=list, max_length=5)
    note: str = Field(default="", max_length=1000)
    links: list[Link] = Field(default_factory=list, max_length=10)


class Readiness(BaseModel):
    technology: str = Field(default="", max_length=300)
    levels: dict[int, LevelClaim] = Field(default_factory=dict)

    @field_validator("levels")
    @classmethod
    def _known(cls, levels: dict[int, LevelClaim]) -> dict[int, LevelClaim]:
        if unknown := set(levels) - set(LEVELS):
            raise ValueError(f"there is no readiness level {min(unknown)}")
        return levels


def assess(doc: Readiness, files: dict[int, int]) -> dict:
    """`files` is how many evidence files are attached to each level. A level is supported
    when every criterion is ticked and something is attached to it; the result is the highest
    level reached without a gap below it."""
    rows = []
    for level, (title, criteria, helpful) in LEVELS.items():
        claim = doc.levels.get(level, LevelClaim())
        met = [i < len(claim.met) and claim.met[i] for i in range(len(criteria))]
        attached = files.get(level, 0) + len(claim.links)
        missing = [c for c, ok in zip(criteria, met) if not ok]
        if not attached:
            missing.append(f"Evidence attached to this level ({helpful.lower()})")
        rows.append(
            {
                "level": level,
                "title": title,
                "criteria": criteria,
                "met": met,
                "helpful_evidence": helpful,
                "files": files.get(level, 0),
                "claimed": all(met),
                "supported": not missing,
                "missing": missing,
            }
        )

    def reached(key: str) -> int:
        top = 0
        for row in rows:
            if not row[key]:
                break
            top = row["level"]
        return top

    supported, claimed = reached("supported"), reached("claimed")
    return {
        "supported_level": supported,
        "claimed_level": claimed,
        "next": rows[supported] if supported < len(rows) else None,
        "levels": rows,
        "note": NOTE,
    }
