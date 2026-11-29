# Docker: NAS, home server, Unraid

The image bundles Python, the app and the latest Calibre. The container stays
running and publishes every day at `schedule:` in `config.yaml`, in its
`timezone:`. `config.yaml` is re-read every morning, so edits need no restart.

## Any Docker host

```bash
git clone https://github.com/<you>/daily-ink.git && cd daily-ink
cp config.example.yaml config.yaml && cp .env.example .env   # then edit both
docker compose build
docker compose run --rm daily-ink doctor --config /data/config.yaml --smtp
docker compose run --rm daily-ink preview --config /data/config.yaml --fresh
docker compose run --rm daily-ink run --config /data/config.yaml --ignore-seen   # sends a test
docker compose up -d
docker compose logs -f        # shows "next edition at ..."
```

Set `TZ` in `docker-compose.yml` to the same time zone as the config, so log
times match.

## Synology (DSM 7, Container Manager)

Needs a model that supports Container Manager (most Intel/AMD "+" models).

1. **Install Container Manager:** Package Center > Container Manager.
2. **Folder:** File Station > `docker` > create `daily-ink`.
3. **Code:** on GitHub, Code > Download ZIP. Unzip on your computer and upload
   the folder's *contents* into `docker/daily-ink`.
4. **Settings:** in that folder, make `config.yaml` (copy of
   `config.example.yaml`) and `.env` (copy of `.env.example`, filled in). File
   Station shows dot-files; on a Mac, Cmd+Shift+. shows them in Finder.
5. **Project:** Container Manager > Project > Create. Name `daily-ink`, path
   `/docker/daily-ink`, source "Use existing docker-compose.yml". The first
   build takes 5 to 10 minutes.
6. **Check:** Container > `daily-ink` > Details > Log shows
   `next edition at ...`.
7. **Test send:** Container > `daily-ink` > open a terminal (bash) and run the
   command below. `nohup ... &` keeps it going if the browser connection drops
   (common on mobile internet); read the result in `test-run.log` with File
   Station.

   ```bash
   nohup dailyink run --config /data/config.yaml --ignore-seen > /data/test-run.log 2>&1 &
   ```

**Updating:** download the new ZIP, upload over the old files (keep `.env`,
`config.yaml` and `state/`), then Project > Action > Build. Rebuilding also
fetches the newest Calibre, which fixes broken recipes.

**Troubleshooting:** if the container restarts in a loop, open its Log. The
usual cause is a missing or misnamed `config.yaml` (it must sit next to
`docker-compose.yml`).

## Several papers

One image can serve several readers. Give each reader a folder with their own
`config.yaml`, `.env`, `output/` and `state/`, and add a service per reader:

```yaml
services:
  paper-alex:
    build: .
    image: daily-ink:latest
    restart: unless-stopped
    command: ["schedule", "--config", "/data/config.yaml"]
    volumes: ["./readers/alex:/data"]
  paper-sam:
    image: daily-ink:latest
    restart: unless-stopped
    command: ["schedule", "--config", "/data/config.yaml"]
    volumes: ["./readers/sam:/data"]
```
