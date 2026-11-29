from __future__ import annotations

import os
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml


class ConfigError(ValueError):
    pass


@dataclass
class FeedConfig:
    url: str
    name: str | None = None  # overrides the feed's own title
    section: str = "News"  # fallback section (see auto_section)
    max_articles: int = 3  # candidates fetched per run; the editor decides what's printed
    priority: int = 3  # 1 (filler) to 5 (must read); feeds the editor's score
    auto_section: bool = False  # move stories to the best-matching interest section
    longform: bool = False  # eligible for the daily long read
    brief_only: bool = False  # short items (link blogs etc.): only ever used as briefs
    lookback_hours: int | None = None  # overrides the global window (weekly writers)
    full_text: bool = True  # fetch the web page when the feed only has a teaser
    cookie_env: str | None = None  # env var holding a Cookie header for paid posts


@dataclass
class CalibreSource:
    """Any Calibre news recipe ("The Economist", "Bloomberg", "The Atlantic"...).

    Calibre ships hundreds of community-maintained recipes. Only enable
    recipes for publications you subscribe to, and follow their terms.
    """

    recipe: str  # built-in recipe title, or a path to a .recipe file
    enabled: bool = False
    name: str | None = None  # source name shown in bylines (default: recipe title)
    section: str = "News"  # fallback section
    priority: int = 3
    auto_section: bool = True
    max_articles: int = 60  # candidates handed to the editor
    include_sections: list[str] = field(default_factory=list)  # recipe sections to keep; empty = all
    exclude_sections: list[str] = field(default_factory=list)
    section_bonus: dict[str, int] = field(default_factory=dict)  # recipe section -> score bonus
    extra_args: list[str] = field(default_factory=list)  # passed straight to ebook-convert
    timeout_minutes: int = 20


@dataclass
class BudgetConfig:
    """How the editor fills a reading time."""

    total_minutes: float = 30  # target: stop adding stories once this is reached
    max_minutes: float = 40  # hard ceiling: the last story added may overshoot up to here
    words_per_minute: int = 230
    markets_minutes: float = 2  # time set aside for the markets page (only if it's built)
    long_read_max_minutes: float = 10  # the one long read; 0 turns it off
    long_read_min_minutes: float = 5
    max_article_minutes: float = 6  # longer pieces become briefs (unless chosen as the long read)
    min_article_words: int = 150  # shorter bodies are teasers: brief only
    section_minutes: dict[str, float] = field(default_factory=dict)  # per-section caps
    briefs: int = 12  # "In brief" items
    briefs_per_section: int = 4
    brief_minutes: float = 0.25


@dataclass
class MarketsConfig:
    enabled: bool = False
    groups: dict[str, list[str]] = field(default_factory=dict)  # heading -> Yahoo symbols
    labels: dict[str, str] = field(default_factory=dict)  # symbol -> display name
    tickers: dict[str, str] = field(default_factory=dict)  # symbol -> short ticker shown
    cache_file: Path = Path("state/markets.json")


@dataclass
class EmailConfig:
    enabled: bool = True  # false: just build EPUBs into output_dir
    kindle_address_env: str = "KINDLE_EMAIL"
    sender_env: str = "SMTP_USER"
    password_env: str = "SMTP_PASSWORD"
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465

    @property
    def kindle_address(self) -> str:
        return _require_env(self.kindle_address_env)

    @property
    def sender(self) -> str:
        return _require_env(self.sender_env)

    @property
    def password(self) -> str:
        return _require_env(self.password_env)


@dataclass
class Config:
    title: str = "The Daily Ink"
    tagline: str = "All the news I actually read"
    reader_name: str | None = None  # shown in the colophon: "Compiled 6:30 AM for <name>"
    timezone: str = "UTC"
    schedule: str = "06:30"  # used by `dailyink schedule` when no time is given
    lookback_hours: int = 26
    images: bool = True
    max_image_width: int = 800
    output_dir: Path = Path("output")
    state_file: Path = Path("state/seen.json")
    calibre_path: str | None = None  # ebook-convert location if it isn't on PATH
    section_order: list[str] = field(default_factory=list)
    long_read_section: str = "The Long Read"
    interests: dict[str, list[str]] = field(default_factory=dict)  # section -> keywords
    skip_titles: list[str] = field(default_factory=list)  # regexes; matching headlines are dropped
    feeds: list[FeedConfig] = field(default_factory=list)
    calibre: list[CalibreSource] = field(default_factory=list)
    budget: BudgetConfig = field(default_factory=BudgetConfig)
    markets: MarketsConfig = field(default_factory=MarketsConfig)
    email: EmailConfig = field(default_factory=EmailConfig)


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Environment variable {name} is not set (see .env.example)")
    return value


def _build(cls, data, where: str):
    """Construct a dataclass, turning unknown keys into a readable error."""
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError(f"{where}: expected a mapping, got {type(data).__name__}")
    known = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {', '.join(unknown)}; "
                          f"allowed: {', '.join(sorted(known))}")
    try:
        return cls(**data)
    except TypeError as e:
        raise ConfigError(f"{where}: {e}") from None


def load_config(path: str | Path) -> Config:
    path = Path(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    base = path.parent

    feeds = [_build(FeedConfig, f, f"feeds[{i}]") for i, f in enumerate(raw.pop("feeds", None) or [])]
    calibre = [_build(CalibreSource, c, f"calibre[{i}]") for i, c in enumerate(raw.pop("calibre", None) or [])]
    budget = _build(BudgetConfig, raw.pop("budget", None), "budget")
    markets = _build(MarketsConfig, raw.pop("markets", None), "markets")
    email = _build(EmailConfig, raw.pop("email", None), "email")

    cfg = _build(Config, raw, "config")
    cfg.feeds, cfg.calibre, cfg.budget, cfg.markets, cfg.email = feeds, calibre, budget, markets, email
    # Relative paths are relative to the config file, not the cwd, so schedulers
    # and Docker can run the app from anywhere.
    cfg.output_dir = (base / cfg.output_dir).resolve()
    cfg.state_file = (base / cfg.state_file).resolve()
    cfg.markets.cache_file = (base / Path(cfg.markets.cache_file)).resolve()
    return cfg
