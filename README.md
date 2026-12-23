# reMarkable wall dashboard

Turn a **reMarkable 2** into a cordless wall dashboard: weather, your agenda and
home temperatures on the sleep screen. The tablet wakes itself every 30 minutes,
fetches a fresh image from a machine on your home network, and goes back to deep
sleep. No cloud, no app on the tablet, about 7 weeks per charge.

<p align="center">
  <img src="docs/demo.png" width="400" alt="Full layout: outside temperature, home temperature with its thermostat target and a 48-hour chart, dressing advice with pictograms, agenda, a 5-day forecast drawn as low-to-high temperature bars, and three smaller place cards">
  &nbsp;
  <img src="docs/example.png" width="400" alt="Starter layout without a thermostat: outside temperature, dressing advice with pictograms, a longer agenda, and the 5-day forecast as temperature bars">
</p>

*Demo renders with invented data. Left: the full layout with the [thermostat](https://github.com/zandaulion/thermostat)
app (`./render.py --demo`). Right: the starter layout `install.sh` sets up, without a thermostat
(`config.example.yaml`). The interface is in Romanian.*

## What it shows

- **Outside now:** temperature, feels-like, the next 10 hours ([Open-Meteo](https://open-meteo.com/), no API key).
- **Home:** indoor temperature with the thermostat's target beside it (`21.1° → 21.5°`) and a
  48-hour chart with labelled axes and heating periods, from the
  [thermostat](https://github.com/zandaulion/thermostat) app.
- **What to wear:** a one-line recommendation plus up to five pictograms, most important first
  (jacket, sweater, hat, umbrella, wind, scarf, boots…),
  based on feels-like temperature, wind, snow and UV over the next 4 hours (a typical outing).
  A clearly colder evening adds a reminder tile ("Seara 1° · căciulă"); rain is judged over
  the next 10 hours.
- **Agenda:** the next days from any iCal calendar (Google Calendar's secret address works).
  Events marked private show as "busy".
- **5-day forecast as temperature bars:** each day's low-to-high bar on one scale shared by all
  days, a dot at the current temperature, and the rain chance when it is 30% or more.
  `style: bars` in `config.yaml`; leave it out for the classic columns.
- **Other places:** small cards with indoor temperature, alerts (cold, low sensor battery,
  silent sensor) and today's weather there.
- **The tablet's own battery:** a **BAT** badge in the header when it drops below 20%, so the
  wall tells you when to charge it.

Everything is drawn at sizes readable from a few metres: the smallest text is 24 px on a
226 ppi screen.

## How it works

```
one machine on your LAN                            reMarkable 2
serve.py --render-every 15m                        wakes on its RTC alarm,
  render: HTML → headless Chromium → 1404×1872 PNG ◀── downloads the PNG
  serve:  <lan-ip>:8119, token required                (token in a header),
                                                       sleeps again
```

The tablet runs **nothing it downloads**. It only fetches a PNG and copies it over its stock
sleep image. The interesting part is getting a stock reMarkable to wake, refresh and sleep on its own:

1. **The sleep image is re-read on every sleep.** xochitl (the reMarkable UI) loads
   `/usr/share/remarkable/suspended.png` each time it suspends, so replacing the file is
   enough; no restart is needed.
2. **A systemd-sleep hook** (`/lib/systemd/system-sleep/`) arms the RTC alarm just before
   every suspend and starts a refresh just after every resume.
3. **The refresh holds a sleep inhibitor.** After a timer wake, xochitl tries to suspend again
   within about 12 s, before Wi-Fi is back. The refresh blocks that with `systemd-inhibit`,
   retrying until logind accepts it, since logind refuses inhibitors while a resume is still in progress.
4. **If the image changed, it taps the power key twice** by writing input events to the power
   button's evdev node: wake, then sleep. xochitl then redraws the sleep screen.
5. **It never forces a suspend itself.** xochitl's own sleep timer is a wake-capable RTC
   alarm; forcing a suspend while it is pending makes the tablet wake again about 40 s later,
   in a loop. xochitl puts the tablet back to sleep within a minute; a forced suspend is only a
   fallback after 2 minutes.
6. **While USB power is connected it never sleeps**, so SSH over USB always works.

The server can change the wake interval (`interval.txt`), and the tablet posts its recent
sleep/refresh log lines and battery level back to the server after each wake. Below 20% the
dashboard shows a **BAT** badge in its header, so the wall tells you when to charge it. Most problems can be diagnosed
without taking it off the wall.

**Battery:** measured over five days on firmware 3.29 at the default 30-minute interval, the
battery dropped a steady 1% every 12 hours (about 2% a day). A full charge lasts about
**7 weeks**.

## Setup

> **Using an AI coding agent?** Point it at this repo and say: *"Set up
> remarkable-wall-dashboard on this machine following AGENTS.md."* It will do the setup
> and stop to ask you for the few steps only you can do: sudo, the USB cable, the tablet's
> password, and your calendar link.

Everything runs on **one machine on your home network**: a Raspberry Pi 4/5 (64-bit OS), a
NAS, a mini PC or an old laptop. It renders the image every 15 minutes and serves it to the
tablet. Rendering uses headless Chromium: about 300 MB of RAM for a few seconds.

### Option A: download and install (Debian, Ubuntu, Raspberry Pi OS)

Get `remarkable-wall-dashboard-<version>.tar.gz` from the
[latest release](https://github.com/zandaulion/remarkable-wall-dashboard/releases/latest), then:

```bash
tar xzf remarkable-wall-dashboard-*.tar.gz && cd remarkable-wall-dashboard-*/
./install.sh
```

The installer:
- installs Python, Chromium and fonts;
- creates `config.yaml` from `config.example.yaml`;
- generates the access token and detects the machine's LAN address;
- starts the `remarkable-wall-dashboard` systemd service;
- prints the preview link and the exact command for the tablet.

It is safe to run again and keeps your settings. `git clone` works the same way as the download.

### Option B: Docker (amd64 and arm64)

```bash
mkdir rwd && cd rwd
curl -LO https://raw.githubusercontent.com/zandaulion/remarkable-wall-dashboard/main/compose.yaml
curl -L -o config.yaml https://raw.githubusercontent.com/zandaulion/remarkable-wall-dashboard/main/config.example.yaml
echo "DASHBOARD_TOKEN=$(openssl rand -base64 32 | tr -d '/+=')" > .env
docker compose up -d
```

The image is `ghcr.io/zandaulion/remarkable-wall-dashboard`. The PNG and the cache live in
the `data` volume. To install on the tablet you also need the `remarkable/` scripts from the
release download.

### Configure

- **`config.yaml`:** your time zone, your coordinates (right-click a spot in any map app) and
  which widgets to show.
- **Env file** (`~/.config/remarkable-dashboard/env`, or `.env` for Docker):
  - **calendars:** `CALENDAR_ICS_URLS`. In Google Calendar: Settings → your calendar →
    *Integrate calendar* → *Secret address in iCal format*. Several calendars: `"Me|https://… Family|https://…"`.
  - **thermostat:** `THERMO_API` and `THERMO_DEVICE_TOKEN`, written by `deploy/thermo-pair.sh <invite-code>`.

  See `env.example` for every setting.
- **Apply changes:** `sudo systemctl restart remarkable-wall-dashboard`, or `docker compose restart`.
- **Preview** in any browser on your LAN: `http://<lan-ip>:8119/preview?token=<token>`.
- **Try it without any setup:** `./render.py --demo` renders invented data to `demo/out/`.

Keep port 8119 off the internet. The page can show which homes are empty and cold, and the
tablet only needs your LAN.

### Install on the reMarkable 2

1. **Turn on SSH key access.** Find the root password under **Settings → About → Copyrights and
   licenses**, at the bottom of "GPLv3 Compliance". Connect the tablet over USB and run
   `ssh-copy-id root@10.11.99.1`.
2. **Install,** using the command `install.sh` printed:

   ```bash
   DASHBOARD_TOKEN=<token> ./remarkable/install-on-rm2.sh root@10.11.99.1 "http://<lan-ip>:8119/dashboard.png" 1800
   ```
3. **Unplug it, press the power button, and hang it up.**

To uninstall and restore the stock sleep image: `./remarkable/install-on-rm2.sh root@10.11.99.1 --uninstall`.

**Firmware updates replace the root partition and remove the hook.** Re-run the installer
after an update.

### Advanced: render on one machine, serve from another

If your data sources are only reachable from a server outside your home (for example, a
thermostat API on a VPS), render there and push the PNG to a LAN machine:

- **Render host:**
  - install `deploy/remarkable-dashboard.{service,timer}`;
  - set `PUSH_TARGET=<ssh-host>:<dir>` in its env file. Each render is copied over SSH.
- **LAN machine:** run only `serve.py` with `DASHBOARD_OUTPUT_DIR=<dir>`. It needs nothing
  but Python. `deploy/rm2-dashboard-web.system.service` is a sandboxed unit for it.

## Thermostat integration

Home temperatures come from the [thermostat](https://github.com/zandaulion/thermostat) app's
API. The dashboard registers as a device with an invite, like a phone does, and can be revoked
in the same console. Sensor state (offline, silent) and alert thresholds come from the
thermostat itself, so the wall and the phone never disagree. Without it, drop the `wall_houses`
and `wall_places` widgets from `config.yaml`.

## Widgets and layout

Widgets live in `widgets/` and are laid out on a 12-column grid by `config.yaml`. A widget is a
class with a `fetch()` method and a Jinja template; failures fall back to the last good data.
The `wall_*` widgets are the large-type wall layout; `header`, `thermostat_7d` and `weather_10d`
are a denser desk layout. All network access goes through `core/sources.py`, which demo mode
replaces with generated data.

```bash
python -m unittest discover -s tests -t .     # tests run against the demo data
```

## License

GPL-3.0, like the thermostat app.
