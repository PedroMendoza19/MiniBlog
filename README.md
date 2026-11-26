# til/ — Dev Log

Un mini blog multiusuario de **"Today I Learned"**: notas cortas de cosas que vas aprendiendo programando, con snippet de código, nivel de dificultad, tags, una racha de días seguidos aprendiendo y un perfil público por usuario.

API REST con FastAPI + un front server-side simple (Jinja2, sin frameworks de JS), inspirado en la estructura de [cgldev/fastapi-miniblog](https://github.com/cgldev/fastapi-miniblog).

## Stack

- Python 3.10+
- FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic
- Autenticación con JWT (PyJWT) y contraseñas con argon2 (pwdlib)
- SQLite (desarrollo) / PostgreSQL en Neon (producción)
- Jinja2 + CSS propio + highlight.js (front)
- pytest

## Estructura

```
app/
├── main.py                  # app, routers y archivos estáticos
├── core/
│   ├── config.py            # settings desde .env
│   ├── db.py                # engine, sesión, Base
│   ├── security.py          # hash de contraseñas y JWT
│   ├── migrate.py           # corre las migraciones al arrancar
│   └── slug.py              # "¿Qué es X?" -> "que-es-x"
├── models/                  # User, Entry (+ entry_tags), Tag
├── migrations/              # Alembic (versions/0001_initial, 0002_users)
├── api/
│   ├── deps.py              # sesión de base y usuario actual (Bearer o cookie)
│   └── v1/
│       ├── auth/            # registro, login, logout
│       ├── users/           # perfil propio y público
│       ├── entries/         # router / repository / schemas
│       └── tags/            # /tags y /languages con conteos
└── web/
    ├── router.py            # páginas HTML
    ├── templates/           # Jinja2
    └── static/              # style.css, app.js
scripts/
├── seed.py                  # usuarios y entries de ejemplo
└── claim_entries.py         # asigna un autor a entries viejas
tests/                       # pytest
```

## Cómo correrlo

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env          # opcional

python -m scripts.seed          # opcional: 2 usuarios y 10 entries de ejemplo
fastapi dev app/main.py
```

- Front: http://127.0.0.1:8000
- Docs interactivas de la API: http://127.0.0.1:8000/docs

Las migraciones corren solas al arrancar. Para correrlas a mano: `python -m app.core.migrate`.

Tests:

```powershell
pytest                                                              # SQLite en memoria
$env:TEST_DATABASE_URL="postgresql://user@localhost/devlog_test"; pytest   # contra Postgres
```

## Usuarios y autenticación

- **Registro abierto** en `/register` (usuario, email, contraseña de 8+ caracteres).
- **Login** con usuario o email. Devuelve un **JWT** que dura una semana (`ACCESS_TOKEN_EXPIRE_MINUTES`).
- El token se acepta de dos formas:
  - Header `Authorization: Bearer <token>`: para clientes de la API y el botón **Authorize** de `/docs`.
  - Cookie `httpOnly` + `SameSite=Lax`: la setea el login y la usa el front (el JS nunca ve el token).
- **Permisos:** leer es público; crear requiere sesión; editar y borrar, ser el autor.
- Las contraseñas se guardan con **argon2**.

## Deploy en AWS (EC2 + Postgres en la misma instancia)

Dos entornos en la misma EC2 (Amazon Linux 2023), cada uno con su rama, base, `SECRET_KEY` y puerto:

| Entorno | Dominio | Rama | Puerto | Base |
|---|---|---|---|---|
| prod | `til.com.ar` (+ `www`) | `main` | 8000 | `devlog_prod` |
| dev | `dev.til.com.ar` | `feature/devlog` | 8001 | `devlog_dev` |

Los scripts están en `deploy/aws/`:

```bash
sudo bash setup.sh prod til.com.ar           # instala todo y levanta el entorno (se puede repetir)
sudo bash setup.sh dev dev.til.com.ar
sudo bash https.sh til.com.ar tu@email       # certificado de Let's Encrypt (cuando el DNS ya apunte)
sudo bash update.sh dev                      # baja lo último de la rama y reinicia
```

DNS: `deploy/aws/cloudflare-dns.txt` se importa en Cloudflare (reemplazando la IP).
Para mudar los datos de otra base: `SOURCE_DATABASE_URL=... python -m scripts.copy_db` (el destino es `DATABASE_URL`).

## Deploy (Render + Neon)

La app se publica en [Render](https://render.com) (plan free) y guarda los datos en Postgres de [Neon](https://neon.tech). La configuración de referencia está en `render.yaml`.

Variables de entorno en Render:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | Connection string de Neon (`postgresql://...?sslmode=require`) |
| `SECRET_KEY` | Clave larga y secreta para firmar los JWT. Si cambia, se cierran todas las sesiones |
| `PYTHON_VERSION` | `3.12.7` |
| `TZ` | `America/Argentina/Buenos_Aires` |

Cada push a `main` redeploya solo y aplica las migraciones pendientes al arrancar.

Para cargar los datos de ejemplo en Neon (opcional), desde tu máquina:

```powershell
$env:DATABASE_URL="postgresql://...neon..."; python -m scripts.seed
```

Para asignarte las entries creadas antes de que existieran usuarios:

```powershell
$env:DATABASE_URL="postgresql://...neon..."; python -m scripts.claim_entries <tu_usuario>
```

> El plan free de Render apaga el servicio después de ~15 min sin visitas; la primera visita después tarda ~1 minuto en despertar. Los datos no se pierden porque están en Neon.

## API

Todas las rutas van bajo `/api/v1`. 🔒 = requiere sesión.

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/auth/register` | Crear cuenta (devuelve token) |
| POST | `/auth/login` | Iniciar sesión (form `username` + `password`) |
| POST | `/auth/logout` | Cerrar sesión (borra la cookie) |
| GET | `/auth/me` 🔒 | Usuario de la sesión |
| GET | `/users/{username}` | Perfil público + estadísticas |
| PATCH | `/users/me` 🔒 | Editar nombre y bio |
| PUT | `/users/me/password` 🔒 | Cambiar contraseña |
| GET | `/entries` | Lista paginada con búsqueda, filtros y orden |
| GET | `/entries/random` | Una entry al azar (acepta los mismos filtros) |
| GET | `/entries/streak` | Racha (de todos o de `?author=`) |
| GET | `/entries/{slug}` | Una entry |
| POST | `/entries` 🔒 | Crear (el slug se genera a partir del título) |
| PUT | `/entries/{slug}` 🔒 | Editar, solo el autor (el slug no cambia) |
| DELETE | `/entries/{slug}` 🔒 | Borrar, solo el autor |
| GET | `/tags` | Tags en uso con cantidad de entries |
| GET | `/languages` | Lenguajes en uso con cantidad de entries |

Parámetros de `GET /entries`:

- `q`: busca en título y contenido
- `author`: nombre de usuario
- `tags`: uno o más (`?tags=python&tags=sql`), con `tag_match=any|all`
- `language`, `difficulty` (`beginner` | `intermediate` | `advanced`)
- `page`, `size` (máximo 50)
- `sort` (`learned_on` | `created_at` | `title` | `id`), `order` (`asc` | `desc`)

## Front

- Home con buscador (atajo `/`), filtros por lenguaje, nivel y tag, y autor en cada entry
- Panel de racha + heatmap: el tuyo si iniciaste sesión, el de la comunidad si no
- Perfil público `/u/<usuario>` con bio, racha, heatmap y sus entries
- Calendario mensual de todos o de un usuario (`/calendar?author=...`)
- Login, registro y ajustes (nombre, bio, contraseña)
- Vista de entry con resaltado de sintaxis y botón para copiar; editar/borrar solo si sos el autor
- Modo claro y oscuro, responsive

## Próximos pasos

- [ ] Markdown completo en el contenido
- [ ] Recuperar contraseña por email
- [ ] Roles (admin) y moderación
- [x] Gestión de usuarios + JWT
- [x] Migraciones con Alembic
- [x] PostgreSQL (Neon) + deploy en Render
