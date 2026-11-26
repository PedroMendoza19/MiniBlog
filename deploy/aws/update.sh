#!/usr/bin/env bash
# Baja lo último de la rama del entorno y reinicia la app (las migraciones corren solas al arrancar).
#
# Uso (en la instancia):  sudo bash /opt/devlog-prod/deploy/aws/update.sh prod
#                         sudo bash /opt/devlog-prod/deploy/aws/update.sh dev
set -euo pipefail
ENV_NAME="${1:?Uso: sudo bash update.sh prod|dev}"
APP_DIR="/opt/devlog-$ENV_NAME"
SERVICE="devlog-$ENV_NAME"
[ "$(id -u)" = 0 ] || { echo "Corré el script con sudo."; exit 1; }
[ -d "$APP_DIR/.git" ] || { echo "No existe $APP_DIR: corré primero setup.sh $ENV_NAME <dominio>."; exit 1; }

BRANCH=$(sudo -u devlog git -C "$APP_DIR" rev-parse --abbrev-ref HEAD)
sudo -u devlog git -C "$APP_DIR" pull -q --ff-only origin "$BRANCH"
sudo -u devlog "$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"
systemctl restart "$SERVICE"

PORT=$(grep -oP -- '--port \K[0-9]+' "/etc/systemd/system/$SERVICE.service")
for _ in $(seq 1 20); do
  curl -fs "http://127.0.0.1:$PORT/health" >/dev/null && {
    echo "$ENV_NAME actualizado a $(sudo -u devlog git -C "$APP_DIR" log -1 --format='%h %s')"; exit 0; }
  sleep 1
done
echo "La app no responde. Mirá los logs con: sudo journalctl -u $SERVICE -n 50"; exit 1
