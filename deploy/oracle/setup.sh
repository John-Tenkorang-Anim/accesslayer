#!/usr/bin/env bash
# Set up the AccessLayer API on an Oracle Cloud "Always Free" Ubuntu server.
#
# Run it from the copy of the repository on the server:
#
#   sudo deploy/oracle/setup.sh                    # address: <ip>.sslip.io
#   sudo deploy/oracle/setup.sh api.example.org    # or your own domain
#
# It installs Python packages and Caddy, runs the API as a service that
# restarts by itself, and serves it over HTTPS (Caddy gets the certificate).
# Running it again is safe: it keeps the settings and data already there.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run this with sudo: sudo $0 $*" >&2
  exit 1
fi

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
API_DIR="$APP_DIR/services/api"
RUN_AS="${SUDO_USER:-ubuntu}"
DATA_DIR=/var/lib/accesslayer
ENV_FILE=/etc/accesslayer/accesslayer.env
PORT=8000

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

# --- Address ---------------------------------------------------------------------------
DOMAIN="${1:-}"
if [[ -z "$DOMAIN" ]]; then
  IP="$(curl -fsS --max-time 10 https://api.ipify.org)"
  # sslip.io answers <a-b-c-d>.sslip.io with a.b.c.d: an address with HTTPS and no domain to buy.
  DOMAIN="${IP//./-}.sslip.io"
fi
say "Setting up AccessLayer at https://$DOMAIN"

# --- System packages -------------------------------------------------------------------
say "Installing system packages…"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
# libgl1 and libglib2.0-0 are needed by OpenCV, which text recognition uses.
apt-get install -y -q python3 python3-venv python3-dev git curl sqlite3 caddy libgl1 libglib2.0-0

# --- Python environment ----------------------------------------------------------------
say "Installing AccessLayer (a few minutes the first time)…"
chown -R "$RUN_AS:$RUN_AS" "$APP_DIR"
sudo -u "$RUN_AS" bash -c "
  set -e
  cd '$API_DIR'
  [[ -d .venv ]] || python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -e '.[ocr]'
  # Fetch the text-recognition models now rather than on the first upload.
  .venv/bin/python -c 'from rapidocr import RapidOCR; RapidOCR()' >/dev/null 2>&1 || true
"

# --- Settings (kept if they already exist) ---------------------------------------------
mkdir -p "$DATA_DIR" /etc/accesslayer
chown "$RUN_AS:$RUN_AS" "$DATA_DIR"
chmod 700 "$DATA_DIR"
if [[ ! -f "$ENV_FILE" ]]; then
  say "Writing settings to $ENV_FILE…"
  umask 077
  cat > "$ENV_FILE" <<SETTINGS
# AccessLayer settings. After a change: sudo systemctl restart accesslayer
ACCESSLAYER_DATA_DIR=$DATA_DIR
# Asked for on the Settings page before the AI connection can change.
ACCESSLAYER_ADMIN_TOKEN=$(openssl rand -hex 24)
# Only accounts you create (sudo accesslayer-user create EMAIL).
# Set to true to let anyone sign up.
ACCESSLAYER_ALLOW_SIGNUP=false
# The web app's address, once it is on Vercel (the API's front page links to it).
# ACCESSLAYER_WEB_URL=https://your-site.vercel.app
SETTINGS
fi

# --- The service -----------------------------------------------------------------------
say "Starting the API service…"
cat > /etc/systemd/system/accesslayer.service <<UNIT
[Unit]
Description=AccessLayer API and document worker
After=network-online.target
Wants=network-online.target

[Service]
User=$RUN_AS
WorkingDirectory=$API_DIR
EnvironmentFile=$ENV_FILE
# Only Caddy (on this machine) talks to the API; it says who the visitor is.
ExecStart=$API_DIR/.venv/bin/uvicorn accesslayer.api.app:app --host 127.0.0.1 --port $PORT --proxy-headers --forwarded-allow-ips 127.0.0.1
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
UNIT

# accesslayer-user, run with the service's settings and as its user.
cat > /usr/local/bin/accesslayer-user <<WRAPPER
#!/bin/sh
# Manage AccessLayer accounts: sudo accesslayer-user create|password|list
set -a; . $ENV_FILE; set +a
exec runuser -u $RUN_AS -- $API_DIR/.venv/bin/accesslayer-user "\$@"
WRAPPER
chmod 755 /usr/local/bin/accesslayer-user

systemctl daemon-reload
systemctl enable --now accesslayer
systemctl restart accesslayer

# --- HTTPS -----------------------------------------------------------------------------
say "Configuring HTTPS…"
cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
	encode gzip
	request_body {
		max_size 60MB
	}
	reverse_proxy 127.0.0.1:$PORT
}
CADDY
systemctl enable caddy
systemctl reload caddy || systemctl restart caddy

# Oracle's Ubuntu images block incoming connections except SSH. Open web ports.
for port in 80 443; do
  iptables -C INPUT -p tcp --dport "$port" -m state --state NEW -j ACCEPT 2>/dev/null ||
    iptables -I INPUT -p tcp --dport "$port" -m state --state NEW -j ACCEPT
done
if command -v netfilter-persistent >/dev/null; then netfilter-persistent save >/dev/null; fi

# --- Check -----------------------------------------------------------------------------
say "Checking…"
for _ in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && break
  sleep 2
done
curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null || {
  echo "The API did not start. See: sudo journalctl -u accesslayer -n 50" >&2
  exit 1
}
if curl -fsS --max-time 60 "https://$DOMAIN/health" >/dev/null 2>&1; then
  HTTPS_OK="yes"
else
  HTTPS_OK="no"
fi

TOKEN="$(grep '^ACCESSLAYER_ADMIN_TOKEN=' "$ENV_FILE" | cut -d= -f2)"
cat <<DONE

AccessLayer's API is running.

  Address:      https://$DOMAIN
  Admin token:  $TOKEN   (for the Settings page; also in $ENV_FILE)
DONE
if [[ $HTTPS_OK == no ]]; then
  cat <<DONE

  HTTPS is not answering yet. Check that ports 80 and 443 are open in the
  Oracle console (step 2 of deploy/oracle/README.md), then wait a minute.
DONE
fi
cat <<DONE

Next:
  1. Create your account:   sudo accesslayer-user create you@example.org
  2. On Vercel, set API_URL=https://$DOMAIN and deploy apps/web.
  3. Put the Vercel address in $ENV_FILE (ACCESSLAYER_WEB_URL),
     then: sudo systemctl restart accesslayer
DONE
