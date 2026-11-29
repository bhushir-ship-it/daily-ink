"""Build one edition: fetch, edit, typeset, send."""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import markets
from .config import Config, load_config
from .dates import long_date
from .editor import Edition, Editor
from .epub import build_epub
from .mailer import send_to_kindle
from .sources.calibre import fetch_calibre
from .sources.rss import fetch_feed
from .state import State

log = logging.getLogger("dailyink")


@dataclass
class Result:
    epub: Path | None
    edition: Edition | None
    candidates: int
    sent: bool


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "paper"


def gather(cfg: Config, now: datetime, seen: set[str], calibre: bool = True) -> list:
    since = now - timedelta(hours=cfg.lookback_hours)
    articles = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(fetch_feed, f, cfg, since, seen) for f in cfg.feeds]
        if calibre:
            futures += [pool.submit(fetch_calibre, c, cfg, seen) for c in cfg.calibre if c.enabled]
        for f in futures:
            try:
                articles.extend(f.result())
            except Exception:  # noqa: BLE001 - one broken source mustn't sink the paper
                log.exception("a source failed")
    # The same story can appear in two feeds; keep the first.
    unique, urls = [], set()
    for a in articles:
        if a.url not in urls:
            urls.add(a.url)
            unique.append(a)
    return unique


def run_once(cfg: Config, *, send: bool = True, ignore_seen: bool = False, save: bool = True,
             calibre: bool = True, now: datetime | None = None) -> Result:
    now = now or datetime.now(ZoneInfo(cfg.timezone))
    state = State(cfg.state_file)
    seen = set() if ignore_seen else state.seen_urls()

    candidates = gather(cfg, now, seen, calibre=calibre)
    if not candidates:
        log.warning("nothing new in the last %d hours; no edition today", cfg.lookback_hours)
        return Result(None, None, 0, False)

    markets_html, markets_images = "", []
    if cfg.markets.enabled and cfg.markets.groups:
        try:
            markets_html, markets_images = markets.render(markets.fetch_all(cfg.markets))
        except Exception:  # noqa: BLE001 - a markets outage shouldn't stop the paper
            log.exception("markets page failed; continuing without it")

    ed = Editor(cfg, now).select(candidates, markets_page=bool(markets_html))
    if ed.long_read:
        ed.long_read.section = cfg.long_read_section
    full = ed.articles + ([ed.long_read] if ed.long_read else [])
    log.info("editor: %d candidates -> %d full, %s long read, %d briefs, ~%.0f min",
             len(candidates), len(ed.articles), "1" if ed.long_read else "no", len(ed.briefs), ed.minutes)
    for a in full:
        a.embed_images()

    edition = state.next_edition()
    out = cfg.output_dir / f"{slugify(cfg.title)}-{now:%Y-%m-%d}.epub"
    build_epub(full, cfg, now, edition, out, briefs=ed.briefs, markets_html=markets_html,
               markets_images=markets_images, total_minutes=ed.minutes)

    sent = False
    if send and cfg.email.enabled:
        send_to_kindle(out, f"{cfg.title}: {long_date(now)}", cfg.email)
        sent = True
    if save and (sent or not cfg.email.enabled):
        state.mark([a.url for a in ed.printed], now)
        state.save(edition)
    log.info("edition %d: %d articles + %d briefs -> %s", edition, len(full), len(ed.briefs), out)
    return Result(out, ed, len(candidates), sent)


def next_run(now: datetime, hhmm: str) -> datetime:
    hour, minute = (int(x) for x in hhmm.split(":"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return target if target > now else target + timedelta(days=1)


def run_scheduled(config_path: Path, at: str | None = None, run_now: bool = False) -> None:
    """Stay running and publish every day (for Docker or an always-on computer).

    The config is re-read before every edition, so edits take effect the next
    morning without a restart. A failed edition is logged and the loop carries on.
    """
    cfg = load_config(config_path)
    at = at or cfg.schedule
    tz = ZoneInfo(cfg.timezone)
    if run_now:
        _safe_run(config_path)
    while True:
        target = next_run(datetime.now(tz), at)
        log.info("next edition at %s", target.strftime("%a %d %b %H:%M %Z"))
        while (remaining := (target - datetime.now(tz)).total_seconds()) > 0:
            time.sleep(min(remaining, 300))  # wake every 5 min so clock changes can't stall us
        _safe_run(config_path)


def _safe_run(config_path: Path) -> None:
    try:
        run_once(load_config(config_path))
    except Exception:  # noqa: BLE001 - keep the scheduler alive; tomorrow is another edition
        log.exception("edition failed")
