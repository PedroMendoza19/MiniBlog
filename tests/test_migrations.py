"""Las migraciones de Alembic, contra una base SQLite en un archivo temporal."""

from datetime import date

import pytest
from sqlalchemy import create_engine, inspect, text

from app.core.db import Base
from app.core.migrate import run_migrations


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'migrations.db'}")
    yield engine
    engine.dispose()


def _columns(engine, table):
    return {c["name"] for c in inspect(engine).get_columns(table)}


def test_fresh_database_gets_full_schema(engine):
    run_migrations(engine)
    tables = set(inspect(engine).get_table_names())
    assert {"users", "entries", "tags", "entry_tags", "alembic_version"} <= tables
    assert "author_id" in _columns(engine, "entries")
    run_migrations(engine)  # correrlas dos veces no rompe nada


def test_schema_matches_models(engine):
    """Lo que generan las migraciones coincide con los modelos (sin diferencias pendientes)."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    run_migrations(engine)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_legacy_database_is_stamped_and_upgraded(engine):
    """Una base creada con create_all antes de existir usuarios (como la de producción)."""
    # Esquema de la revisión 0001 sin la tabla alembic_version = lo que dejaba create_all.
    from alembic import command

    from app.core.migrate import alembic_config

    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001")
        conn.execute(text("DROP TABLE alembic_version"))
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO entries (title, slug, content, difficulty, learned_on, created_at, updated_at) "
            "VALUES ('Vieja', 'vieja', 'x', 'beginner', :d, :d, :d)"
        ), {"d": date.today()})

    run_migrations(engine)

    assert "users" in inspect(engine).get_table_names()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0002"
        row = conn.execute(text("SELECT title, author_id FROM entries")).one()
    assert row == ("Vieja", None)  # los datos se conservan, sin autor
