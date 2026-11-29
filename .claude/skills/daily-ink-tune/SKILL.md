---
name: daily-ink-tune
description: Adjust an existing Daily Ink paper based on the reader's feedback - length, topic balance, sections, long read, briefs, markets page, delivery time, sources that over- or under-perform. Use when the user says things like "too long", "more India", "less US politics", "the long read is too heavy", "add my stocks", or "change the delivery time".
---

# Tune the paper

1. Save a copy of `config.yaml` (`config.yaml.bak-YYYYMMDD`) before editing.
2. Translate the feedback with the "Tuning requests and what to change" table
   in AGENTS.md. Prefer the smallest change that does it: keywords and
   priorities first, then budget and section caps, then adding/removing feeds.
3. To see why the paper looks the way it does, run `dailyink preview` (or
   `--fresh`): it prints every printed story with its section, source,
   minutes and score. Low-scoring sources and missing topics show up there.
4. Re-run `dailyink doctor` and `dailyink preview`, and tell them in a few
   lines what changed in the line-up (before vs after).
5. Changes take effect at the next edition; no restart needed (Docker:
   `config.yaml` is re-read each morning). Only `TZ` in docker-compose.yml
   needs a container restart.
