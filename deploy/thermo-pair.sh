#!/usr/bin/env bash
# Register this dashboard as a device of the thermostat app, using an invite.
#
#   ./deploy/thermo-pair.sh <invite-code> [thermostat-api-url]
#
# Create the invite in the thermostat's invite console (or `admin.sh invite`).
# The device token is written to the dashboard env file and never printed.
# To unpair, revoke the device in the thermostat's invite console.
set -euo pipefail

CODE="${1:?usage: $0 <invite-code> [api-url, default http://127.0.0.1:8093]}"
API="${2:-http://127.0.0.1:8093}"
ENV_FILE="${DASHBOARD_ENV:-$HOME/.config/remarkable-dashboard/env}"

TOKEN="$(python3 - "$API" "$CODE" <<'EOF'
import json, re, sys, urllib.request, urllib.error
api, code = sys.argv[1], sys.argv[2]
req = urllib.request.Request(api + "/api/invites/redeem", method="POST",
                             data=json.dumps({"code": code}).encode(),
                             headers={"Content-Type": "application/json"})
try:
    resp = urllib.request.urlopen(req, timeout=15)
except urllib.error.HTTPError as e:
    sys.exit(f"Invite refused ({e.code}): {e.read().decode(errors='replace')[:200]}")
m = re.search(r"th_device=([^;]+)", resp.headers.get("Set-Cookie", ""))
if not m:
    sys.exit("Redeemed, but no device token came back.")
print(m.group(1))
EOF
)"

mkdir -p "$(dirname "$ENV_FILE")"
touch "$ENV_FILE"
chmod 600 "$ENV_FILE"
tmp="$(mktemp)"
grep -v -E '^(THERMO_API|THERMO_DEVICE_TOKEN)=' "$ENV_FILE" > "$tmp" || true
printf 'THERMO_API=%s\nTHERMO_DEVICE_TOKEN=%s\n' "$API" "$TOKEN" >> "$tmp"
install -m 600 "$tmp" "$ENV_FILE"
rm -f "$tmp"

# Check it works, without printing the token
python3 - "$API" "$ENV_FILE" <<'EOF'
import json, sys, urllib.request
api, env = sys.argv[1], sys.argv[2]
tok = next(l.split("=", 1)[1] for l in open(env) if l.startswith("THERMO_DEVICE_TOKEN="))
req = urllib.request.Request(api + "/api/now", headers={"Cookie": "th_device=" + tok.strip()})
now = json.load(urllib.request.urlopen(req, timeout=15))
print(f"Paired: the thermostat returned {len(now['readings'])} current readings.")
EOF
