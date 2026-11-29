# Windows

For a PC that's on (or asleep, not shut down) at delivery time. Task Scheduler
runs the paper, wakes the PC if allowed, and catches up if the PC was off.

## Install

1. Install Python 3.10+ from https://www.python.org/downloads/ and tick
   "Add python.exe to PATH".
2. Get the code: GitHub > Code > Download ZIP, unzip to e.g. `C:\daily-ink`
   (or `git clone`).
3. In PowerShell:

   ```powershell
   cd C:\daily-ink
   python -m venv .venv
   .venv\Scripts\pip install -e .
   copy config.example.yaml config.yaml
   copy .env.example .env
   notepad config.yaml
   notepad .env
   .venv\Scripts\dailyink doctor --smtp
   .venv\Scripts\dailyink preview --fresh     # open output\preview\index.html
   .venv\Scripts\dailyink run --ignore-seen   # sends a test
   ```

Calibre (only for Calibre sources): install from
https://calibre-ebook.com/download_windows. It's found automatically in
`C:\Program Files\Calibre2`; otherwise set `calibre_path` in `config.yaml`.

## Schedule it

```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\install-task.ps1 -Time 06:30
Start-ScheduledTask -TaskName "Daily Ink"      # optional: run once now
```

The time is the PC's local time. Logs: `logs\YYYY-MM.log`. To remove:
`Unregister-ScheduledTask -TaskName "Daily Ink" -Confirm:$false`.

For the wake-up to work, allow wake timers: Control Panel > Power Options >
Change plan settings > Advanced > Sleep > Allow wake timers > Enable.

Prefer Docker Desktop? Follow [deploy-docker.md](deploy-docker.md); Docker
Desktop must then be running at delivery time.
