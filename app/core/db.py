from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

is_sqlite = settings.database_url.startswith("sqlite")
try:
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False} if is_sqlite else {},
        # Neon cierra las conexiones inactivas: pre_ping evita errores al reutilizarlas.
        pool_pre_ping=not is_sqlite,
        pool_recycle=300 if not is_sqlite else -1,
    )
except ArgumentError:
    # No mostramos la URL: puede tener la contraseña de la base.
    start = settings.database_url[:12]
    raise SystemExit(
        "DATABASE_URL no es una connection string válida "
        f"(empieza con {start!r}...). Tiene que empezar con 'postgresql://' o 'sqlite:///'. "
        "En Neon: botón Connect -> copiar la connection string, no la URL de la consola."
    ) from None
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
