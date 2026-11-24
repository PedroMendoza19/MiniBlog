"""Asigna a un usuario las entries que quedaron sin autor (creadas antes de que existieran usuarios).

Uso:  python -m scripts.claim_entries <usuario>
"""

import sys

from sqlalchemy import select

from app import models  # noqa: F401
from app.api.v1.users.repository import get_by_username
from app.core.db import SessionLocal
from app.models import Entry


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m scripts.claim_entries <usuario>")
    with SessionLocal() as db:
        user = get_by_username(db, sys.argv[1])
        if user is None:
            sys.exit(f"No existe el usuario '{sys.argv[1]}'. Registrate primero en la app.")
        orphans = list(db.scalars(select(Entry).where(Entry.author_id.is_(None))))
        for entry in orphans:
            entry.author_id = user.id
        db.commit()
        print(f"{len(orphans)} entries asignadas a @{user.username}.")


if __name__ == "__main__":
    main()
