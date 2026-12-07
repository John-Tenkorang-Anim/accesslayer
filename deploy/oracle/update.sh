#!/usr/bin/env bash
# After copying a new version of the code to the server: install and restart.
#
#   sudo deploy/oracle/update.sh
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run this with sudo: sudo $0" >&2
  exit 1
fi
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_AS="${SUDO_USER:-ubuntu}"

chown -R "$RUN_AS:$RUN_AS" "$APP_DIR"
sudo -u "$RUN_AS" bash -c "cd '$APP_DIR/services/api' && .venv/bin/pip install -q -e '.[ocr]'"
systemctl restart accesslayer
for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "Updated and running."
    exit 0
  fi
  sleep 2
done
echo "The API did not come back. See: sudo journalctl -u accesslayer -n 50" >&2
exit 1
