#!/usr/bin/env bash
# From your computer: copy the API to the server, then set it up or update it.
#
#   deploy/oracle/push.sh ubuntu@203.0.113.7            # first time: runs setup.sh
#   deploy/oracle/push.sh ubuntu@203.0.113.7 api.example.org   # with your own domain
#   deploy/oracle/push.sh ubuntu@203.0.113.7            # later: runs update.sh
#
# Only the API's code and these scripts are copied: never your local documents
# (.data), virtual environments, .env files or anything under apps/web.
set -euo pipefail

SERVER="${1:?Usage: deploy/oracle/push.sh ubuntu@SERVER_IP [domain]}"
DOMAIN="${2:-}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REMOTE_DIR=accesslayer

cd "$ROOT"
ssh "$SERVER" "mkdir -p $REMOTE_DIR"
rsync -az --delete \
  --exclude '.venv/' --exclude '__pycache__/' --exclude '*.egg-info/' \
  --exclude '.pytest_cache/' --exclude '.ruff_cache/' --exclude '.env' --exclude '.env.*' \
  --exclude '.data/' \
  services deploy "$SERVER:$REMOTE_DIR/"

if ssh "$SERVER" "systemctl is-enabled accesslayer >/dev/null 2>&1"; then
  ssh -t "$SERVER" "sudo $REMOTE_DIR/deploy/oracle/update.sh"
else
  ssh -t "$SERVER" "sudo $REMOTE_DIR/deploy/oracle/setup.sh $DOMAIN"
fi
