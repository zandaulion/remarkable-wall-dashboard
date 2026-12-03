#!/bin/sh
# Runs ON the reMarkable 2 after every wake (sleep hook) and on a timer while
# awake. Pulls the dashboard and, if it changed while the screen is asleep,
# taps the power key twice (wake, sleep) so xochitl redraws the sleep screen.
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
set -a; . "$DIR/env"; set +a

HOST="$(echo "$DASHBOARD_URL" | sed -E 's#^[a-z]+://([^/:]+).*#\1#')"

display_state() {
  journalctl -b -u xochitl --no-pager 2>/dev/null | grep "Changing display state" | tail -n 1 \
    | sed -E 's/.* to ([A-Za-z]+) .*/\1/'
}

# One short press of KEY_POWER (116) on the snvs power key: press, syn, release, syn.
tap_power() {
  printf '\000\000\000\000\000\000\000\000\001\000\164\000\001\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\001\000\164\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000\000' \
    > /dev/input/event0
}

on_usb_power() {
  for f in /sys/class/power_supply/*/status; do
    case "$(cat "$f" 2>/dev/null)" in Charging|Full) return 0 ;; esac
  done
  return 1
}

suspends() { cat /sys/power/suspend_stats/success 2>/dev/null || echo 0; }

if [ "${1:-}" != "--core" ]; then
  exec 9>/tmp/rm2-refresh.lock
  flock -n 9 || exit 0

  # xochitl re-suspends ~12 s after a timer wake, long before Wi-Fi is back.
  # Block sleep while downloading and redrawing; release it afterwards.
  # Started from the resume hook, logind still counts the sleep as running for
  # a moment and refuses new inhibitors ("...is already running"). Wait for
  # that to pass; xochitl only re-suspends ~12 s after the wake.
  n=0
  until systemd-inhibit --what=sleep --who=rm2-dashboard --mode=block true 2>/dev/null; do
    n=$((n + 1)); [ $n -ge 10 ] && break; sleep 1
  done
  systemd-inhibit --what=sleep --who=rm2-dashboard --why="Refreshing dashboard" \
    --mode=block "$0" --core

  # Let xochitl put the tablet to sleep: its sleepDelayTimer fires about once a
  # minute and is a wake-capable RTC alarm. Forcing suspend ourselves while it
  # is pending makes it wake the tablet again ~40 s later, in a loop.
  # Only force it if xochitl has not managed within 2 minutes.
  if [ "$(display_state)" = "DeepSleep" ] && ! on_usb_power; then
    before="$(suspends)"
    sleep 120
    if [ "$(suspends)" = "$before" ] && [ "$(display_state)" = "DeepSleep" ] && ! on_usb_power; then
      echo "still awake after 120 s; suspending"
      systemctl suspend
    fi
  fi
  exit 0
fi

# --core (runs under the sleep inhibitor):
# Wi-Fi is re-bound by sleep-wifi.sh after resume; give it up to 60 s
i=0
while [ $i -lt 30 ] && ! ping -c1 -W2 "$HOST" >/dev/null 2>&1; do
  i=$((i + 1)); sleep 2
done

"$DIR/rm2-pull-once.sh"
rc=$?
state="$(display_state)"
echo "pull rc=$rc display=$state wifi_wait=$((i * 2))s"

if [ $rc -eq 0 ] && [ "$state" = "DeepSleep" ]; then
  tap_power; sleep 4; tap_power; sleep 3
  echo "redrew sleep screen"
fi

BASE="${DASHBOARD_URL%/*}"
AUTH="Authorization: Bearer $DASHBOARD_TOKEN"

# Wake interval, adjustable on the server. A plain number, range-checked here.
if iv="$(wget -q -T 10 --header="$AUTH" -O - "$BASE/interval" 2>/dev/null)"; then
  case "$iv" in
    ''|*[!0-9]*) ;;
    *) if [ "$iv" -ge 300 ] && [ "$iv" -le 21600 ] && [ "$iv" != "$(cat "$DIR/interval" 2>/dev/null)" ]; then
         echo "$iv" > "$DIR/interval"; echo "wake interval now ${iv}s"
       fi ;;
  esac
fi

# Send our new log lines to the server (one-way; nothing comes back).
last="$(cat "$DIR/log.last" 2>/dev/null || echo 0)"
now="$(date +%s)"
LOG=/tmp/rm2-log.txt
{
  echo "battery=$(cat /sys/class/power_supply/max77818_battery/capacity 2>/dev/null)% $(cat /sys/class/power_supply/max77818_battery/status 2>/dev/null) uptime=$(cut -d' ' -f1 /proc/uptime)s"
  journalctl --since "@$last" -o short-iso --no-pager 2>/dev/null \
    | grep -E "rm2-dashboard|rm2-refresh|systemd-inhibit|PM: suspend|display state|Power key|Startup finished|Shutting down|Reboot|xochitl.service" \
    | grep -v "Pubkey auth" | tail -n 200
} > "$LOG"
if wget -q -T 15 --header="$AUTH" --post-file="$LOG" -O /dev/null "$BASE/log" 2>/dev/null; then
  echo "$now" > "$DIR/log.last"
fi
rm -f "$LOG"

exit 0
