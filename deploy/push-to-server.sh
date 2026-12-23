#!/usr/bin/env bash
# Copy the freshly rendered PNG to the machine that serves it on the home LAN.
# Runs after every render (ExecStartPost). PUSH_TARGET comes from the env file,
# e.g. PUSH_TARGET=myhost:rm2-dashboard/output   (ssh host alias : remote dir)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${DASHBOARD_OUTPUT_DIR:-$ROOT/output}"
PNG="$OUT/dashboard.png"
# One-machine setups do not push anywhere.
[ -n "${PUSH_TARGET:-}" ] || exit 0
HOST="${PUSH_TARGET%%:*}"
DIR="${PUSH_TARGET#*:}"

# Upload to a temp name, then rename, so the server never serves a partial file.
ssh -T -o BatchMode=yes -o ConnectTimeout=15 "$HOST" \
  "mkdir -p '$DIR' && cat > '$DIR/dashboard.png.tmp' && mv '$DIR/dashboard.png.tmp' '$DIR/dashboard.png'" \
  < "$PNG"

# Bring the tablet's last reported status (battery) back for the next render.
# The LAN server only listens on its LAN address, so ask it from its own side.
REMOTE_ENV="${REMOTE_ENV:-.config/rm2-dashboard/env}"
ssh -T -o BatchMode=yes -o ConnectTimeout=15 "$HOST" \
  "set -a; . '$REMOTE_ENV' 2>/dev/null; set +a; curl -fsS -m 10 -H \"Authorization: Bearer \$DASHBOARD_TOKEN\" http://\$LISTEN_HOST:8119/tablet" \
  > "$OUT/tablet.json.tmp" 2>/dev/null \
  && mv "$OUT/tablet.json.tmp" "$OUT/tablet.json" \
  || rm -f "$OUT/tablet.json.tmp"
