---
name: daily-ink-add-source
description: Add a news source, newsletter, blog or Substack to a Daily Ink paper - find its RSS feed, test it for freshness and full text, and add it to config.yaml with the right section, priority and settings. Use when the user says "add <site/newsletter> to my paper" or pastes a URL to include.
---

# Add a source

1. If you only have a name, find the site. Then find the feed:
   `dailyink discover <site>` (Substack: `<publication URL>/feed`).
   Check `catalog/sources.yaml` first; it may already list it with settings.
2. Test it: `dailyink check-feeds --url <feed>`.
3. Add it to `feeds:` in `config.yaml` based on the verdict:
   - `full-text`, frequent: `max_articles` 4-12; `auto_section: true` if it
     covers many topics.
   - `full-text`, weekly: `max_articles: 1`, `lookback_hours: 168`,
     `longform: true` if posts are long.
   - `teaser`/headlines: `brief_only: true`.
   - `paywalled`: only with `cookie_env` if they subscribe; otherwise explain
     and skip. A big paywalled publication they subscribe to may have a Calibre
     recipe instead (`ebook-convert --list-recipes`).
   - `broken`/`stale`: don't add; tell them why.
   Set `section` (one of `section_order`) and `priority` (5 must-read, 3
   normal, 1 filler). If it brings a new topic, add keywords to `interests`.
4. Run `dailyink doctor`, then `dailyink preview` and tell them whether the
   source made today's line-up and why (score, budget).
