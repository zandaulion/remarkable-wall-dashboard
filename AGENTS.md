# Notes for AI agents

You are setting up or changing **remarkable-wall-dashboard**: a machine on the user's LAN
renders a 1404×1872 grayscale PNG every 15 minutes and serves it. A reMarkable 2 wakes on an
RTC alarm, downloads the PNG as its sleep screen, and sleeps again. Read `README.md` first.
This file adds what goes wrong when the README is followed without context.

## Setting it up

Do these yourself, in order:

1. `./install.sh` on Debian, Ubuntu or Raspberry Pi OS 64-bit. Add `--no-service` where
   there is no systemd. The installer can be re-run and keeps the user's settings. The Docker
   alternative is in the README.
2. Edit `config.yaml`: `display.timezone` and the `lat`/`lon` of each location. Ask the user
   for their town or a nearby landmark. Do not guess their home from other data.
3. Check the setup:
   - `./render.py --demo`: invented data, no network;
   - `python -m unittest discover -s tests -t .`;
   - `systemctl status remarkable-wall-dashboard`;
   - the preview URL that `install.sh` printed.
4. After any config change: `sudo systemctl restart remarkable-wall-dashboard`.

**Stop and ask the user for these.** Never work around them:

- **sudo,** when you are not root.
- **The USB cable.** The tablet accepts SSH only over USB (`root@10.11.99.1`) until
  `rm-ssh-over-wlan on` is run, and you should not run it unasked.
- **The tablet's root password.** It is shown on the tablet at Settings → About → Copyrights
  and licenses, bottom of "GPLv3 Compliance". The user runs `ssh-copy-id root@10.11.99.1`
  with it.
- **Calendar links.** Google's "Secret address in iCal format" works like a password. The user
  writes it into the env file themselves (`CALENDAR_ICS_URLS`). Never ask them to paste it
  into chat.
- **The thermostat invite code.** The user creates it in the thermostat's invite console.
  Then you or they run `deploy/thermo-pair.sh <code>`. Never use the thermostat's admin token.

Then install on the tablet with the command `install.sh` printed:

```bash
DASHBOARD_TOKEN=<from the env file> ./remarkable/install-on-rm2.sh root@10.11.99.1 "http://<lan-ip>:8119/dashboard.png" 1800
```

Ask the user to unplug the tablet and press the power button. Within the interval, the
server log should show `GET /dashboard.png` from the tablet's address.

## Hard rules

- Never commit, print or paste:
  - `config.yaml` or env files;
  - `DASHBOARD_TOKEN` or `THERMO_DEVICE_TOKEN`;
  - calendar URLs;
  - rendered images from `output/`, which show the user's agenda and which homes are empty.
- Never expose port 8119 to the internet: no port forwarding, tunnels or reverse proxies.
  The tablet only needs the LAN.
- **The tablet runs nothing it downloads.** It fetches a PNG, checks the PNG signature and
  copies it. Keep it that way: no remote commands and no scripts fetched from the server.
  The only things it reads are the PNG and a range-checked number (`/interval`).
- **Never force a suspend on the tablet** (`systemctl suspend`, `echo mem > /sys/power/state`).
  xochitl's sleep timer is a wake-capable RTC alarm, so a forced suspend makes the tablet wake
  again about 40 s later, in a loop. The only forced suspend is the existing fallback after 120 s.
- **Test renders must use their own cache.** Widgets fall back to `cache/` when a source
  fails, so demo or test data written there ends up on the user's wall. Use
  `./render.py --demo`, `serve.py --demo`, or `build_dashboard(..., cache_dir=<temp dir>)`.

## Facts about the tablet

These were found on a stock reMarkable 2 with firmware 3.29.

- **BusyBox only:**
  - no `curl` (use `wget` with `--header`, `--post-file` and `-T`);
  - no `rtcwake` (use `/sys/class/rtc/rtc0/wakealarm`);
  - no `head -c` and no `od -A` (use `dd`);
  - `head` needs `-n N`.
- **The root partition is 256 MB and about 90% full.** Install as little as possible there.
  A firmware update replaces it, removing the sleep hook and the units, so re-run
  `install-on-rm2.sh` afterwards.
- **xochitl re-reads `suspended.png` on every sleep**, so no restart is needed. To redraw a
  sleeping screen, tap the power key twice (`tap_power` in `rm2-refresh.sh`).
- **After a timer wake, xochitl re-suspends within about 12 s**, before Wi-Fi is back
  (about 14 s). The refresh holds `systemd-inhibit`, retrying while logind still reports the
  resume as running.
- **The way out:** while USB power is connected, nothing forces sleep and SSH over USB works.
  `install-on-rm2.sh <target> --uninstall` restores the stock sleep image.
- **The tablet journal is volatile:** it is lost on reboot.

## Debugging without taking the tablet off the wall

- After each wake, the tablet posts its sleep and refresh log lines and its battery level to
  the server's `/log`. They appear in the server's log, prefixed `rm2|`:

  ```bash
  journalctl -u remarkable-wall-dashboard | grep 'rm2|'    # one-machine install
  ```
- The latest battery level is at `GET /tablet` and, where the output folder is writable,
  in `tablet.json` there. The header shows a BAT badge below 20% (`battery_warn_pct`).
- To change the wake interval without touching the tablet, write a number of seconds
  (300–21600) to `interval.txt` in the output directory. The tablet picks it up at its next wake.
- Downloads appear as `GET /dashboard.png` lines in the same log. Gaps longer than the
  interval mean missed wakes. Several downloads a minute apart mean a wake loop: see the rule
  about forced suspends.

## Changing the code

- **Python 3.9 compatible:** no `match`, no backslashes inside f-string expressions, and
  `from __future__ import annotations` at the top of each module.
- **All network access goes through `core/sources.py`.** Demo mode and the tests replace it
  there; widgets must not open URLs themselves.
- **A widget is a class plus a template.**
  - The class lives in `widgets/`, uses `@register_widget` and returns a dict from `fetch()`.
  - The template lives in `templates/widgets/`.
  - Failures fall back to the widget's cache automatically.
- **Layout changes must still fit the page:**
  - render `./render.py --demo`, which has 6 agenda events;
  - render `config.example.yaml` in demo mode, which has 9;
  - check nothing is cut off at the bottom of the 1872 px page.

  Text meant to be read from across a room should stay at 24 px or larger.
- **When it overflows,** take space from the generous parts first: the home chart
  (`chart_height`), the pictograms (`icon_size`), the forecast rows. Do not shrink the agenda
  text. Measure the fit by finding the last dark pixel row of the PNG: it must be above the
  page's bottom margin (1846 of 1872).
- **Run the tests before committing:**

  ```bash
  python -m unittest discover -s tests -t .
  bash -n install.sh remarkable/*.sh remarkable/rm2-dashboard-sleep-hook deploy/*.sh
  ```
