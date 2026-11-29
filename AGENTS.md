# Daily Ink: instructions for coding agents

This repository builds a personal morning newspaper. It collects stories from
RSS feeds, newsletters and (optionally) Calibre news recipes, scores them
against the reader's interests, fits them into a reading budget, typesets an
EPUB with a front page, markets page, long read and "In brief" column, and
emails it to the reader's Kindle (or just writes the file).

Your job is usually one of two things:

1. **Set up a paper for the person you're working with** (they cloned or
   templated this repo and asked you to "set up my paper"). Follow
   [Setup](#setup-a-new-paper) below.
2. **Change an existing paper** ("more India coverage", "it's too long", "add
   this newsletter"). See [Tuning](#tuning-requests-and-what-to-change).

Almost everything personal lives in `config.yaml` (sources, sections,
interests, budget, masthead, schedule) and `.env` (secrets). You should not
need to change Python code to personalise a paper. Change the engine only if
the person asks for a feature, and then run the tests.

## Ground rules

- **Secrets never go through chat or git.** Kindle addresses, email
  passwords/app passwords and login cookies go in `.env`, which the person
  edits themselves. Tell them exactly which line to fill in; don't ask them to
  paste the value to you. `.env` and `config.yaml` are git-ignored: keep it
  that way. (A Kindle address isn't a password, but it's still personal: keep
  it out of commits.)
- **Paywalls are opt-in.** Enable a Calibre recipe or a `cookie_env` only when
  the person says they subscribe to that publication. Don't look for ways
  around paywalls. Headline-only feeds are fine as `brief_only` sources.
- **Verify before adding.** Run every new feed through `dailyink check-feeds`
  (or `--url`) on the machine that will run the paper. Don't add feeds that
  come back `broken` or `stale`. `teaser`/`headlines` feeds go in with
  `brief_only: true`.
- **Show, don't assume.** After changes, run `dailyink preview` and tell the
  person what the edition contains (the command prints it). Let them react
  before sending anything.
- **Ask before sending email.** A test send (`dailyink run --ignore-seen`)
  delivers to a real device. Confirm first.
- **Keep their config.** When updating the engine or applying an example,
  never overwrite an existing `config.yaml` without saving a copy
  (`config.yaml.bak-YYYYMMDD`).

## Setup a new paper

### 1. Pick where it will run

Ask which machine will build the paper every morning. It must be on (or at
least awake) at delivery time:

| Option | Needs | Guide |
|---|---|---|
| Docker on a NAS (Synology, QNAP, Unraid) or home server | Docker / Container Manager | [docs/deploy-docker.md](docs/deploy-docker.md) |
| Mac that's on in the morning | Python 3.10+ (or Docker Desktop) | [docs/deploy-mac.md](docs/deploy-mac.md) |
| Linux box / Raspberry Pi / VPS | Python 3.10+ or Docker | [docs/deploy-linux.md](docs/deploy-linux.md) |
| Windows PC that's on in the morning | Python 3.10+ (or Docker Desktop) | [docs/deploy-windows.md](docs/deploy-windows.md) |

Cloud servers work too, but some sites (Yahoo Finance, some news sites) block
data-centre addresses. Home connections rarely have that problem.

If you are running on a different machine from the one that will host the
paper (for example a cloud agent), do setup and previews here, then follow
the deploy guide to move `config.yaml` and `.env` there. Run
`dailyink check-feeds` again on the host: feeds blocked here may work there,
and the reverse.

### 2. Install

```bash
python3 -m venv .venv
.venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
cp config.example.yaml config.yaml  # Windows: copy config.example.yaml config.yaml
cp .env.example .env
```

Calibre is only needed for Calibre sources (it's bundled in the Docker image):
https://calibre-ebook.com/download. Get the official build, not a distro
package: recipes break and get fixed often.

### 3. Interview

Ask a few questions at a time, in plain language. Offer sensible defaults so
they can just say yes. You need:

1. **Masthead**: the paper's name (e.g. "The Gulf Ledger", "Maya's Morning"),
   an optional tagline, and the name for the colophon (`reader_name`).
2. **Time and place**: time zone (IANA name, e.g. `Asia/Dubai`) and delivery
   time (`schedule`, default 06:30).
3. **Reading time**: how long they want to read (`budget.total_minutes`, default
   30) and the most they'll tolerate (`max_minutes`, default 40). Do they want
   one long read a day (default yes, 5 to 10 minutes)?
4. **Topics, ranked**: what they care about, including regions (e.g. "Middle
   East, India, markets, AI in depth, long-form essays"). These become 3 to 6
   sections.
5. **Sources they already read**: websites, newsletters, Substacks, podcasts
   with transcripts. If they read Substack in the app and don't know the URLs,
   see [Substack](#substack).
6. **Paid subscriptions** they want included (Bloomberg, The Economist, paid
   Substacks...). Only these get Calibre recipes or cookies.
7. **Markets** (optional): holdings and benchmarks to show; they can be vague
   ("my US tech stocks, the Gulf indices") and you look up Yahoo symbols.
8. **Devices and delivery**: how many Kindles (one address each); or another
   e-reader (see [docs/delivery.md](docs/delivery.md)); Gmail or another email
   provider for sending.
9. **Connection**: metered or mobile internet? If so, `images: false`.

### 4. Build the config

Start from `config.example.yaml` (already copied) or from an example in
`examples/` that's close to what they described. Then:

- **Basics**: `title`, `tagline`, `reader_name`, `timezone`, `schedule`,
  `images`, `budget`.
- **Sections**: `section_order` from their ranked topics; add matching
  `budget.section_minutes` caps (they should add up to a bit more than the
  budget, so the overall budget is what binds).
- **Interests**: for each section, 15 to 40 keywords: places, institutions,
  companies, people, tickers, jargon. Headline hits count triple, so include
  the words headlines actually use ("Fed", "RBI", "Aramco", "Nvidia"). Short
  acronyms in ALL CAPS match case-sensitively (`AI` won't match "said").
- **Sources**, aiming for 15 to 40 feeds:
  - their own sources: find feeds with `dailyink discover <site>`;
  - matches from [catalog/sources.yaml](catalog/sources.yaml) by `topics`,
    copying the `suggest` values;
  - every candidate through `dailyink check-feeds --url <feed>`, then add
    with settings that fit the verdict (see the table below).
- **Calibre recipes** only for publications they subscribe to; set
  `enabled: true`. Big general recipes (Bloomberg, The Economist) work best
  with `auto_section: true` and a high `max_articles`, so the editor picks
  the relevant stories.
- **Markets**: `enabled: true`, `groups`, short `tickers` and `labels`.
  Symbols are Yahoo Finance's (`^GSPC`, `^NSEI`, `^TASI.SR`, `BZ=F`,
  `INR=X`); search finance.yahoo.com if unsure.

| check-feeds says | Add it with |
|---|---|
| `full-text`, many posts a week | `max_articles: 4-12`, `auto_section: true` for general news |
| `full-text`, weekly | `max_articles: 1`, `lookback_hours: 168`, `longform: true` if pieces are long |
| `teaser` / headlines | `brief_only: true` |
| `paywalled` | skip, or `cookie_env` if they subscribe (Substack) |
| `broken` / `stale` | don't add; try `discover` again |

Priorities: 5 for must-reads, 3 for normal, 1 to 2 for filler. Wire-style
general news should get `auto_section: true`; single-topic writers keep a
fixed section.

### 5. Check and preview

```bash
dailyink doctor            # config, time zone, folders, Calibre, .env
dailyink check-feeds       # every feed: fresh? full text?
dailyink preview --fresh   # builds the paper without sending; prints the line-up
```

Open `output/preview/index.html` in a browser, or take screenshots with
`dailyink preview --fresh --screenshots` (needs `pip install playwright` and
`playwright install chromium`). Show the person the front page and the list
of stories with their sections and scores, then adjust: interests and
priorities change what wins; budget values change how much fits.

### 6. Delivery

Walk them through [docs/delivery.md](docs/delivery.md):

1. Their Send-to-Kindle address(es) into `KINDLE_EMAIL` in `.env`
   (comma-separated for several devices).
2. The sending address into Amazon's approved sender list. If this is missed,
   Amazon drops the email without telling anyone.
3. A Gmail app password (or their provider's SMTP password) into `.env`.
4. `dailyink doctor --smtp`: logs in without sending.
5. With their OK: `dailyink run --ignore-seen` for a real test edition. It
   arrives in a few minutes.

### 7. Deploy and hand off

Follow the deploy guide for their platform. Then tell them, briefly:

- when the paper arrives and where logs are;
- that `config.yaml` is re-read every morning (edits need no restart);
- that they can ask you (or any coding agent) for changes in plain words:
  "more India", "shorter", "add this newsletter", "drop that source".

## Tuning requests and what to change

| They say | Change |
|---|---|
| "Too long" / "too short" | `budget.total_minutes` and `max_minutes`; or fewer `briefs` |
| "More X" | add X keywords to `interests`; raise priority of X sources; add X sources; raise `section_minutes` for X |
| "Less X" / "stop showing Y" | lower priority; remove the feed; add a `skip_titles` pattern for recurring junk |
| "Stories in the wrong section" | set `auto_section: true` on that feed and sharpen `interests`; or fix the feed's `section` |
| "Too many stories from one source" | lower its `priority` or `max_articles` |
| "No long read" / "long read too long" | `long_read_min_minutes` / `long_read_max_minutes`; mark more feeds `longform: true` |
| "Same weekly writer missing" | `lookback_hours: 168` on that feed |
| "Add my stocks" | `markets.enabled: true`, add Yahoo symbols to `groups` |
| "Different time" / "moved country" | `schedule` / `timezone` (Docker: also `TZ` in docker-compose.yml) |
| "Too much data" | `images: false` |
| "A second reader" | a second folder with its own `config.yaml` + `.env` (see [docs/deploy-docker.md](docs/deploy-docker.md#several-papers)) |

After any change: `dailyink doctor`, then `dailyink preview`, and summarise
what changed in the line-up.

## Substack

Each publication's feed is `<publication URL>/feed`. If the person reads in
the app and doesn't know their list:

- Ask them to open substack.com > Settings, where subscriptions are listed,
  and tell you the names; or
- have them put their `substack.sid` cookie in `.env` as `SUBSTACK_COOKIE`
  (browser developer tools > Application/Storage > Cookies > substack.com)
  and run `dailyink substack-import --check`, which prints feed entries for
  their subscriptions. Treat the cookie like a password.

Most Substacks post weekly: give them `max_articles: 1` and either
`lookback_hours: 72` to `168`, or leave them to compete as filler.

## Commands

| Command | What it does |
|---|---|
| `dailyink run` | Build today's paper and email it (`--no-send`, `--ignore-seen`, `--no-save`, `--no-calibre`) |
| `dailyink schedule [HH:MM]` | Stay running; publish daily (Docker, always-on computers). `--run-now` also publishes at start |
| `dailyink preview` | Build without sending; unpack to `output/preview/`; print the line-up (`--fresh`, `--screenshots`) |
| `dailyink doctor` | Check config, time zone, folders, Calibre, `.env` (`--smtp` tests the login) |
| `dailyink check-feeds` | Test configured feeds, or `--url <feed>` (repeatable); `--json` for parsing |
| `dailyink discover <site>...` | Find a site's RSS/Atom feed |
| `dailyink substack-import` | List Substack subscriptions as feeds (needs `SUBSTACK_COOKIE`) |

All take `--config path/to/config.yaml` (default `./config.yaml`); `.env` is
read from the same folder as the config.

## Repo map

| Path | What |
|---|---|
| `dailyink/cli.py` | Commands |
| `dailyink/pipeline.py` | One edition: gather, edit, typeset, send; the daily scheduler |
| `dailyink/editor.py` | Scoring, sections, reading budget |
| `dailyink/sources/rss.py` | RSS/Atom, full-text extraction, paywall detection |
| `dailyink/sources/calibre.py` | Calibre recipes as a source |
| `dailyink/markets.py` | Markets page (Yahoo Finance chart data, cached) |
| `dailyink/epub.py`, `templates/`, `fonts/` | Layout, cover, EPUB |
| `dailyink/tools.py` | doctor, discover, check-feeds, preview |
| `catalog/sources.yaml` | Tested feeds by topic |
| `examples/` | Example configs |
| `docs/` | Delivery and deploy guides |
| `deploy/` | Scheduler files for each platform |
| `.claude/skills/` | Claude Code skills that wrap the flows above |

## Changing the engine

Only when asked. Keep features configurable (off by default if they touch
paywalls or cost money), add a test in `tests/`, and run:

```bash
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Nothing arrives, no error | Sender not on Amazon's approved list; wrong `KINDLE_EMAIL`; check spam/"couldn't deliver" mails in the sender's inbox |
| `Username and Password not accepted` | Use a Gmail app password, not the account password |
| `nothing new ...; no edition today` | All stories already sent, or feeds quiet: widen `lookback_hours`, add sources, or test with `--ignore-seen` |
| A feed `403`s | Blocked from this network; try from the host machine, or drop it |
| `markets: X not found` | Wrong Yahoo symbol: look it up on finance.yahoo.com |
| `Yahoo isn't answering; using saved prices` | Throttled (common on cloud servers); the page shows the last saved prices with `*` |
| Calibre recipe fails | Update Calibre (Docker: rebuild the image); recipes break when sites change |
| Paper too big for email (50 MB) | `images: false` or fewer `max_articles` |
| Wrong date on the masthead | `timezone` in config (Docker: also `TZ`) |
