from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (registra los modelos en Base.metadata)
from app.api.v1.auth.router import router as auth_router
from app.api.v1.entries.router import router as entries_router
from app.api.v1.tags.router import router as tags_router
from app.api.v1.users.router import router as users_router
from app.core.config import settings
from app.core.db import engine
from app.core.migrate import run_migrations
from app.web.router import router as web_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.run_migrations:
        run_migrations(engine)
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "API de un Dev Log / TIL: notas cortas de cosas que aprendiste programando.\n\n"
        "Leer es público. Para crear, editar o borrar hay que iniciar sesión: usá el botón "
        "**Authorize** con tu usuario y contraseña."
    ),
    version="0.2.0",
    lifespan=lifespan,
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(entries_router, prefix="/api/v1")
app.include_router(tags_router, prefix="/api/v1")
app.include_router(web_router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "web" / "static"), name="static")


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
