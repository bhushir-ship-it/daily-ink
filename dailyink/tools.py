"""Checks and helpers designed for setup by a person or a coding agent.

Each command prints a short human-readable report, and `--json` where it
helps an agent parse the result. None of them send email (doctor --smtp
logs in to the mail server but sends nothing).
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
import statistics
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import feedparser
import requests
from bs4 import BeautifulSoup

from .config import Config, ConfigError, FeedConfig, load_config
from .http import session
from .mailer import kindle_addresses
from .sources.calibre import find_ebook_convert
from .sources.rss import fetch_feed, is_paywall_teaser

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# doctor


@dataclass
class Check:
    status: str  # OK, WARN, FAIL
    item: str
    detail: str = ""


def doctor(config_path: Path, smtp: bool = False) -> list[Check]:
    out: list[Check] = []
    if not config_path.exists():
        return [Check("FAIL", "config", f"{config_path} not found; copy config.example.yaml to config.yaml")]
    try:
        cfg = load_config(config_path)
        out.append(Check("OK", "config", f"{config_path.name} parsed: {len(cfg.feeds)} feeds, "
                                         f"{sum(c.enabled for c in cfg.calibre)} Calibre source(s) on"))
    except (ConfigError, Exception) as e:  # noqa: BLE001
        return [Check("FAIL", "config", str(e))]

    try:
        ZoneInfo(cfg.timezone)
        out.append(Check("OK", "timezone", cfg.timezone))
    except (ZoneInfoNotFoundError, ValueError):
        out.append(Check("FAIL", "timezone", f"{cfg.timezone!r} is not an IANA name like Asia/Dubai"))

    try:
        h, m = (int(x) for x in cfg.schedule.split(":"))
        assert 0 <= h < 24 and 0 <= m < 60
        out.append(Check("OK", "schedule", f"daily at {cfg.schedule} {cfg.timezone}"))
    except Exception:  # noqa: BLE001
        out.append(Check("FAIL", "schedule", f"{cfg.schedule!r} should be HH:MM"))

    if not cfg.feeds and not any(c.enabled for c in cfg.calibre):
        out.append(Check("FAIL", "sources", "no feeds and no Calibre sources enabled"))
    secs = set(cfg.section_order)
    stray = sorted({f.section for f in cfg.feeds} - secs - {cfg.long_read_section})
    if stray:
        out.append(Check("WARN", "sections", f"feeds use sections not in section_order: {', '.join(stray)} "
                                             "(they'll be printed after the listed ones)"))
    missing_interest = sorted(s for s in cfg.interests if s not in secs)
    if missing_interest:
        out.append(Check("WARN", "interests", f"interest sections not in section_order: {', '.join(missing_interest)}"))

    if any(c.enabled for c in cfg.calibre):
        exe = find_ebook_convert(cfg)
        out.append(Check("OK", "calibre", exe) if exe else
                   Check("FAIL", "calibre", "ebook-convert not found: install Calibre or set calibre_path"))

    for p in (cfg.output_dir, cfg.state_file.parent):
        try:
            p.mkdir(parents=True, exist_ok=True)
            test = p / ".write-test"
            test.write_text("x")
            test.unlink()
            out.append(Check("OK", "writable", str(p)))
        except OSError as e:
            out.append(Check("FAIL", "writable", f"{p}: {e}"))

    if not cfg.email.enabled:
        out.append(Check("WARN", "email", "disabled: EPUBs are only written to output_dir"))
        return out
    e = cfg.email
    values = {}
    for label, var in (("Kindle address", e.kindle_address_env), ("sender", e.sender_env),
                       ("password", e.password_env)):
        v = os.environ.get(var)
        values[var] = v
        if not v or v.startswith(("yourname_", "you@", "abcd ")):
            out.append(Check("FAIL", "env", f"{var} ({label}) is not set in .env"))
        else:
            shown = "set" if var == e.password_env else v
            out.append(Check("OK", "env", f"{var} = {shown}"))
    addrs = kindle_addresses(values.get(e.kindle_address_env) or "")
    bad = [a for a in addrs if not a.lower().endswith(("@kindle.com", "@free.kindle.com"))]
    if bad:
        out.append(Check("WARN", "kindle", f"not a @kindle.com address: {', '.join(bad)} "
                                           "(fine if you meant to email somewhere else)"))
    if smtp and all(values.values()):
        try:
            ctx = ssl.create_default_context()
            if e.smtp_port == 465:
                s = smtplib.SMTP_SSL(e.smtp_host, e.smtp_port, context=ctx, timeout=30)
            else:
                s = smtplib.SMTP(e.smtp_host, e.smtp_port, timeout=30)
                s.starttls(context=ctx)
            with s:
                s.login(values[e.sender_env], values[e.password_env])
            out.append(Check("OK", "smtp", f"logged in to {e.smtp_host} as {values[e.sender_env]} (nothing sent)"))
        except smtplib.SMTPAuthenticationError:
            out.append(Check("FAIL", "smtp", "login rejected: for Gmail use an app password, not your normal password"))
        except Exception as ex:  # noqa: BLE001
            out.append(Check("FAIL", "smtp", f"{type(ex).__name__}: {ex}"))
    elif not smtp:
        out.append(Check("WARN", "smtp", "not tested (run `dailyink doctor --smtp` to test the login)"))
    return out


# --------------------------------------------------------------------------
# discover

COMMON_FEED_PATHS = ["/feed", "/rss", "/feed.xml", "/rss.xml", "/atom.xml", "/index.xml",
                     "/feeds/posts/default", "/blog/feed", "/news/rss"]


@dataclass
class FoundFeed:
    url: str
    title: str
    entries: int
    last_post_days: float | None


def _probe_feed(s: requests.Session, url: str) -> FoundFeed | None:
    try:
        r = s.get(url, timeout=20)
    except requests.RequestException:
        return None
    if r.status_code != 200:
        return None
    f = feedparser.parse(r.content)
    if not f.entries or f.bozo and not f.feed.get("title"):
        return None
    times = [e.get("published_parsed") or e.get("updated_parsed") for e in f.entries]
    times = [time.mktime(t) for t in times if t]
    last = (time.time() - max(times)) / 86400 if times else None
    return FoundFeed(r.url, f.feed.get("title", ""), len(f.entries), last)


def discover(site: str) -> list[FoundFeed]:
    """Find RSS/Atom feeds for a site: <link rel=alternate> tags, then common paths."""
    if not site.startswith("http"):
        site = "https://" + site
    s = session()
    candidates: list[str] = []
    direct = _probe_feed(s, site)
    if direct:
        return [direct]
    try:
        r = s.get(site, timeout=20)
        soup = BeautifulSoup(r.text, "lxml")
        for link in soup.find_all("link", href=True):
            rel = " ".join(link.get("rel") or []).lower()
            typ = (link.get("type") or "").lower()
            if "alternate" in rel and ("rss" in typ or "atom" in typ):
                candidates.append(urljoin(r.url, link["href"]))
        base = f"{urlparse(r.url).scheme}://{urlparse(r.url).netloc}"
    except requests.RequestException:
        base = site.rstrip("/")
    candidates += [base + p for p in COMMON_FEED_PATHS]
    found, seen = [], set()
    for c in candidates:
        if c in seen:
            continue
        seen.add(c)
        f = _probe_feed(s, c)
        if f and f.url not in {x.url for x in found}:
            found.append(f)
        if len(found) >= 3:
            break
    return found


# --------------------------------------------------------------------------
# check-feeds


@dataclass
class FeedReport:
    url: str
    name: str
    http: str
    posts_7d: int
    sample_words: list[int]
    verdict: str  # full-text, teaser, paywalled, stale, broken
    advice: str


def check_feed(feed: FeedConfig, days: int = 7) -> FeedReport:
    s = session()
    name = feed.name or feed.url
    try:
        r = s.get(feed.url, timeout=30)
    except requests.RequestException as e:
        return FeedReport(feed.url, name, type(e).__name__, 0, [], "broken", "unreachable from here")
    if r.status_code != 200:
        return FeedReport(feed.url, name, str(r.status_code), 0, [], "broken",
                          "blocked or moved; try `dailyink discover <site>`")
    parsed = feedparser.parse(r.content)
    name = feed.name or parsed.feed.get("title") or feed.url
    now = time.time()
    stamps = [e.get("published_parsed") or e.get("updated_parsed") for e in parsed.entries]
    stamps = [time.mktime(t) for t in stamps if t]
    recent = sum(1 for t in stamps if now - t < days * 86400)
    if not parsed.entries:
        return FeedReport(feed.url, name, "200", 0, [], "broken", "not a feed (no entries)")
    if stamps and now - max(stamps) > 60 * 86400:
        return FeedReport(feed.url, name, "200", 0, [], "stale", "no posts in 60 days")

    probe_cfg = Config(images=False)
    sample = FeedConfig(url=feed.url, max_articles=2, cookie_env=feed.cookie_env, full_text=feed.full_text)
    window = datetime.now(timezone.utc) - timedelta(days=max(days, 30))
    arts = fetch_feed(sample, probe_cfg, window, set())
    words = [a.word_count for a in arts]
    if not arts:
        # Everything was a paywall teaser or empty.
        raw = parsed.entries[0].get("summary", "")
        verdict = "paywalled" if is_paywall_teaser(raw) else "teaser"
        return FeedReport(feed.url, name, "200", recent, [], verdict,
                          "use brief_only: true, or a cookie_env if you subscribe")
    med = statistics.median(words)
    if med < 150:
        return FeedReport(feed.url, name, "200", recent, words, "teaser",
                          "headlines only: add with brief_only: true")
    advice = "good daily source" if recent >= 5 else ("weekly-ish: set lookback_hours: 168" if recent else
                                                     "quiet this week: set lookback_hours: 168")
    if med > 2500:
        advice += "; long pieces: longform: true"
    return FeedReport(feed.url, name, "200", recent, words, "full-text", advice)


def check_feeds(feeds: list[FeedConfig], days: int = 7) -> list[FeedReport]:
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(lambda f: check_feed(f, days), feeds))


# --------------------------------------------------------------------------
# preview


def unpack_preview(epub_path: Path, dest: Path) -> Path:
    """Unzip the EPUB so its pages open in any browser. Returns the front page."""
    if dest.exists():
        for p in sorted(dest.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(epub_path) as z:
        z.extractall(dest)
    front = next(dest.rglob("front.xhtml"))
    # Browsers render .xhtml fine; add an index.html that jumps to the front page.
    (dest / "index.html").write_text(
        f'<!DOCTYPE html><meta http-equiv="refresh" content="0; url={front.relative_to(dest).as_posix()}">',
        encoding="utf-8")
    return front


def screenshots(front: Path, out_dir: Path, width: int = 600) -> list[Path]:
    """Render key pages to PNG with Playwright, if it's installed. Optional."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    shots = []
    pages = ["front.xhtml", "markets.xhtml", "briefs.xhtml"]
    root = front.parent
    arts = sorted(root.glob("a[0-9][0-9][0-9].xhtml"))[:2]
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": width, "height": 860}, device_scale_factor=2)
        for name in pages + [a.name for a in arts]:
            f = root / name
            if not f.exists():
                continue
            page.goto(f.as_uri())
            target = out_dir / (f.stem + ".png")
            page.screenshot(path=str(target), full_page=True)
            shots.append(target)
        b.close()
    return shots


def to_json(items) -> str:
    return json.dumps([asdict(i) for i in items], indent=2)
