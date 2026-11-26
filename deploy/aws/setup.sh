#!/usr/bin/env bash
# Prepara un entorno del Dev Log en una EC2 con Amazon Linux 2023:
# Postgres local + la app (systemd) + nginx como proxy. Se puede correr más de una vez.
#
# Cada entorno es independiente (código, rama, base de datos, SECRET_KEY y puerto):
#   sudo bash setup.sh prod til.com.ar        -> rama main,           puerto 8000, base devlog_prod
#   sudo bash setup.sh dev  dev.til.com.ar    -> rama feature/devlog, puerto 8001, base devlog_dev
#
# La rama y el puerto se pueden cambiar:  sudo BRANCH=otra PORT=8002 bash setup.sh dev dev.til.com.ar
# HTTPS va aparte (cuando el dominio ya apunte a la instancia): sudo bash https.sh <dominio> <email>
set -euo pipefail

ENV_NAME="${1:?Uso: sudo bash setup.sh prod|dev <dominio>}"
DOMAIN="${2:?Uso: sudo bash setup.sh prod|dev <dominio>}"
case "$ENV_NAME" in
  prod) DEFAULT_BRANCH=main;           DEFAULT_PORT=8000 ;;
  dev)  DEFAULT_BRANCH=feature/devlog; DEFAULT_PORT=8001 ;;
  *)    echo "El entorno tiene que ser 'prod' o 'dev'."; exit 1 ;;
esac
BRANCH="${BRANCH:-$DEFAULT_BRANCH}"
PORT="${PORT:-$DEFAULT_PORT}"
REPO="${REPO:-https://github.com/PedroMendoza19/MiniBlog.git}"
APP_USER=devlog
APP_DIR="/opt/devlog-$ENV_NAME"
SERVICE="devlog-$ENV_NAME"
DB_NAME="devlog_$ENV_NAME"
DB_USER="devlog_$ENV_NAME"

[ "$(id -u)" = 0 ] || { echo "Corré el script con sudo."; exit 1; }
step() { echo; echo "==> $*"; }
echo "Entorno $ENV_NAME: $DOMAIN · rama $BRANCH · puerto $PORT · base $DB_NAME"

step "Paquetes"
dnf install -y -q git nginx
dnf install -y -q python3.12 python3.12-pip || dnf install -y -q python3.11 python3.11-pip
PYTHON=$(command -v python3.12 || command -v python3.11)
dnf install -y -q postgresql16-server || dnf install -y -q postgresql15-server

step "Swap de 1 GB (las instancias chicas tienen poca RAM)"
if ! swapon --show | grep -q .; then
  [ -f /swapfile ] || { fallocate -l 1G /swapfile; chmod 600 /swapfile; mkswap /swapfile; }
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap defaults 0 0' >> /etc/fstab
fi

step "Postgres"
PGDATA=/var/lib/pgsql/data
[ -f "$PGDATA/PG_VERSION" ] || postgresql-setup --initdb
# Conexiones locales con contraseña (por defecto Amazon Linux usa "ident").
sed -i -E 's/^(host\s+all\s+all\s+(127\.0\.0\.1\/32|::1\/128)\s+)ident/\1scram-sha-256/' "$PGDATA/pg_hba.conf"
systemctl enable --now postgresql
systemctl reload postgresql

step "Código (rama $BRANCH)"
id "$APP_USER" &>/dev/null || useradd --system --no-create-home --home-dir /opt --shell /sbin/nologin "$APP_USER"
if [ ! -d "$APP_DIR/.git" ]; then
  install -d -o "$APP_USER" -g "$APP_USER" "$APP_DIR"
  sudo -u "$APP_USER" git clone --branch "$BRANCH" "$REPO" "$APP_DIR"
else
  sudo -u "$APP_USER" git -C "$APP_DIR" fetch -q origin
  sudo -u "$APP_USER" git -C "$APP_DIR" checkout -q "$BRANCH"
  sudo -u "$APP_USER" git -C "$APP_DIR" pull -q --ff-only origin "$BRANCH"
fi
[ -x "$APP_DIR/.venv/bin/python" ] || sudo -u "$APP_USER" "$PYTHON" -m venv "$APP_DIR/.venv"
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install -q --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

step "Base de datos y .env"
ENV_FILE="$APP_DIR/.env"
if [ ! -f "$ENV_FILE" ]; then
  DB_PASS=$("$PYTHON" -c "import secrets; print(secrets.token_urlsafe(24))")
  SECRET=$("$PYTHON" -c "import secrets; print(secrets.token_urlsafe(48))")
  sudo -u postgres psql -q -v ON_ERROR_STOP=1 <<EOF
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$DB_USER') THEN CREATE ROLE $DB_USER LOGIN; END IF;
END \$\$;
ALTER ROLE $DB_USER PASSWORD '$DB_PASS';
EOF
  sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 \
    || sudo -u postgres createdb -O "$DB_USER" "$DB_NAME"
  cat > "$ENV_FILE" <<EOF
APP_NAME=Dev Log ($ENV_NAME)
DATABASE_URL=postgresql://$DB_USER:$DB_PASS@127.0.0.1:5432/$DB_NAME
SECRET_KEY=$SECRET
EOF
  chown "$APP_USER:$APP_USER" "$ENV_FILE"; chmod 600 "$ENV_FILE"
else
  echo "Ya existe $ENV_FILE: no se toca (ni la contraseña de la base ni SECRET_KEY)."
fi

step "Servicio $SERVICE (systemd)"
cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=Dev Log ($ENV_NAME, $DOMAIN)
After=network.target postgresql.service
Requires=postgresql.service

[Service]
User=$APP_USER
WorkingDirectory=$APP_DIR
Environment=TZ=America/Argentina/Buenos_Aires
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $PORT --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable "$SERVICE"
systemctl restart "$SERVICE"

step "nginx"
NGINX_CONF="/etc/nginx/conf.d/$SERVICE.conf"
if [ -f "$NGINX_CONF" ] && grep -q "managed by Certbot" "$NGINX_CONF"; then
  echo "$NGINX_CONF ya tiene HTTPS (certbot): no se toca."
else
  SERVER_NAMES="$DOMAIN"
  [ "$ENV_NAME" = prod ] && SERVER_NAMES="$DOMAIN www.$DOMAIN"
  cat > "$NGINX_CONF" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $SERVER_NAMES;
    client_max_body_size 2m;

    location / {
        proxy_pass http://127.0.0.1:$PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF
fi
nginx -t
systemctl enable nginx
systemctl reload nginx 2>/dev/null || systemctl restart nginx

step "Comprobando"
for _ in $(seq 1 20); do curl -fs "http://127.0.0.1:$PORT/health" >/dev/null && break; sleep 1; done
if curl -fs -H "Host: $DOMAIN" http://127.0.0.1/health >/dev/null; then
  echo "Entorno $ENV_NAME andando. Cuando el DNS apunte a la instancia: http://$DOMAIN"
else
  echo "La app no responde. Mirá los logs con: sudo journalctl -u $SERVICE -n 50"
  exit 1
fi
