import os
import tempfile

# Antes de importar la app: el engine "real" no toca devlog.db y no se corren migraciones
# al arrancar (los tests crean el esquema con create_all; las migraciones tienen su test).
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.gettempdir()}/devlog_test_unused.db"
os.environ["SECRET_KEY"] = "test-secret-key-que-no-se-usa-en-produccion"
os.environ["RUN_MIGRATIONS"] = "false"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.db import Base, get_db
from app.main import app

# Por defecto SQLite en memoria. Para probar contra Postgres:
#   TEST_DATABASE_URL=postgresql://user@localhost:5432/devlog_test pytest
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
PASSWORD = "contraseña-segura"


def _make_engine():
    if TEST_DATABASE_URL:
        return create_engine(Settings(database_url=TEST_DATABASE_URL).database_url)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


@pytest.fixture
def db_session():
    engine = _make_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def new_client(db_session):
    """Fábrica de clientes: cada uno tiene sus propias cookies (= otra persona/navegador)."""
    app.dependency_overrides[get_db] = lambda: db_session
    clients = []

    def _new():
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        return c

    yield _new
    for c in clients:
        c.__exit__(None, None, None)
    app.dependency_overrides.clear()


@pytest.fixture
def client(new_client):
    return new_client()


def register(client, username: str, **extra):
    payload = {"username": username, "email": f"{username}@example.com", "password": PASSWORD, **extra}
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


@pytest.fixture
def user(client):
    """Registra a 'ada' y deja `client` con la sesión iniciada (cookie)."""
    return register(client, "ada", display_name="Ada Lovelace")["user"]


@pytest.fixture
def make_entry(client, user):
    def _make(**overrides):
        payload = {
            "title": "Los walrus operators existen",
            "content": "Con := podés asignar dentro de una expresión.",
            "language": "python",
            "tags": ["python", "syntax"],
        }
        payload.update(overrides)
        res = client.post("/api/v1/entries", json=payload)
        assert res.status_code == 201, res.text
        return res.json()

    return _make
