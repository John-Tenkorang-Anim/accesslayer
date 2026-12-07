#!/usr/bin/env bash
# Copy the database and every document into one dated archive.
#
#   sudo deploy/oracle/backup.sh            # writes /var/backups/accesslayer-<date>.tar.gz
#
# Safe while AccessLayer runs: the database is copied with SQLite's own backup.
set -euo pipefail

DATA_DIR=/var/lib/accesslayer
OUT_DIR=/var/backups
STAMP="$(date +%Y-%m-%d-%H%M)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

sqlite3 "$DATA_DIR/accesslayer.db" ".backup '$WORK/accesslayer.db'"
tar -czf "$OUT_DIR/accesslayer-$STAMP.tar.gz" \
  -C "$WORK" accesslayer.db \
  -C "$DATA_DIR" --exclude=accesslayer.db --exclude='accesslayer.db-*' .
chmod 600 "$OUT_DIR/accesslayer-$STAMP.tar.gz"
# Run with sudo, the archive belongs to you, so scp can fetch it.
if [[ -n "${SUDO_USER:-}" ]]; then chown "$SUDO_USER" "$OUT_DIR/accesslayer-$STAMP.tar.gz"; fi
# Keep the last 7.
ls -1t "$OUT_DIR"/accesslayer-*.tar.gz | tail -n +8 | xargs -r rm --
echo "$OUT_DIR/accesslayer-$STAMP.tar.gz"
