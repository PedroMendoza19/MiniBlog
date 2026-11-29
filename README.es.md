# til/ — Dev Log

> 🇬🇧 [English version](README.md)

Un mini blog multiusuario de **"Today I Learned"**: notas cortas de cosas que vas aprendiendo programando, con snippet de código, nivel de dificultad, tags, una racha de días seguidos aprendiendo y un perfil público por usuario.

API REST con FastAPI + un front server-side simple (Jinja2, sin frameworks de JS), inspirado en la estructura de [cgldev/fastapi-miniblog](https://github.com/cgldev/fastapi-miniblog).

- **Producción:** https://til.com.ar
- **Pruebas:** https://dev.til.com.ar

## Stack

- Python 3.10+
- FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic
- Autenticación con JWT (PyJWT) y contraseñas con argon2 (pwdlib)
- SQLite (desarrollo local) / PostgreSQL 16 (servidor)
- AWS EC2 (Amazon Linux 2023) + nginx + Let's Encrypt · DNS en Cloudflare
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
├── claim_entries.py         # asigna un autor a entries viejas
└── copy_db.py               # copia todos los datos de una base a otra
deploy/aws/
├── setup.sh                 # prepara la instancia y un entorno (prod o dev)
├── https.sh                 # certificado HTTPS + renovación automática
├── update.sh                # actualiza un entorno con lo último de su rama
└── cloudflare-dns.txt       # registros DNS para importar en Cloudflare
tests/                       # pytest
```

## Cómo correrlo

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env          # opcional

python -m scripts.seed          # opcional: 2 usuarios y 10 entries de ejemplo
                                #   (--reset recarga solo las de ejemplo)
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

## Deploy en AWS

Todo corre en una sola EC2 (Amazon Linux 2023, IP fija `18.191.40.29`) con Postgres en la misma instancia. Hay dos entornos independientes, cada uno con su rama, base de datos, `SECRET_KEY` y servicio:

| Entorno | URL | Rama | Servicio | Puerto | Base | Carpeta |
|---|---|---|---|---|---|---|
| prod | https://til.com.ar (+ `www`) | `main` | `devlog-prod` | 8000 | `devlog_prod` | `/opt/devlog-prod` |
| dev | https://dev.til.com.ar | `feature/devlog` | `devlog-dev` | 8001 | `devlog_dev` | `/opt/devlog-dev` |

```
Internet ─► Cloudflare (DNS) ─► EC2 :443 nginx ─┬─► til.com.ar      ─► uvicorn :8000 ─► devlog_prod ┐
                                                └─► dev.til.com.ar  ─► uvicorn :8001 ─► devlog_dev  ┴─ Postgres
```

### Flujo de trabajo

1. Los cambios se hacen en `feature/devlog` y se suben a GitHub.
2. Se actualiza dev y se prueba en https://dev.til.com.ar:
   ```bash
   sudo bash /opt/devlog-dev/deploy/aws/update.sh dev
   ```
3. Si anda, se mergea `feature/devlog` a `main` y se actualiza prod:
   ```bash
   sudo bash /opt/devlog-prod/deploy/aws/update.sh prod
   ```

El deploy no es automático: hay que correr `update.sh`. Las migraciones se aplican solas al reiniciar.

### Armar la instancia desde cero

Requisitos en AWS: una Elastic IP asociada y el Security Group con los puertos 80 y 443 abiertos (y 22 solo para tu IP).

1. **DNS:** importar `deploy/aws/cloudflare-dns.txt` en Cloudflare (*DNS → Records → Import and Export*), con la IP de la instancia y sin proxy.
2. **Entornos** (por SSH, como `ec2-user`):
   ```bash
   curl -fsSLO https://raw.githubusercontent.com/PedroMendoza19/MiniBlog/main/deploy/aws/setup.sh
   curl -fsSLO https://raw.githubusercontent.com/PedroMendoza19/MiniBlog/main/deploy/aws/https.sh
   sudo bash setup.sh prod til.com.ar
   sudo bash setup.sh dev dev.til.com.ar
   ```
   Instala Python, Postgres, nginx y 1 GB de swap; crea la base, el `.env` (con contraseña y `SECRET_KEY` generadas) y el servicio. Se puede volver a correr sin perder nada.
3. **HTTPS** (cuando el DNS ya apunte a la instancia):
   ```bash
   sudo bash https.sh til.com.ar [email]
   sudo bash https.sh dev.til.com.ar [email]
   ```
   Saca los certificados de Let's Encrypt, redirige `http` a `https` y deja un timer (`certbot-renew.timer`) que los renueva solos. Con email, Let's Encrypt avisa si alguno está por vencer.
4. **Datos:**
   ```bash
   # prod: copiar desde otra base (por ejemplo, la de Neon)
   cd /opt/devlog-prod && sudo -u devlog env SOURCE_DATABASE_URL='postgresql://...' .venv/bin/python -m scripts.copy_db
   # dev: datos de ejemplo
   cd /opt/devlog-dev && sudo -u devlog .venv/bin/python -m scripts.seed
   ```

### Comandos útiles en la instancia

```bash
systemctl status devlog-prod devlog-dev          # estado de los servicios
sudo journalctl -u devlog-dev -n 50 -f           # logs de la app
sudo -u postgres psql devlog_prod                # consola de la base
sudo cat /opt/devlog-prod/.env                   # DATABASE_URL y SECRET_KEY del entorno
systemctl list-timers certbot-renew.timer        # próxima renovación de certificados
```

## Deploy anterior (Render + Neon)

Antes de AWS la app estaba en [Render](https://render.com) (plan free) con la base en [Neon](https://neon.tech). Queda `render.yaml` como referencia. Variables que usaba:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | Connection string de Neon (`postgresql://...?sslmode=require`) |
| `SECRET_KEY` | Clave larga y secreta para firmar los JWT. Si cambia, se cierran todas las sesiones |
| `PYTHON_VERSION` | `3.12.7` |
| `TZ` | `America/Argentina/Buenos_Aires` |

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
- [ ] Deploy automático a dev/prod con GitHub Actions
- [x] Gestión de usuarios + JWT
- [x] Migraciones con Alembic
- [x] PostgreSQL (Neon) + deploy en Render
- [x] Deploy en AWS con entornos de prueba y producción, HTTPS
