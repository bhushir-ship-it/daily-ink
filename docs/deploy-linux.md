# Linux, Raspberry Pi, VPS

```bash
git clone https://github.com/<you>/daily-ink.git ~/daily-ink && cd ~/daily-ink
python3 -m venv .venv && .venv/bin/pip install -e .
cp config.example.yaml config.yaml && cp .env.example .env   # then edit both
.venv/bin/dailyink doctor --smtp
.venv/bin/dailyink preview --fresh
.venv/bin/dailyink run --ignore-seen          # sends a test
```

Calibre (only for Calibre sources): use the official installer, not the
distro package (distro builds lag behind on recipe fixes):
https://calibre-ebook.com/download_linux. On a headless server it may need a
few X/GL libraries; see the `apt-get install` line in the Dockerfile.

Docker is also an option on Linux: [deploy-docker.md](deploy-docker.md).

## Schedule it with systemd (recommended)

```bash
mkdir -p ~/.config/systemd/user
cp deploy/linux/dailyink.service deploy/linux/dailyink.timer ~/.config/systemd/user/
# edit the timer's OnCalendar time and time zone, and the service's paths if needed
systemctl --user daemon-reload
systemctl --user enable --now dailyink.timer
loginctl enable-linger "$USER"     # keep user timers running while logged out
systemctl --user list-timers dailyink.timer
```

`Persistent=true` makes a missed run happen as soon as the machine is back.

## Or with cron

Paste `deploy/linux/crontab.txt` into `crontab -e`, adjusting the path, time
and `CRON_TZ`.

Logs: `logs/YYYY-MM.log` in the repo.

A VPS works, but some sites and Yahoo Finance block data-centre IP addresses.
Run `dailyink check-feeds` on the server and drop feeds that fail there.
