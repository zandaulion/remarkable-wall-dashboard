#!/usr/bin/env bash
# One-machine install for Debian, Ubuntu and Raspberry Pi OS (64-bit).
#
#   ./install.sh                 install, render every 15 minutes, serve on your LAN
#   ./install.sh --no-service    set everything up but do not install the systemd service
#   ./install.sh --lan-ip 192.168.1.20 --port 8119
#
# Safe to run again: existing config.yaml, token and env file are kept.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_DIR="$HOME/.config/remarkable-dashboard"
ENV_FILE="$ENV_DIR/env"
SERVICE=remarkable-wall-dashboard
PORT=8119
LAN_IP=""
WITH_SERVICE=1

while [ $# -gt 0 ]; do
  case "$1" in
    --no-service) WITH_SERVICE=0 ;;
    --lan-ip) LAN_IP="${2:?}"; shift ;;
    --port) PORT="${2:?}"; shift ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
  shift
done

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
SUDO=""
[ "$(id -u)" -eq 0 ] || SUDO="sudo"

# --- system packages -----------------------------------------------------------
. /etc/os-release
say "1/5  System packages ($PRETTY_NAME)"
pkgs="python3 python3-venv fonts-dejavu-core fonts-cantarell iproute2"
chrome_from_apt=0
case "${ID:-}" in
  debian|raspbian) pkgs="$pkgs chromium"; chrome_from_apt=1 ;;   # real .deb, all architectures
  ubuntu) pkgs="$pkgs libatomic1" ;;  # Ubuntu's chromium is a snap; the headless shell comes from Playwright below
  *) pkgs="$pkgs libatomic1"; echo "Untested distribution '${ID:-?}'; continuing as Ubuntu would." ;;
esac
$SUDO apt-get update -qq
# shellcheck disable=SC2086
$SUDO apt-get install -y -qq --no-install-recommends $pkgs >/dev/null
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Python 3.9+ is needed." >&2; exit 1; }

# --- Python environment ----------------------------------------------------------
say "2/5  Python environment ($ROOT/.venv)"
python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/pip" install -q --upgrade pip
"$ROOT/.venv/bin/pip" install -q -r "$ROOT/requirements.txt"
CHROME_BIN=""
if [ "$chrome_from_apt" -eq 1 ]; then
  CHROME_BIN="$(command -v chromium)"
else
  "$ROOT/.venv/bin/pip" install -q playwright
  PLAYWRIGHT_BROWSERS_PATH="$ROOT/.browsers" "$ROOT/.venv/bin/python" -m playwright install-deps chromium-headless-shell >/dev/null 2>&1 \
    || $SUDO env PATH="$PATH" PLAYWRIGHT_BROWSERS_PATH="$ROOT/.browsers" "$ROOT/.venv/bin/python" -m playwright install-deps chromium-headless-shell
  PLAYWRIGHT_BROWSERS_PATH="$ROOT/.browsers" "$ROOT/.venv/bin/python" -m playwright install chromium-headless-shell
  CHROME_BIN="$(find "$ROOT/.browsers" -type f -name chrome-headless-shell | head -n 1)"
fi
[ -x "$CHROME_BIN" ] || { echo "Could not find Chromium after installing it." >&2; exit 1; }

# --- configuration ---------------------------------------------------------------
say "3/5  Configuration"
if [ ! -f "$ROOT/config.yaml" ]; then
  cp "$ROOT/config.example.yaml" "$ROOT/config.yaml"
  echo "Created config.yaml from config.example.yaml: set your time zone and coordinates."
else
  echo "Keeping your config.yaml."
fi

if [ -z "$LAN_IP" ]; then
  LAN_IP="$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n 1)"
fi
[ -n "$LAN_IP" ] || { echo "Could not detect this machine's LAN address; pass --lan-ip." >&2; exit 1; }

mkdir -p "$ENV_DIR" && chmod 700 "$ENV_DIR"
touch "$ENV_FILE" && chmod 600 "$ENV_FILE"
set_env() {  # set_env KEY VALUE, keeping an existing value
  grep -q "^$1=" "$ENV_FILE" || printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
}
set_env DASHBOARD_TOKEN "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
set_env LISTEN_HOST "$LAN_IP"
set_env CHROME_BIN "$CHROME_BIN"
set_env CALENDAR_ICS_URLS ""
echo "Settings in $ENV_FILE (token, LAN address, calendar links)."

# --- first render ------------------------------------------------------------------
say "4/5  Test render"
mkdir -p "$ROOT/output"
( set -a; . "$ENV_FILE"; set +a; cd "$ROOT" && .venv/bin/python render.py >/dev/null 2>&1 ) \
  && echo "OK: $ROOT/output/dashboard.png" \
  || echo "The test render failed; run '.venv/bin/python render.py' to see why. Continuing."

# --- service ---------------------------------------------------------------------------
say "5/5  Service"
RUN_CMD="$ROOT/.venv/bin/python $ROOT/serve.py --host $LAN_IP --port $PORT --render-every 15m"
if [ "$WITH_SERVICE" -eq 1 ] && command -v systemctl >/dev/null && [ -d /run/systemd/system ]; then
  unit="$(mktemp)"
  cat > "$unit" <<EOF
[Unit]
Description=reMarkable wall dashboard (render every 15 min, serve on the LAN)
After=network-online.target
Wants=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$ROOT
EnvironmentFile=$ENV_FILE
ExecStart=$RUN_CMD
Restart=always
RestartSec=10
MemoryMax=800M
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF
  $SUDO install -m 644 "$unit" "/etc/systemd/system/$SERVICE.service"
  rm -f "$unit"
  $SUDO systemctl daemon-reload
  $SUDO systemctl enable --now "$SERVICE" >/dev/null
  sleep 2
  systemctl is-active --quiet "$SERVICE" && echo "Service '$SERVICE' is running." \
    || echo "The service did not start: journalctl -u $SERVICE"
else
  echo "No service installed. Start it yourself with:"
  echo "  set -a; . $ENV_FILE; set +a; $RUN_CMD"
fi

cat <<EOF

Done.

  Preview in a browser on your LAN:
    http://$LAN_IP:$PORT/preview?token=\$(grep ^DASHBOARD_TOKEN= $ENV_FILE | cut -d= -f2)

  Next:
    1. Edit $ROOT/config.yaml (time zone, coordinates), add calendars in $ENV_FILE,
       then: sudo systemctl restart $SERVICE
    2. Install on the reMarkable 2 (USB cable, see README "Install on the reMarkable 2"):
       DASHBOARD_TOKEN=\$(grep ^DASHBOARD_TOKEN= $ENV_FILE | cut -d= -f2) \\
         $ROOT/remarkable/install-on-rm2.sh root@10.11.99.1 "http://$LAN_IP:$PORT/dashboard.png" 1800
EOF
