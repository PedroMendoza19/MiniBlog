"""Front-end server-side (Jinja2). Lee de la base usando los mismos repositories que la API.

Las escrituras (crear, editar, borrar, login, registro) las hace el navegador contra la
API JSON, así el front no duplica validaciones: usa las mismas de Pydantic.
La sesión viaja en la cookie httpOnly que setea /api/v1/auth/login.
"""

import calendar
import hashlib
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import DB, CurrentUserOptional
from app.api.v1.entries import repository
from app.api.v1.tags.router import language_counts, tag_counts
from app.api.v1.users.repository import get_by_username
from app.models import Difficulty, Entry, User

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MONTH_NAMES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
WEEKDAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
DIFFICULTY_LABELS = {"beginner": "Básico", "intermediate": "Intermedio", "advanced": "Avanzado"}


# ---------- filtros de Jinja ----------

def fecha(value: date, with_year: bool = True) -> str:
    text = f"{value.day} {MONTHS[value.month - 1]}"
    return f"{text} {value.year}" if with_year else text


def render_text(value: str) -> Markup:
    """Texto plano -> HTML seguro: párrafos, saltos de línea, `código` y **negrita**."""
    html = str(escape(value))
    html = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", html)
    html = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", html)
    paragraphs = [p.strip().replace("\n", "<br>") for p in re.split(r"\n\s*\n", html) if p.strip()]
    return Markup("".join(f"<p>{p}</p>" for p in paragraphs))


def excerpt(value: str, length: int = 170) -> str:
    text = re.sub(r"[`*]", "", " ".join(value.split()))
    return text if len(text) <= length else text[:length].rsplit(" ", 1)[0] + "…"


def initials(user: User) -> str:
    parts = user.name.split()
    letters = (parts[0][0] + parts[1][0]) if len(parts) > 1 else user.name[:2]
    return letters.upper()


def avatar_hue(username: str) -> int:
    """Color estable por usuario para el avatar con iniciales."""
    return int(hashlib.md5(username.encode()).hexdigest()[:6], 16) % 360


def query_url(filters: dict, base: str = "/", **changes) -> str:
    """URL con los filtros actuales + cambios. Un valor None quita el filtro.
    Cambiar un filtro siempre vuelve a la página 1 (salvo que se pase page explícitamente)."""
    params = {**filters, "page": None, **changes}
    params = {k: v for k, v in params.items() if v not in (None, "") and not (k == "page" and v == 1)}
    return f"{base}?{urlencode(params)}" if params else base


def toggle_url(filters: dict, key: str, value: str, base: str = "/") -> str:
    return query_url(filters, base, **{key: None if filters.get(key) == value else value})


def safe_next(value: str | None) -> str:
    """Solo rutas internas: evita redirecciones abiertas a otros sitios."""
    if value and value.startswith("/") and not value.startswith("//") and "\\" not in value:
        return value
    return "/"


templates.env.filters.update(
    fecha=fecha, render_text=render_text, excerpt=excerpt, initials=initials, avatar_hue=avatar_hue
)
templates.env.globals.update(
    difficulty_labels=DIFFICULTY_LABELS, months=MONTHS, query_url=query_url, toggle_url=toggle_url
)


# ---------- helpers ----------

def render(request: Request, name: str, user: User | None, context: dict | None = None, status_code: int = 200):
    return templates.TemplateResponse(
        request, name, {"current_user": user, **(context or {})}, status_code=status_code
    )


def login_redirect(request: Request) -> RedirectResponse:
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(f"/login?next={quote(target)}", status_code=303)


def activity(db: Session, weeks: int = 20, today: date | None = None, author_id: int | None = None) -> list[dict]:
    """Días para el heatmap estilo GitHub: arranca un lunes, termina hoy."""
    today = today or date.today()
    start = today - timedelta(days=today.weekday(), weeks=weeks - 1)
    stmt = select(Entry.learned_on, func.count(Entry.id)).where(Entry.learned_on >= start)
    if author_id is not None:
        stmt = stmt.where(Entry.author_id == author_id)
    counts = dict(db.execute(stmt.group_by(Entry.learned_on)).all())
    days, current = [], start
    while current <= today:
        n = counts.get(current, 0)
        days.append({"date": current, "count": n, "level": min(n, 4)})
        current += timedelta(days=1)
    return days


def not_found(request: Request, user: User | None) -> HTMLResponse:
    return render(request, "404.html", user, status_code=404)


def form_context(db: Session, entry: Entry | None) -> dict:
    return {"entry": entry, "today": date.today(), "languages": language_counts(db), "all_tags": tag_counts(db)}


# ---------- páginas ----------

