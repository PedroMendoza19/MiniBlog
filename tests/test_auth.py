from datetime import date, timedelta

from app.core.config import Settings
from app.core.security import create_access_token, decode_access_token
from tests.conftest import PASSWORD, register

API = "/api/v1"
ENTRY = {"title": "Una entry", "content": "Contenido"}


# ---------- configuración ----------

def test_database_url_gets_psycopg_driver():
    assert Settings(database_url="postgres://u:p@host/db").database_url == "postgresql+psycopg://u:p@host/db"
    assert (
        Settings(database_url="postgresql://u:p@host/db?sslmode=require").database_url
        == "postgresql+psycopg://u:p@host/db?sslmode=require"
    )
    assert Settings(database_url="sqlite:///./x.db").database_url == "sqlite:///./x.db"
    assert (
        Settings(database_url="psql 'postgresql://u:p@host/db?sslmode=require'").database_url
        == "postgresql+psycopg://u:p@host/db?sslmode=require"
    )


def test_missing_secret_key_generates_temporary_one():
    a, b = Settings(secret_key=""), Settings(secret_key="  ")
    assert len(a.secret_key) > 40 and a.secret_key != b.secret_key


# ---------- tokens ----------

def test_token_roundtrip_and_expiry():
    assert decode_access_token(create_access_token(42)) == 42
    assert decode_access_token(create_access_token(42, expires_minutes=-1)) is None
    assert decode_access_token("basura") is None


def test_token_signed_with_other_key_is_rejected():
    import jwt

    forged = jwt.encode({"sub": "1", "exp": 9999999999, "type": "access"}, "otra-clave-distinta-pero-igual-de-larga-1234", algorithm="HS256")
    assert decode_access_token(forged) is None


# ---------- registro ----------

def test_register_returns_token_and_sets_cookie(client):
    body = register(client, "Grace_Hopper".lower(), display_name="  Grace  ")
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"] == {
        **body["user"], "username": "grace_hopper", "display_name": "Grace", "email": "grace_hopper@example.com",
    }
    assert "hashed_password" not in body["user"]
    assert "access_token" in client.cookies
    assert client.get(f"{API}/auth/me").json()["username"] == "grace_hopper"


def test_register_validation(client):
    def post(**data):
        payload = {"username": "valido", "email": "v@example.com", "password": PASSWORD, **data}
        return client.post(f"{API}/auth/register", json=payload)

    assert post(username="ab").status_code == 422
    assert post(username="con espacios").status_code == 422
    assert post(username="admin").status_code == 422
    assert post(email="no-es-email").status_code == 422
    assert post(password="corta").status_code == 422


def test_register_duplicates(new_client):
    register(new_client(), "ada")
    c = new_client()
    res = c.post(f"{API}/auth/register", json={"username": "ADA", "email": "otra@example.com", "password": PASSWORD})
    assert res.status_code == 409 and res.json()["detail"]["field"] == "username"
    res = c.post(f"{API}/auth/register", json={"username": "ada2", "email": "ADA@example.com", "password": PASSWORD})
    assert res.status_code == 409 and res.json()["detail"]["field"] == "email"


# ---------- login / logout ----------

def test_login_with_username_or_email(new_client):
    register(new_client(), "ada")
    c = new_client()
    for login in ["ada", "ADA", "ada@example.com"]:
        res = c.post(f"{API}/auth/login", data={"username": login, "password": PASSWORD})
        assert res.status_code == 200, login
    assert c.post(f"{API}/auth/login", data={"username": "ada", "password": "mal"}).status_code == 401
    assert c.post(f"{API}/auth/login", data={"username": "nadie", "password": PASSWORD}).status_code == 401


def test_bearer_token_works_without_cookie(new_client):
    token = register(new_client(), "ada")["access_token"]
    c = new_client()
    assert c.get(f"{API}/auth/me").status_code == 401
    assert c.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert c.post(f"{API}/entries", json=ENTRY, headers={"Authorization": f"Bearer {token}"}).status_code == 201


