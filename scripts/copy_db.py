"""Copia todos los datos (usuarios, entries, tags) de una base a otra.

Sirve para mudarse de servidor, por ejemplo de Neon al Postgres de la instancia de AWS.
No depende de la versión de Postgres de cada lado (a diferencia de pg_dump/pg_restore).

Uso:  SOURCE_DATABASE_URL=postgresql://...origen...  python -m scripts.copy_db
      (el destino es DATABASE_URL, la base que usa la app; se le aplican las migraciones antes)

Si el destino ya tiene datos, no hace nada; con --force los borra y copia de nuevo.
"""

import os
import sys

from sqlalchemy import create_engine, func, inspect, select, text

from app import models  # noqa: F401  (registra todas las tablas en Base.metadata)
from app.core.config import Settings
from app.core.db import Base, engine as target
from app.core.migrate import run_migrations


def _url_hint(url: str) -> str:
    # Muestra solo host/base, nunca usuario ni contraseña.
    return url.rsplit("@", 1)[-1].split("?", 1)[0]


def main() -> None:
    source_url = os.environ.get("SOURCE_DATABASE_URL")
    if not source_url:
        sys.exit("Falta SOURCE_DATABASE_URL (la base de donde se copian los datos).")
    source = create_engine(Settings(database_url=source_url).database_url)
    if _url_hint(str(source.url)) == _url_hint(str(target.url)):
        sys.exit("El origen y el destino son la misma base.")

    print(f"Origen:  {_url_hint(str(source.url))}")
    print(f"Destino: {_url_hint(str(target.url))}")

    run_migrations(target)
    tables = Base.metadata.sorted_tables  # padres antes que hijos (users, tags -> entries -> entry_tags)

    with target.begin() as dst:
        if any(dst.scalar(select(func.count()).select_from(t)) for t in tables):
            if "--force" not in sys.argv:
                sys.exit("El destino ya tiene datos. Usá --force para borrarlos y copiar de nuevo.")
            for table in reversed(tables):
                dst.execute(table.delete())

        with source.connect() as src:
            for table in tables:
                rows = [dict(r) for r in src.execute(select(table)).mappings()]
                if rows:
                    dst.execute(table.insert(), rows)
                print(f"  {table.name}: {len(rows)}")

        # En Postgres, los ids autoincrementales tienen que seguir después del último copiado.
        if dst.dialect.name == "postgresql":
            for table in tables:
                if "id" in table.c and inspect(dst).has_table(table.name):
                    dst.execute(text(
                        f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {table.name}), 1), "
                        f"(SELECT MAX(id) FROM {table.name}) IS NOT NULL)"
                    ))
    print("Listo.")


if __name__ == "__main__":
    main()
