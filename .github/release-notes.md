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
