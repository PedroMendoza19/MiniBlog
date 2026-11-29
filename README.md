# til/ — Dev Log

> 🇪🇸 [Versión en español](README.es.md)

A multi-user **"Today I Learned"** mini blog: short notes about things you learn while programming, with a code snippet, difficulty level, tags, a streak of consecutive learning days and a public profile for each user.

REST API built with FastAPI plus a simple server-rendered front end (Jinja2, no JS frameworks), inspired by the structure of [cgldev/fastapi-miniblog](https://github.com/cgldev/fastapi-miniblog).

- **Production:** https://til.com.ar
- **Staging:** https://dev.til.com.ar

## Stack

- Python 3.10+
- FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic
- Authentication with JWT (PyJWT) and argon2 password hashing (pwdlib)
- SQLite (local development) / PostgreSQL 16 (server)
- AWS EC2 (Amazon Linux 2023) + nginx + Let's Encrypt · DNS on Cloudflare
- Jinja2 + custom CSS + highlight.js (front end)
- pytest

## Structure

```
app/
├── main.py                  # app, routers and static files
├── core/
│   ├── config.py            # settings from .env
│   ├── db.py                # engine, session, Base
│   ├── security.py          # password hashing and JWT
│   ├── migrate.py           # runs migrations on startup
│   └── slug.py              # "¿Qué es X?" -> "que-es-x"
├── models/                  # User, Entry (+ entry_tags), Tag
├── migrations/              # Alembic (versions/0001_initial, 0002_users)
├── api/
│   ├── deps.py              # DB session and current user (Bearer or cookie)
│   └── v1/
│       ├── auth/            # register, login, logout
│       ├── users/           # own and public profile
│       ├── entries/         # router / repository / schemas
│       └── tags/            # /tags and /languages with counts
└── web/
    ├── router.py            # HTML pages
    ├── templates/           # Jinja2
    └── static/              # style.css, app.js
scripts/
├── seed.py                  # sample users and entries
├── claim_entries.py         # assigns an author to old entries
└── copy_db.py               # copies all data from one database to another
deploy/aws/
├── setup.sh                 # prepares the instance and one environment (prod or dev)
├── https.sh                 # HTTPS certificate + automatic renewal
├── update.sh                # updates an environment with the latest from its branch
└── cloudflare-dns.txt       # DNS records to import into Cloudflare
tests/                       # pytest
```

## Running it

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env          # optional

python -m scripts.seed          # optional: 2 users and 10 sample entries
                                #   (--reset reloads only the sample ones)
fastapi dev app/main.py
```

- Front end: http://127.0.0.1:8000
- Interactive API docs: http://127.0.0.1:8000/docs

Migrations run automatically on startup. To run them by hand: `python -m app.core.migrate`.

Tests:

```powershell
pytest                                                              # in-memory SQLite
$env:TEST_DATABASE_URL="postgresql://user@localhost/devlog_test"; pytest   # against Postgres
```

## Users and authentication

- **Open sign-up** at `/register` (username, email, password of 8+ characters).
- **Login** with username or email. Returns a **JWT** valid for one week (`ACCESS_TOKEN_EXPIRE_MINUTES`).
- The token is accepted in two ways:
  - `Authorization: Bearer <token>` header: for API clients and the **Authorize** button in `/docs`.
  - `httpOnly` + `SameSite=Lax` cookie: set on login and used by the front end (JavaScript never sees the token).
- **Permissions:** reading is public; creating requires a session; editing and deleting require being the author.
- Passwords are stored with **argon2**.

## Deploying on AWS

Everything runs on a single EC2 instance (Amazon Linux 2023, static IP `18.191.40.29`) with Postgres on the same instance. There are two independent environments, each with its own branch, database, `SECRET_KEY` and service:

| Environment | URL | Branch | Service | Port | Database | Folder |
|---|---|---|---|---|---|---|
| prod | https://til.com.ar (+ `www`) | `main` | `devlog-prod` | 8000 | `devlog_prod` | `/opt/devlog-prod` |
| dev | https://dev.til.com.ar | `feature/devlog` | `devlog-dev` | 8001 | `devlog_dev` | `/opt/devlog-dev` |

```
Internet ─► Cloudflare (DNS) ─► EC2 :443 nginx ─┬─► til.com.ar      ─► uvicorn :8000 ─► devlog_prod ┐
                                                └─► dev.til.com.ar  ─► uvicorn :8001 ─► devlog_dev  ┴─ Postgres
```

### Workflow

1. Changes are made on `feature/devlog` and pushed to GitHub.
2. Dev is updated and tested at https://dev.til.com.ar:
   ```bash
   sudo bash /opt/devlog-dev/deploy/aws/update.sh dev
   ```
3. If it works, `feature/devlog` is merged into `main` and prod is updated:
   ```bash
   sudo bash /opt/devlog-prod/deploy/aws/update.sh prod
   ```

Deploys are not automatic: `update.sh` has to be run. Migrations apply on restart.

### Setting up the instance from scratch

AWS requirements: an associated Elastic IP and a Security Group with ports 80 and 443 open (and 22 only for your IP).

1. **DNS:** import `deploy/aws/cloudflare-dns.txt` into Cloudflare (*DNS → Records → Import and Export*), with the instance IP and no proxy.
2. **Environments** (over SSH, as `ec2-user`):
   ```bash
   curl -fsSLO https://raw.githubusercontent.com/PedroMendoza19/MiniBlog/main/deploy/aws/setup.sh
   curl -fsSLO https://raw.githubusercontent.com/PedroMendoza19/MiniBlog/main/deploy/aws/https.sh
   sudo bash setup.sh prod til.com.ar
   sudo bash setup.sh dev dev.til.com.ar
   ```
   Installs Python, Postgres, nginx and 1 GB of swap; creates the database, the `.env` (with a generated password and `SECRET_KEY`) and the service. It can be re-run without losing anything.
3. **HTTPS** (once DNS points to the instance):
   ```bash
   sudo bash https.sh til.com.ar [email]
   sudo bash https.sh dev.til.com.ar [email]
   ```
   Gets the Let's Encrypt certificates, redirects `http` to `https` and sets up a timer (`certbot-renew.timer`) that renews them automatically. With an email, Let's Encrypt warns you if one is about to expire.
4. **Data:**
   ```bash
   # prod: copy from another database (for example, the Neon one)
   cd /opt/devlog-prod && sudo -u devlog env SOURCE_DATABASE_URL='postgresql://...' .venv/bin/python -m scripts.copy_db
   # dev: sample data
   cd /opt/devlog-dev && sudo -u devlog .venv/bin/python -m scripts.seed
   ```

### Useful commands on the instance

```bash
systemctl status devlog-prod devlog-dev          # service status
sudo journalctl -u devlog-dev -n 50 -f           # app logs
sudo -u postgres psql devlog_prod                # database console
sudo cat /opt/devlog-prod/.env                   # environment DATABASE_URL and SECRET_KEY
systemctl list-timers certbot-renew.timer        # next certificate renewal
```

## Previous deploy (Render + Neon)

Before AWS the app ran on [Render](https://render.com) (free plan) with the database on [Neon](https://neon.tech). `render.yaml` is kept for reference. Variables it used:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Neon connection string (`postgresql://...?sslmode=require`) |
| `SECRET_KEY` | Long secret key used to sign JWTs. Changing it logs everyone out |
| `PYTHON_VERSION` | `3.12.7` |
| `TZ` | `America/Argentina/Buenos_Aires` |

## API

All routes live under `/api/v1`. 🔒 = requires a session.

| Method | Route | Description |
|---|---|---|
| POST | `/auth/register` | Create an account (returns a token) |
| POST | `/auth/login` | Log in (form `username` + `password`) |
| POST | `/auth/logout` | Log out (clears the cookie) |
| GET | `/auth/me` 🔒 | Current user |
| GET | `/users/{username}` | Public profile + stats |
| PATCH | `/users/me` 🔒 | Edit name and bio |
| PUT | `/users/me/password` 🔒 | Change password |
| GET | `/entries` | Paginated list with search, filters and sorting |
| GET | `/entries/random` | A random entry (accepts the same filters) |
| GET | `/entries/streak` | Streak (everyone's or `?author=`) |
| GET | `/entries/{slug}` | A single entry |
| POST | `/entries` 🔒 | Create (the slug is generated from the title) |
| PUT | `/entries/{slug}` 🔒 | Edit, author only (the slug does not change) |
| DELETE | `/entries/{slug}` 🔒 | Delete, author only |
| GET | `/tags` | Tags in use with entry counts |
| GET | `/languages` | Languages in use with entry counts |

`GET /entries` parameters:

- `q`: searches title and content
- `author`: username
- `tags`: one or more (`?tags=python&tags=sql`), with `tag_match=any|all`
- `language`, `difficulty` (`beginner` | `intermediate` | `advanced`)
- `page`, `size` (max 50)
- `sort` (`learned_on` | `created_at` | `title` | `id`), `order` (`asc` | `desc`)

## Front end

- Home page with search (`/` shortcut), filters by language, level and tag, and the author on each entry
- Streak panel + heatmap: yours if you are logged in, the community's otherwise
- Public profile `/u/<username>` with bio, streak, heatmap and entries
- Monthly calendar for everyone or one user (`/calendar?author=...`)
- Login, sign-up and settings (name, bio, password)
- Entry view with syntax highlighting and a copy button; edit/delete only for the author
- Light and dark mode, responsive

## Next steps

- [ ] Full Markdown in content
- [ ] Password recovery by email
- [ ] Roles (admin) and moderation
- [ ] Automatic deploy to dev/prod with GitHub Actions
- [x] User management + JWT
- [x] Migrations with Alembic
- [x] PostgreSQL (Neon) + deploy on Render
- [x] AWS deploy with staging and production environments, HTTPS
