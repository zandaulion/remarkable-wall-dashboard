#!/usr/bin/env bash
# Copy the freshly rendered PNG to the machine that serves it on the home LAN.
# Runs after every render (ExecStartPost). PUSH_TARGET comes from the env file,
# e.g. PUSH_TARGET=myhost:rm2-dashboard/output   (ssh host alias : remote dir)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PNG="$ROOT/output/dashboard.png"
# One-machine setups do not push anywhere.
[ -n "${PUSH_TARGET:-}" ] || exit 0
HOST="${PUSH_TARGET%%:*}"
DIR="${PUSH_TARGET#*:}"

# Upload to a temp name, then rename, so the server never serves a partial file.
ssh -T -o BatchMode=yes -o ConnectTimeout=15 "$HOST" \
  "mkdir -p '$DIR' && cat > '$DIR/dashboard.png.tmp' && mv '$DIR/dashboard.png.tmp' '$DIR/dashboard.png'" \
  < "$PNG"
