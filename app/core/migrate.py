"""Corre las migraciones de Alembic al arrancar la app.

Las bases creadas antes de usar Alembic (con create_all) ya tienen las tablas de la
revisión 0001 pero no la tabla alembic_version: en ese caso se marcan como 0001
("stamp") y después se aplican las migraciones nuevas.

Uso manual:  python -m app.core.migrate
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "0001"


def alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "app" / "migrations"))
    return cfg


def run_migrations(engine: Engine) -> None:
    cfg = alembic_config()
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        tables = set(inspect(connection).get_table_names())
        if "entries" in tables and "alembic_version" not in tables:
            logger.info("Base creada sin Alembic: se marca como revisión %s", BASELINE)
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, "head")


if __name__ == "__main__":
    from app.core.db import engine

    logging.basicConfig(level=logging.INFO)
    run_migrations(engine)
    print("Migraciones al día.")
