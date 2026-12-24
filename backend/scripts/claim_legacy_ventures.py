"""Recover ventures created before accounts existed (operator tool, needs database access).

  python scripts/claim_legacy_ventures.py list
  python scripts/claim_legacy_ventures.py claim --email you@example.com --startup-id <id> [...]

`claim` shows what it will assign and asks you to retype the account email to confirm.
It never deletes data and never assigns a venture that already has an owner.
"""

import argparse
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.session import SessionLocal  # noqa: E402
from app.services import legacy_claim  # noqa: E402


def _show(rows) -> None:
    if not rows:
        print("No ventures without an owner.")
    for row in rows:
        print(
            f"{row.id}  {row.created_at:%Y-%m-%d}  analyses={row.analyses}  {row.name}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    claim = sub.add_parser("claim")
    claim.add_argument("--email", required=True)
    claim.add_argument("--startup-id", type=uuid.UUID, action="append", required=True)
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.command == "list":
            _show(legacy_claim.list_orphans(db))
            return 0
        pending = {o.id: o for o in legacy_claim.list_orphans(db)}
        print(f"Assign to {args.email}:")
        _show([pending[i] for i in args.startup_id if i in pending])
        if (
            input(f"Retype {args.email} to confirm: ").strip().lower()
            != args.email.lower()
        ):
            print("Not confirmed; nothing changed.")
            return 1
        try:
            done = legacy_claim.claim(db, args.email, args.startup_id)
        except ValueError as error:
            print(f"Refused: {error}")
            return 1
        print(f"Assigned {len(done)} venture(s).")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
