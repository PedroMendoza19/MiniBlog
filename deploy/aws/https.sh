#!/usr/bin/env bash
# Saca el certificado HTTPS gratis (Let's Encrypt) y deja programada la renovación.
# Correlo cuando el dominio (y www) ya apunten a la IP de la instancia.
#
# Uso:  sudo bash https.sh tudominio.com [tu@email.com]
#       (sin email funciona igual, pero Let's Encrypt no te avisa si un certificado está por vencer)
set -euo pipefail

DOMAIN="${1:?Uso: sudo bash https.sh tudominio.com [tu@email.com]}"
EMAIL="${2:-}"
[ "$(id -u)" = 0 ] || { echo "Corré el script con sudo."; exit 1; }

PYTHON=$(command -v python3.12 || command -v python3.11 || command -v python3)
if [ ! -x /opt/certbot/bin/certbot ]; then
  dnf install -y -q augeas-libs
  "$PYTHON" -m venv /opt/certbot
  /opt/certbot/bin/pip install -q --upgrade pip
  /opt/certbot/bin/pip install -q certbot certbot-nginx
  ln -sf /opt/certbot/bin/certbot /usr/local/bin/certbot
fi

DOMAINS=(-d "$DOMAIN")
if getent hosts "www.$DOMAIN" >/dev/null; then DOMAINS+=(-d "www.$DOMAIN"); fi

if [ -n "$EMAIL" ]; then CONTACT=(-m "$EMAIL"); else CONTACT=(--register-unsafely-without-email); fi
certbot --nginx "${DOMAINS[@]}" --non-interactive --agree-tos "${CONTACT[@]}" --redirect

# Renovación automática dos veces por día (certbot solo renueva si faltan < 30 días).
cat > /etc/systemd/system/certbot-renew.service <<'EOF'
[Unit]
Description=Renovar certificados de Let's Encrypt

[Service]
Type=oneshot
ExecStart=/opt/certbot/bin/certbot renew --quiet --deploy-hook "systemctl reload nginx"
EOF
cat > /etc/systemd/system/certbot-renew.timer <<'EOF'
[Unit]
Description=Renovar certificados de Let's Encrypt dos veces por día

[Timer]
OnCalendar=*-*-* 03,15:00:00
RandomizedDelaySec=1h
Persistent=true

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now certbot-renew.timer

echo "Listo: https://$DOMAIN"
