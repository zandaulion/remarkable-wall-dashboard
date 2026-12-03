#!/bin/sh
# Run this ON the reMarkable 2 to pull the latest PNG from the home-LAN server
# and install it as the sleep screen (firmware 3.x). xochitl re-reads the file
# every time it goes to sleep, so no restart is needed.
# Exit codes: 0 = new image installed, 3 = unchanged, other = error.
#
# Usage on rM2 (normally via the env file written by install-on-rm2.sh):
#   DASHBOARD_URL="http://<server-lan-ip>:8119/dashboard.png" DASHBOARD_TOKEN=... ./rm2-pull-once.sh
set -eu

URL="${DASHBOARD_URL:?Set DASHBOARD_URL to your dashboard.png URL}"
TOKEN="${DASHBOARD_TOKEN:?Set DASHBOARD_TOKEN}"
TMP="/tmp/dashboard.png.new"
DEST="/usr/share/remarkable/suspended.png"
BAK="/usr/share/remarkable/suspended.png.bak"

# Keep an original backup once
if [ ! -f "$BAK" ]; then
  cp "$DEST" "$BAK"
fi

# The token goes in a header, never in the URL. Abort cleanly on any error.
rm -f "$TMP"
if command -v curl >/dev/null 2>&1; then
  curl -fsS --max-time 25 -H "Authorization: Bearer $TOKEN" -o "$TMP" "$URL"
else
  wget -q -T 25 --header="Authorization: Bearer $TOKEN" -O "$TMP" "$URL"
fi

# Refuse anything that is not a PNG (e.g. an error page)
# (BusyBox on the rM2 has no `head -c` or `od -A`; bytes 2-4 of a PNG are "PNG")
if [ "$(dd if="$TMP" bs=1 skip=1 count=3 2>/dev/null)" != "PNG" ]; then
  echo "Downloaded file is not a PNG; keeping the current sleep screen." >&2
  rm -f "$TMP"
  exit 1
fi

if cmp -s "$TMP" "$DEST" 2>/dev/null; then
  rm -f "$TMP"
  exit 3
fi

# /tmp is tmpfs, so copy then rename within the destination filesystem
cp "$TMP" "$DEST.new" && mv "$DEST.new" "$DEST"
rm -f "$TMP"
