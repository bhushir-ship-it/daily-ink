# Daily Ink

A personal morning newspaper for your Kindle (or other e-reader), set up and
tuned by your coding agent.

Every morning Daily Ink reads the sources you choose (news sites, newsletters,
Substacks, blogs, and optionally Calibre news recipes for publications you
subscribe to). It scores each story against your interests and fits the best
ones into a reading time you set, say 30 minutes. Then it typesets a
newspaper-style EPUB and emails it to your Kindle before you wake up.

Each edition has:

- a cover and front page with your own masthead, lead story and section headlines
- an optional markets page: your holdings and benchmarks, with last close and
  day, 1-month and 3-month changes
- full articles by section (say Middle East, India, Markets, Tech & AI), with
  grayscale images for e-ink
- one long read a day from the long-form writers you follow
- "In brief": the next best stories as two-line summaries, with the full text
  a tap away inside the paper

It runs on whatever is on in the morning: Docker on a NAS or home server, or a
Mac, Windows or Linux computer.

## Set it up with a coding agent (recommended)

Daily Ink is built to be set up in conversation with a coding agent such as
Claude Code, Codex or Cursor. The agent interviews you about what you read,
finds and tests feeds, writes your config, shows you a preview, connects your
Kindle and schedules it.

1. On GitHub, click **Use this template** > **Create a new repository**. Make
   it private if you like; your settings and passwords are never committed
   either way.
2. Open your copy in your coding agent and say:

   > Set up my paper.

   In Claude Code, `/daily-ink-setup` does the same.

The agent follows [AGENTS.md](AGENTS.md). Later, just ask it in plain words:
"make it shorter", "more India coverage", "add this newsletter", "add my
stocks", "deliver at 7 instead".

## Set it up by hand

```bash
git clone https://github.com/<you>/daily-ink.git && cd daily-ink
python3 -m venv .venv && .venv/bin/pip install -e .
cp config.example.yaml config.yaml     # your masthead, sources, interests, budget
cp .env.example .env                   # your Kindle address and email password
.venv/bin/dailyink doctor --smtp       # checks everything, sends nothing
.venv/bin/dailyink preview --fresh     # builds a paper; open output/preview/index.html
.venv/bin/dailyink run --ignore-seen   # sends a test edition
```

Then schedule it: [Docker / NAS](docs/deploy-docker.md),
[Mac](docs/deploy-mac.md), [Linux](docs/deploy-linux.md) or
[Windows](docs/deploy-windows.md). Kindle and email setup:
[docs/delivery.md](docs/delivery.md).

## How it decides what to print

The app fetches far more stories than it prints, often 150 to 250. Each one
gets a score from:

- the source's priority (1 to 5)
- how strongly it matches your `interests` keywords (headline matches count triple)
- how recent it is

Sources marked `auto_section` file each story under the interest it matches
best, so a business-wire story about Aramco lands in "Middle East".

The editor then fills your budget in order:

1. the markets page
2. one long read
3. full articles, taking turns across sections with the best first
4. "In brief" for the next best stories

It aims for `total_minutes` and never goes past `max_minutes`. Nothing is sent
twice: what went out is remembered for 30 days.

## Commands

| Command | What it does |
|---|---|
| `dailyink run` | Build today's paper and email it |
| `dailyink schedule` | Stay running and publish daily (used by Docker) |
| `dailyink preview` | Build without sending and open in a browser; prints the line-up with scores |
| `dailyink doctor` | Check config, `.env`, Calibre, folders; `--smtp` tests the email login |
| `dailyink check-feeds` | Test feeds: still updating? full text or teasers? |
| `dailyink discover <site>` | Find a website's RSS feed |
| `dailyink substack-import` | List your Substack subscriptions as feeds |

## What's in the repo

| Path | What |
|---|---|
| [AGENTS.md](AGENTS.md) | The playbook coding agents follow: interview, build, verify, deliver, deploy, tune |
| [.claude/skills/](.claude/skills/) | Claude Code skills: setup, add a source, tune |
| [config.example.yaml](config.example.yaml) | Annotated starter config |
| [examples/](examples/) | Example papers (Gulf, markets and AI; a minimal tech paper) |
| [catalog/sources.yaml](catalog/sources.yaml) | About 60 feeds by topic, each tested for full text and update frequency |
| [docs/](docs/) | Delivery and deploy guides |
| `dailyink/` | The engine |

## Paid publications

Daily Ink doesn't get around paywalls. Headline-only feeds can appear in
"In brief" with a link to the original. For publications you **subscribe to**,
you can enable a [Calibre](https://calibre-ebook.com) news recipe, or a login
cookie for paid Substacks. Both are off by default, and it's up to you to
follow each publication's terms. Daily Ink is for your own reading. Don't
redistribute the papers it makes.

## Development

```bash
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

The tests run on Linux, macOS and Windows in CI.

## Credits

- Inspired by [goosepaper](https://github.com/j6k4m8/goosepaper),
  [rsspub](https://github.com/SirRon99/rsspub) and
  [KindleEar](https://github.com/RXUARJ/KindleEar).
- Headline type: Cormorant Garamond by the Cormorant Project Authors, under the
  SIL Open Font License.
- Calibre recipes by the Calibre community.
- MIT licensed; see [LICENSE](LICENSE).
