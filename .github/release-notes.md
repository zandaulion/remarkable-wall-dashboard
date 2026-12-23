## What's new in v1.1.2

- **Sweater tile:** the headline said "over a sweater or hoodie" but no pictogram showed it.
  The four coat bands now add one: "Pulover sau hanorac", "Pulover cald",
  "Strat termic + pulover" or "Pulover sau bluză".
- **The most important tiles come first:** coat, sweater, hat, rain or snow, wind, the
  evening reminder, scarf, boots, sun. The wall shows the top five (`max_tiles`); a sixth
  made labels wrap and pushed the page past its bottom edge.
- Screenshots refreshed.

## What's new in v1.1.1

- **Dressing advice for the next 4 hours:** the clothes and the hat, gloves and scarf now
  follow the next 4 hours, not the coldest point of the next 10. A cold night no longer puts
  a winter coat on a mild afternoon. When it gets clearly colder later, or crosses into hat
  weather, a reminder tile says so ("Seara 1° · căciulă"). Checked against a week of real
  weather: only midday cases with a cold night changed.
- **Coat tile:** for feels-like 2–8° the tile now names the same garment as the headline,
  "Palton sau geacă matlasată", instead of "Geacă groasă".
- Screenshots refreshed.

## What's new in v1.1.0

- **Forecast as temperature bars:** each day's low-to-high bar on one scale shared by all
  days, a dot at the current temperature, and the rain chance (`style: bars`).
- **Tablet battery badge:** BAT NN% in the header when the tablet drops below 20%. The
  server learns the level from the tablet's log uploads and serves it at `/tablet`.
- **Home card:** the thermostat target sits beside the temperature (`21.1° → 21.5°`).
- **Battery life measured:** about 7 weeks per charge at the 30-minute interval
  (1% every 12 hours over five days).
- **Layout fixes:** everything fits with 6 agenda events and a full advice row, and the rain
  note no longer breaks mid-value.
- **Tablet unit:** a refresh stopped by the next wake is no longer logged as a failure.
  Re-run `install-on-rm2.sh` to pick this up.
- **Two screenshots in the README:** the full layout and the starter layout without a
  thermostat.

Turn a reMarkable 2 into a cordless wall dashboard. See the README for the full guide.

**Install on one machine** (Debian, Ubuntu, Raspberry Pi OS 64-bit):

```bash
tar xzf remarkable-wall-dashboard-*.tar.gz && cd remarkable-wall-dashboard-*/
./install.sh
```

**Or with Docker** (amd64 and arm64):

```bash
docker pull ghcr.io/zandaulion/remarkable-wall-dashboard:latest
```

Then install on the tablet over USB with the command `install.sh` prints.
`SHA256SUMS` lets you check the download: `sha256sum -c SHA256SUMS`.