@router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    db: DB,
    user: CurrentUserOptional,
    q: Annotated[str | None, Query(max_length=100)] = None,
    tag: Annotated[str | None, Query(max_length=40)] = None,
    language: Annotated[str | None, Query(max_length=30)] = None,
    difficulty: Difficulty | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
):
    items, total, pages = repository.list_entries(
        db, page=page, size=8, q=q, tags=[tag] if tag else None, language=language, difficulty=difficulty
    )
    filters = {
        k: v
        for k, v in {"q": q, "tag": tag, "language": language, "difficulty": difficulty and difficulty.value}.items()
        if v
    }
    # Con sesión, el panel muestra TU racha; sin sesión, la de todo el sitio.
    author_id = user.id if user else None
    return render(request, "index.html", user, {
        "entries": items,
        "total": total,
        "page": page,
        "pages": pages,
        "filters": filters,
        "streak": repository.get_streak(db, author_id=author_id),
        "activity": activity(db, author_id=author_id),
        "tags": tag_counts(db)[:14],
        "languages": language_counts(db)[:8],
    })


@router.get("/u/{username}", response_class=HTMLResponse)
def profile_page(
    username: str,
    request: Request,
    db: DB,
    user: CurrentUserOptional,
    page: Annotated[int, Query(ge=1)] = 1,
):
    profile = get_by_username(db, username)
    if profile is None or not profile.is_active:
        return not_found(request, user)
    items, total, pages = repository.list_entries(db, page=page, size=8, author=profile.username)
    return render(request, "profile.html", user, {
        "profile": profile,
        "is_me": user is not None and user.id == profile.id,
        "entries": items,
        "total": total,
        "page": page,
        "pages": pages,
        "streak": repository.get_streak(db, author_id=profile.id),
        "activity": activity(db, author_id=profile.id),
    })


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


@router.get("/calendar", response_class=HTMLResponse)
def calendar_page(
    request: Request,
    db: DB,
    user: CurrentUserOptional,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    author: Annotated[str | None, Query(max_length=30)] = None,
):
    today = date.today()
    year, month = year or today.year, month or today.month

    author_user = get_by_username(db, author) if author else None
    if author and author_user is None:
        return not_found(request, user)

    # Semanas completas (lunes a domingo), incluyendo días del mes anterior/siguiente.
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
    stmt = select(Entry).where(Entry.learned_on.between(weeks[0][0], weeks[-1][-1]))
    if author_user:
        stmt = stmt.where(Entry.author_id == author_user.id)
    by_day: dict[date, list[Entry]] = defaultdict(list)
    for entry in db.scalars(stmt.order_by(Entry.learned_on, Entry.id)):
        by_day[entry.learned_on].append(entry)

    in_month = [d for d in by_day if d.month == month]
    base_filters = {"author": author_user.username} if author_user else {}
    prev_year, prev_month = _shift_month(year, month, -1)
    next_year, next_month = _shift_month(year, month, 1)
    return render(request, "calendar.html", user, {
        "year": year,
        "month": month,
        "month_name": MONTH_NAMES[month - 1],
        "weekdays": WEEKDAYS,
        "weeks": weeks,
        "by_day": by_day,
        "today": today,
        "author": author_user,
        "month_total": sum(len(by_day[d]) for d in in_month),
        "month_active_days": len(in_month),
        "prev_url": query_url(base_filters, "/calendar", year=prev_year, month=prev_month),
        "next_url": query_url(base_filters, "/calendar", year=next_year, month=next_month),
        "today_url": query_url(base_filters, "/calendar"),
        "is_current": (year, month) == (today.year, today.month),
    })


@router.get("/random")
def random_page(db: DB):
    try:
        entry = repository.get_random(db)
    except repository.EntryNotFound:
        return RedirectResponse("/", status_code=303)
    return RedirectResponse(f"/e/{entry.slug}", status_code=303)


@router.get("/new", response_class=HTMLResponse)
def new_page(request: Request, db: DB, user: CurrentUserOptional):
    if user is None:
        return login_redirect(request)
    return render(request, "form.html", user, form_context(db, None))


@router.get("/e/{slug}", response_class=HTMLResponse)
def entry_page(slug: str, request: Request, db: DB, user: CurrentUserOptional):
    try:
        entry = repository.get_by_slug(db, slug)
    except repository.EntryNotFound:
        return not_found(request, user)
    return render(request, "entry.html", user, {
        "entry": entry,
        "is_owner": user is not None and entry.author_id == user.id,
    })


@router.get("/e/{slug}/edit", response_class=HTMLResponse)
def edit_page(slug: str, request: Request, db: DB, user: CurrentUserOptional):
    if user is None:
        return login_redirect(request)
    try:
        entry = repository.get_by_slug(db, slug)
    except repository.EntryNotFound:
        return not_found(request, user)
    if entry.author_id != user.id:
        return render(request, "403.html", user, {"entry": entry}, status_code=403)
    return render(request, "form.html", user, form_context(db, entry))


# ---------- cuenta ----------

@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: CurrentUserOptional, next: str | None = None):
    if user is not None:
        return RedirectResponse(safe_next(next), status_code=303)
    return render(request, "auth.html", None, {"mode": "login", "next": safe_next(next)})


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, user: CurrentUserOptional, next: str | None = None):
    if user is not None:
        return RedirectResponse(safe_next(next), status_code=303)
    return render(request, "auth.html", None, {"mode": "register", "next": safe_next(next)})


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, user: CurrentUserOptional):
    if user is None:
        return login_redirect(request)
    return render(request, "settings.html", user)