def test_logout_clears_session(client, user):
    assert client.get(f"{API}/auth/me").status_code == 200
    assert client.post(f"{API}/auth/logout").status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 401


def test_inactive_user_cannot_use_token(client, user, db_session):
    from app.models import User

    db_session.get(User, 1).is_active = False
    db_session.commit()
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.post(f"{API}/auth/login", data={"username": "ada", "password": PASSWORD}).status_code == 401


# ---------- permisos sobre entries ----------

def test_anonymous_can_read_but_not_write(new_client, make_entry):
    slug = make_entry()["slug"]
    anon = new_client()
    assert anon.get(f"{API}/entries/{slug}").status_code == 200
    assert anon.get(f"{API}/entries").json()["total"] == 1
    assert anon.post(f"{API}/entries", json=ENTRY).status_code == 401
    assert anon.put(f"{API}/entries/{slug}", json=ENTRY).status_code == 401
    assert anon.delete(f"{API}/entries/{slug}").status_code == 401


def test_only_author_can_edit_or_delete(new_client, make_entry):
    entry = make_entry()
    assert entry["author"] == {"username": "ada", "display_name": "Ada Lovelace"}

    other = new_client()
    register(other, "grace")
    assert other.put(f"{API}/entries/{entry['slug']}", json=ENTRY).status_code == 403
    assert other.delete(f"{API}/entries/{entry['slug']}").status_code == 403
    assert other.post(f"{API}/entries", json=ENTRY).json()["author"]["username"] == "grace"


def test_filter_and_streak_by_author(new_client, make_entry):
    make_entry(title="De Ada")
    grace = new_client()
    register(grace, "grace")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    for title in ["De Grace 1", "De Grace 2"]:
        grace.post(f"{API}/entries", json={**ENTRY, "title": title, "learned_on": yesterday})

    titles = lambda **p: sorted(e["title"] for e in grace.get(f"{API}/entries", params=p).json()["items"])  # noqa: E731
    assert titles(author="grace") == ["De Grace 1", "De Grace 2"]
    assert titles(author="ada") == ["De Ada"]
    assert titles(author="nadie") == []

    assert grace.get(f"{API}/entries/streak", params={"author": "grace"}).json()["total_entries"] == 2
    assert grace.get(f"{API}/entries/streak").json()["total_entries"] == 3
    assert grace.get(f"{API}/entries/streak", params={"author": "nadie"}).status_code == 404


# ---------- perfil ----------

def test_profile_update_and_public_view(client, user, make_entry):
    make_entry()
    res = client.patch(f"{API}/users/me", json={"display_name": "Ada L.", "bio": "Primera programadora"})
    assert res.status_code == 200 and res.json()["display_name"] == "Ada L."
    # PATCH solo toca lo que se manda
    assert client.patch(f"{API}/users/me", json={"bio": "Nueva bio"}).json()["display_name"] == "Ada L."

    public = client.get(f"{API}/users/ada").json()
    assert public["bio"] == "Nueva bio" and public["stats"]["total_entries"] == 1
    assert "email" not in public
    assert client.get(f"{API}/users/nadie").status_code == 404


def test_change_password(new_client):
    c = new_client()
    register(c, "ada")
    bad = c.put(f"{API}/users/me/password", json={"current_password": "mal", "new_password": "nueva-clave-123"})
    assert bad.status_code == 400 and bad.json()["detail"]["field"] == "current_password"
    ok = c.put(f"{API}/users/me/password", json={"current_password": PASSWORD, "new_password": "nueva-clave-123"})
    assert ok.status_code == 204

    fresh = new_client()
    assert fresh.post(f"{API}/auth/login", data={"username": "ada", "password": PASSWORD}).status_code == 401
    assert fresh.post(f"{API}/auth/login", data={"username": "ada", "password": "nueva-clave-123"}).status_code == 200
