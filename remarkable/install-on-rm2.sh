#!/usr/bin/env bash
# Install the dashboard refresh onto a reMarkable 2 over SSH (USB: root@10.11.99.1).
#
#   DASHBOARD_TOKEN=<token> ./remarkable/install-on-rm2.sh root@10.11.99.1 "http://<server-lan-ip>:8119/dashboard.png" [interval_sec=1800]
#
# What it installs:
#   /home/root/rm2-dashboard/{env,rm2-pull-once.sh,rm2-refresh.sh}
#   /lib/systemd/system-sleep/rm2-dashboard        arms the RTC before sleep, refreshes after wake
#   /etc/systemd/system/rm2-dashboard-refresh.{service,timer}   refresh; the timer covers awake/charging time
#
# Firmware updates replace the root partition and remove the hook and units: re-run this afterwards.
# Uninstall: ./remarkable/install-on-rm2.sh root@10.11.99.1 --uninstall
set -euo pipefail

TARGET="${1:-}"
URL="${2:-}"
INTERVAL="${3:-1800}"
TOKEN="${DASHBOARD_TOKEN:-}"
D=/home/root/rm2-dashboard

if [[ -n "$TARGET" && "$URL" == "--uninstall" ]]; then
  ssh "$TARGET" 'systemctl disable --now rm2-dashboard-refresh.timer 2>/dev/null; \
    rm -f /lib/systemd/system-sleep/rm2-dashboard /etc/systemd/system/rm2-dashboard-refresh.*; \
    systemctl daemon-reload; echo 0 > /sys/class/rtc/rtc0/wakealarm; \
    [ -f /usr/share/remarkable/suspended.png.bak ] && cp /usr/share/remarkable/suspended.png.bak /usr/share/remarkable/suspended.png; \
    echo uninstalled'
  exit 0
fi

if [[ -z "$TARGET" || -z "$URL" || -z "$TOKEN" ]]; then
  echo "Usage: DASHBOARD_TOKEN=<token> $0 root@<rm2-ip> \"<dashboard.png URL>\" [interval_sec=1800]" >&2
  echo "       $0 root@<rm2-ip> --uninstall" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

ssh "$TARGET" "mkdir -p $D"
scp -q "$ROOT/remarkable/rm2-pull-once.sh" "$ROOT/remarkable/rm2-refresh.sh" "$TARGET:$D/"
scp -q "$ROOT/remarkable/rm2-dashboard-sleep-hook" "$TARGET:/lib/systemd/system-sleep/rm2-dashboard"
ssh "$TARGET" "chmod 700 $D/*.sh && chmod 755 /lib/systemd/system-sleep/rm2-dashboard && rm -f $D/rm2-pull-loop.sh"

# Token travels over ssh stdin, never on a command line
printf 'DASHBOARD_URL=%s\nDASHBOARD_TOKEN=%s\nINTERVAL_SEC=%s\n' "$URL" "$TOKEN" "$INTERVAL" \
  | ssh "$TARGET" "umask 077; cat > $D/env"

ssh "$TARGET" 'cat > /etc/systemd/system/rm2-dashboard-refresh.service' <<EOF
[Unit]
Description=Refresh reMarkable 2 dashboard sleep screen
After=network-online.target

[Service]
Type=oneshot
ExecStart=$D/rm2-refresh.sh
TimeoutStartSec=180
# Each wake restarts the refresh, which stops the previous run's post-sleep wait: not a failure
SuccessExitStatus=SIGTERM
EOF

ssh "$TARGET" 'cat > /etc/systemd/system/rm2-dashboard-refresh.timer' <<EOF
[Unit]
Description=Refresh reMarkable 2 dashboard while awake

[Timer]
OnBootSec=1min
OnUnitActiveSec=${INTERVAL}s

[Install]
WantedBy=timers.target
EOF

ssh "$TARGET" 'systemctl disable --now rm2-dashboard.service rm2-dashboard.timer 2>/dev/null; \
  rm -f /etc/systemd/system/rm2-dashboard.service /etc/systemd/system/rm2-dashboard.timer; \
  systemctl daemon-reload && systemctl enable --now rm2-dashboard-refresh.timer'
echo "Installed on $TARGET (refresh every ${INTERVAL}s)."
