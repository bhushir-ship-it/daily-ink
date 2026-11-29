# Mac

For a Mac that's on (or asleep, not shut down) at delivery time. launchd runs
the paper at the set time, or when the Mac wakes if it was asleep.

```bash
git clone https://github.com/<you>/daily-ink.git ~/daily-ink && cd ~/daily-ink
python3 -m venv .venv && .venv/bin/pip install -e .
cp config.example.yaml config.yaml && cp .env.example .env   # then edit both
.venv/bin/dailyink doctor --smtp
.venv/bin/dailyink preview --fresh            # open output/preview/index.html
.venv/bin/dailyink run --ignore-seen          # sends a test
```

Python: macOS may ask to install developer tools on first use of `python3`;
accept, or install Python from python.org. Calibre (only for Calibre
sources): install calibre.app from https://calibre-ebook.com/download; it's
found automatically in /Applications.

## Schedule it

1. Edit `deploy/macos/com.dailyink.plist`: replace `/Users/YOU/daily-ink` with
   your path, and set Hour/Minute (the Mac's local time).
2. Install it:

   ```bash
   cp deploy/macos/com.dailyink.plist ~/Library/LaunchAgents/
   launchctl load ~/Library/LaunchAgents/com.dailyink.plist
   launchctl start com.dailyink        # optional: run once now
   ```

Logs: `logs/YYYY-MM.log` in the repo. To stop:
`launchctl unload ~/Library/LaunchAgents/com.dailyink.plist`.

Prefer Docker Desktop? Follow [deploy-docker.md](deploy-docker.md) instead;
Docker Desktop must then be running at delivery time.
