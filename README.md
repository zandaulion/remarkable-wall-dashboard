# reMarkable wall dashboard

Turn a **reMarkable 2** into a cordless wall dashboard: weather, your agenda and
home temperatures on the sleep screen. The tablet wakes itself every 30 minutes,
fetches a fresh image from a machine on your home network, and goes back to deep
sleep. No cloud, no app on the tablet, weeks per charge.

<p align="center"><img src="docs/demo.png" width="420" alt="Demo render: outside temperature, home thermostat chart, dressing advice, agenda, 5-day forecast and three smaller place cards"></p>

*Demo render with invented data (`./render.py --demo`). The interface is in Romanian.*

## What it shows

- **Outside now:** temperature, feels-like, the next 10 hours ([Open-Meteo](https://open-meteo.com/), no API key).
- **Home:** indoor temperature, thermostat target and a 48-hour chart with heating periods,
  from the [thermostat](https://github.com/zandaulion/thermostat) app.
- **What to wear:** a one-line recommendation plus pictograms (jacket, boots, hat, umbrella…),
  based on feels-like temperature, wind, rain, snow and UV over the coming hours.
- **Agenda:** the next 3 days from any iCal calendar (Google Calendar's secret address works).
  Events marked private show as "busy".
- **5-day forecast** and small cards for other places (indoor temperature, alerts, today's weather there).

Everything is drawn at sizes readable from a few metres: the smallest text is 24 px on a
226 ppi screen.

## How it works

```
render host (every 15 min)          LAN server                    reMarkable 2
render.py ─ HTML ─ headless   ──ssh──▶ serve.py on <lan-ip>:8119 ◀── wakes on RTC alarm,
Chromium ─ 1404×1872 PNG               token required                downloads PNG,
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
sleep/refresh log lines back to the server after each wake. Most problems can be diagnosed
without taking it off the wall.

In early tests on firmware 3.29, a 5-minute interval cost about 0.6% battery per hour, so the
default 30-minute interval should last several weeks.

## Setup

### 1. Try the demo (no tablet, no network)

```bash
pip install -r requirements.txt          # plus Chromium: playwright install chromium-headless-shell
./render.py --demo                       # → demo/out/dashboard.png
```

### 2. Configure and render for real

```bash
cp demo/config.yaml config.yaml          # your places, coordinates, layout (gitignored)
cp env.example ~/.config/remarkable-dashboard/env && chmod 600 ~/.config/remarkable-dashboard/env
./deploy/thermo-pair.sh <invite-code>    # optional: link the thermostat app (see below)
cp deploy/remarkable-dashboard.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now remarkable-dashboard.timer
```

Each render is copied to `PUSH_TARGET` over SSH.

### 3. Serve it on your LAN

On the machine the tablet will pull from (it can be the render host):

- copy `serve.py` to `~/rm2-dashboard/`;
- create `~/.config/rm2-dashboard/env` with `DASHBOARD_TOKEN` and `LISTEN_HOST`;
- install `deploy/rm2-dashboard-web.system.service` (sandboxed) or the user-unit fallback.

`serve.py` refuses to start without a token. It serves `/dashboard.png`, `/preview`,
`/interval` and accepts `POST /log`. Keep it off the internet: the page shows which homes
are empty and cold.

### 4. Install on the reMarkable 2

Find the root password under **Settings → About → Copyrights and licenses**, at the bottom of
"GPLv3 Compliance". Connect over USB and run `ssh-copy-id root@10.11.99.1`. Then:

```bash
DASHBOARD_TOKEN=<token> ./remarkable/install-on-rm2.sh root@10.11.99.1 "http://<lan-ip>:8119/dashboard.png" 1800
```

To uninstall and restore the stock sleep image: `./remarkable/install-on-rm2.sh root@10.11.99.1 --uninstall`.

**Firmware updates replace the root partition and remove the hook.** Re-run the installer
after an update.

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
