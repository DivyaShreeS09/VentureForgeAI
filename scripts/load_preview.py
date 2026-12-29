"""Put the fictional demonstration ventures into the review copy's empty database.

Only for the preview: it does nothing unless PREVIEW_SEED is set and there are no accounts."""

import base64
import gzip
import json
import os
from datetime import date, datetime
from pathlib import Path

import app.main  # noqa: F401 - registers every table
from app.database.session import Base, engine
from sqlalchemy import Uuid, func, insert, select


def value(column, raw):
    if isinstance(raw, dict) and set(raw) == {"$b64"}:
        return base64.b64decode(raw["$b64"])
    if isinstance(raw, str) and isinstance(column.type, Uuid):
        return column.type.python_type(raw)
    if isinstance(raw, str):
        try:
            kind = column.type.python_type
        except NotImplementedError:
            return raw
        if kind in (datetime, date):
            return kind.fromisoformat(raw)
    return raw


def main() -> None:
    tables = Base.metadata.tables
    with engine.begin() as db:
        if db.scalar(select(func.count()).select_from(tables["users"])):
            return print("Accounts exist; nothing loaded.")
        path = Path(__file__).with_name("preview_seed.json.gz")
        rows = json.loads(gzip.decompress(path.read_bytes()))
        for table in Base.metadata.sorted_tables:
            for row in rows.get(table.name, []):
                filled = {k: value(table.c[k], v) for k, v in row.items()}
                db.execute(insert(table).values(filled))
    print("Loaded", {name: len(r) for name, r in rows.items() if r})


if __name__ == "__main__" and os.environ.get("PREVIEW_SEED") == "1":
    main()
