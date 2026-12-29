"""Ways to improve a venture and things its founder should learn, written by the model from
the venture's own description and records. Kept as suggestions, never as findings."""

import uuid

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.assistant import orchestrator
from app.assistant.llm import ChatModel, ModelUnavailable
from app.models.startup import Startup
from app.services import documents

KIND = "ideas"


class Improvement(BaseModel):
    idea: str = Field(min_length=10, max_length=300)
    why: str = Field(min_length=10, max_length=300)
    test: str = Field(min_length=10, max_length=300)


class Lesson(BaseModel):
    topic: str = Field(min_length=3, max_length=150)
    why: str = Field(min_length=10, max_length=300)
    how: str = Field(min_length=10, max_length=300)


class Ideas(BaseModel):
    improvements: list[Improvement] = Field(min_length=1, max_length=3)
    to_learn: list[Lesson] = Field(min_length=1, max_length=3)


_ASK = (
    "You advise a first-time founder in India. From the venture below, give up to three "
    "improvements to its offer or the way it works, and up to three things this founder "
    "needs to learn to run it.\n"
    "Each must be about this venture: name its own product, customers, place or records. "
    "Advice that would fit any business is not allowed.\n"
    "For an improvement: idea, why it could matter here, and test, a small check with real "
    "people before spending much. For a lesson: topic, why it matters here, and how to "
    "learn it cheaply.\n"
    "Plain short sentences. No prices, percentages, statistics, names of companies or web "
    "addresses that are not in the text below. Nothing is proven: do not say it is."
)


async def write(
    db: Session, startup: Startup, model: ChatModel, records: str, user_id: uuid.UUID
) -> None:
    about = f"Venture: {startup.name}\n{startup.description}\n\nRecords:\n{records}"
    raw = await model.complete_json(
        [{"role": "system", "content": _ASK}, {"role": "user", "content": about}],
        Ideas.model_json_schema(),
    )
    try:
        ideas = Ideas.model_validate_json(raw)
    except ValidationError as error:
        raise ModelUnavailable("The ideas could not be read. Try again.") from error
    supplied = orchestrator.supplied_numbers([about])

    def backed(item: BaseModel) -> bool:
        text = " ".join(item.model_dump().values())
        return not orchestrator.untraced_figures(text, supplied)

    data = {
        "improvements": [x.model_dump() for x in ideas.improvements if backed(x)],
        "to_learn": [x.model_dump() for x in ideas.to_learn if backed(x)],
    }
    documents.save(db, startup.id, KIND, data, "Ideas suggested", user_id)


def current(db: Session, startup_id: uuid.UUID) -> dict:
    saved = documents.current(db, startup_id, KIND)
    return saved.data if saved else {"improvements": [], "to_learn": []}
