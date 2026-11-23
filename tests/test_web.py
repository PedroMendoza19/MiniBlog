from app.web.router import query_url, render_text, toggle_url


def test_render_text_is_safe_and_formats():
    html = render_text("Usá `x := 1` y **listo**.\n\n<script>alert(1)</script>")
    assert "<code>x := 1</code>" in html
    assert "<strong>listo</strong>" in html
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert html.count("<p>") == 2


def test_query_url_helpers():
    filters = {"q": "async", "tag": "python"}
    assert query_url(filters) == "/?q=async&tag=python"
    assert query_url(filters, page=2) == "/?q=async&tag=python&page=2"
    assert toggle_url(filters, "tag", "python") == "/?q=async"  # desactiva
    assert toggle_url(filters, "tag", "sql") == "/?q=async&tag=sql"
    assert query_url({}) == "/"


def test_pages_render(client, make_entry):
    assert "Todavía no hay entries" in client.get("/").text

    entry = make_entry(title="Generators en Python", code_snippet="def gen():\n    yield 1",
                       reference_url="https://docs.python.org/3/")
    home = client.get("/")
    assert home.status_code == 200
    assert "Generators en Python" in home.text
    assert "#python" in home.text

    page = client.get(f"/e/{entry['slug']}")
    assert page.status_code == 200
    assert "language-python" in page.text
    assert "https://docs.python.org/3/" in page.text

    assert client.get(f"/e/{entry['slug']}/edit").status_code == 200
    assert client.get("/new").status_code == 200
    assert client.get("/e/no-existe").status_code == 404

    res = client.get("/random", follow_redirects=False)
    assert res.status_code == 303 and res.headers["location"] == f"/e/{entry['slug']}"


def test_calendar(client, make_entry):
    from datetime import date

    from app.web.router import _shift_month

    assert _shift_month(2026, 1, -1) == (2025, 12)
    assert _shift_month(2026, 12, 1) == (2027, 1)

    today = date.today()
    make_entry(title="Entry de este mes")
    make_entry(title="Entry vieja", learned_on="2025-03-15")

    page = client.get("/calendar")
    assert page.status_code == 200
    assert "Entry de este mes" in page.text and "Entry vieja" not in page.text
    assert "is-today" in page.text

    page = client.get("/calendar", params={"year": 2025, "month": 3})
    assert "Marzo" in page.text and "Entry vieja" in page.text
    assert "Entry de este mes" not in page.text or (today.year, today.month) == (2025, 3)
    assert 'href="/calendar?year=2025&amp;month=2"' in page.text
    assert 'href="/calendar?year=2025&amp;month=4"' in page.text

    assert client.get("/calendar", params={"month": 13}).status_code == 422

    # El link "Calendario" funciona como toggle: desde el calendario vuelve al home.
    import re

    def nav_link(html):
        return " ".join(re.search(r'<a class="nav__link[^>]*title="[^"]*"', html, re.S).group(0).split())

    on_calendar = nav_link(client.get("/calendar").text)
    assert 'is-active' in on_calendar and 'href="/"' in on_calendar and "Volver al inicio" in on_calendar
    on_home = nav_link(client.get("/").text)
    assert 'is-active' not in on_home and 'href="/calendar"' in on_home
    assert "← Volver al inicio" in client.get("/calendar").text


def test_home_filters(client, make_entry):
    make_entry(title="Entry de SQL", language="sql", tags=["sql"])
    make_entry(title="Entry de Python", language="python", tags=["python"])
    text = client.get("/", params={"tag": "sql"}).text
    assert "Entry de SQL" in text and "Entry de Python" not in text
    assert "1</strong> resultado" in text


# ---------- páginas con usuarios ----------

def test_pages_require_login_redirect(new_client):
    anon = new_client()
    for path in ["/new", "/settings"]:
        res = anon.get(path, follow_redirects=False)
        assert res.status_code == 303 and res.headers["location"].startswith("/login?next=")
    assert "Entrar" in anon.get("/login").text
    assert "Crear cuenta" in anon.get("/register").text


def test_safe_next_blocks_open_redirects():
    from app.web.router import safe_next

    assert safe_next("/e/algo?x=1") == "/e/algo?x=1"
    for bad in ["https://malo.com", "//malo.com", r"/\malo.com", None, ""]:
        assert safe_next(bad) == "/"


def test_logged_in_user_skips_login_page(client, user):
    res = client.get("/login?next=/calendar", follow_redirects=False)
    assert res.status_code == 303 and res.headers["location"] == "/calendar"


def test_navbar_and_owner_controls(new_client, make_entry, client):
    slug = make_entry()["slug"]

    page = client.get(f"/e/{slug}").text
    assert "data-delete" in page and f"/e/{slug}/edit" in page
    assert "Cerrar sesión" in page and "Ada Lovelace" in page

    anon = new_client()
    page = anon.get(f"/e/{slug}").text
    assert "data-delete" not in page and "Más de Ada Lovelace" in page
    assert 'href="/register"' in page

    other = new_client()
    other.post("/api/v1/auth/register", json={"username": "grace", "email": "g@example.com", "password": "12345678x"})
    assert other.get(f"/e/{slug}/edit").status_code == 403


def test_profile_page(new_client, make_entry, client):
    make_entry(title="Entry de Ada")
    page = client.get("/u/ada")
    assert page.status_code == 200
    assert "Entry de Ada" in page.text and "Editar perfil" in page.text

    anon_page = new_client().get("/u/ada").text
    assert "Editar perfil" not in anon_page and "Entry de Ada" in anon_page
    assert new_client().get("/u/nadie").status_code == 404


def test_home_stats_are_personal_when_logged_in(new_client, make_entry, client):
    make_entry()
    assert "Tu actividad" in client.get("/").text
    assert "Actividad de la comunidad" in new_client().get("/").text


def test_calendar_by_author(new_client, make_entry, client):
    make_entry(title="Entry de Ada")
    other = new_client()
    other.post("/api/v1/auth/register", json={"username": "grace", "email": "g@example.com", "password": "12345678x"})
    other.post("/api/v1/entries", json={"title": "Entry de Grace", "content": "x"})

    everyone = client.get("/calendar").text
    assert "Entry de Ada" in everyone and "Entry de Grace" in everyone
    only_grace = client.get("/calendar", params={"author": "grace"}).text
    assert "Entry de Grace" in only_grace and "Entry de Ada" not in only_grace
    assert "author=grace" in only_grace  # la navegación entre meses mantiene el filtro
    assert client.get("/calendar", params={"author": "nadie"}).status_code == 404
