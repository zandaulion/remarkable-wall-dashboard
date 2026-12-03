#!/usr/bin/env bash
# Push output/dashboard.png to a reMarkable 2 over SSH and refresh its sleep screen.
# Usage:
#   ./remarkable/push-ssh.sh root@10.11.99.1
#   ./remarkable/push-ssh.sh root@remarkable.local
set -euo pipefail

TARGET="${1:-${RM2_HOST:-}}"
if [[ -z "$TARGET" ]]; then
  echo "Usage: $0 root@<remarkable-ip-or-host>" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PNG="$ROOT/output/dashboard.png"
if [[ ! -f "$PNG" ]]; then
  echo "Dashboard PNG not found at $PNG. Run ./render.py first." >&2
  exit 1
fi

# Backup stock suspended.png once, copy new image, and restart xochitl so firmware 3.x reloads it.
ssh "$TARGET" 'test -f /usr/share/remarkable/suspended.png.bak || cp /usr/share/remarkable/suspended.png /usr/share/remarkable/suspended.png.bak'
scp -q "$PNG" "$TARGET:/tmp/dashboard.png"
ssh "$TARGET" 'mv /tmp/dashboard.png /usr/share/remarkable/suspended.png && systemctl restart xochitl'
echo "Pushed dashboard.png to $TARGET and restarted xochitl."
