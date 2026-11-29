---
name: daily-ink-setup
description: Set up a personal Daily Ink morning newspaper for the user from scratch - interview them about topics, sources, reading time and devices, build and verify config.yaml, preview the paper, configure Kindle delivery and deploy it to Docker or an always-on Mac, Windows or Linux computer. Use when the user says "set up my paper", "set up Daily Ink", or has just cloned this repo.
---

# Set up a Daily Ink paper

Follow the "Setup a new paper" section of AGENTS.md step by step. The short version:

1. **Where it runs**: ask which machine is on at delivery time (Docker on a NAS
   or server, or a Mac, Windows or Linux computer). Note it; it decides the
   deploy guide in step 7.
2. **Install**: venv + `pip install -e .`; copy `config.example.yaml` to
   `config.yaml` and `.env.example` to `.env` (don't overwrite existing ones).
3. **Interview**, a few questions at a time, with defaults: masthead and
   reader name; time zone and delivery time; reading minutes (target/max) and
   long read; ranked topics and regions; sources they already read; paid
   subscriptions; optional stock watchlist; number of Kindles; metered internet.
4. **Build config.yaml**: sections from topics; 15-40 interest keywords per
   section; 15-40 feeds from their own sources (`dailyink discover`) and
   `catalog/sources.yaml` (match `topics`, copy `suggest`). Test each new feed
   with `dailyink check-feeds --url ...` and set brief_only/longform/lookback
   from the verdict. Calibre recipes and cookies only for their subscriptions.
5. **Verify**: `dailyink doctor`, `dailyink check-feeds`,
   `dailyink preview --fresh` (add `--screenshots` if Playwright is available).
   Show them the line-up and the front page; tune with them.
6. **Delivery** (docs/delivery.md): they fill KINDLE_EMAIL, SMTP_USER,
   SMTP_PASSWORD in `.env` themselves (never ask for the values in chat); remind
   them to approve the sender at Amazon; `dailyink doctor --smtp`; then, with
   their OK, `dailyink run --ignore-seen`.
7. **Deploy** with the matching guide in `docs/`, confirm the scheduler is
   running, and tell them how to ask for changes later.

Finish with a short summary: masthead, delivery time and time zone, sections,
number of sources, where it runs, where logs are.
