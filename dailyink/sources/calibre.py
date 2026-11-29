"""Any Calibre news recipe as a source.

Calibre (calibre-ebook.com) ships hundreds of community-maintained "news
recipes" for publications whose sites are hard to scrape. We let
`ebook-convert <Recipe>.recipe out.epub` do the fetching, then lift the
articles out of the EPUB it produces and re-typeset them in our own paper.

Only enable recipes for publications you subscribe to, and follow their terms.
"""

from __future__ import annotations

import logging
import re
import posixpath
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlparse

from bs4 import BeautifulSoup
from ebooklib import epub

from ..clean import clean_html, plain_summary
from ..config import CalibreSource, Config
from ..models import Article

log = logging.getLogger(__name__)

# Fake origin so urljoin() can resolve relative image paths inside the EPUB.
EPUB_ORIGIN = "http://calibre-epub.invalid/"


# Where Calibre usually lives when ebook-convert isn't on PATH.
CALIBRE_LOCATIONS = [
    "/Applications/calibre.app/Contents/MacOS/ebook-convert",
    r"C:\Program Files\Calibre2\ebook-convert.exe",
    r"C:\Program Files (x86)\Calibre2\ebook-convert.exe",
    "/opt/calibre/ebook-convert",
]


def find_ebook_convert(cfg: Config) -> str | None:
    if cfg.calibre_path:
        return cfg.calibre_path if Path(cfg.calibre_path).exists() else None
    found = shutil.which("ebook-convert")
    if found:
        return found
    return next((p for p in CALIBRE_LOCATIONS if os.path.exists(p)), None)


def fetch_calibre(src: CalibreSource, cfg: Config, seen: set[str]) -> list[Article]:
    exe = find_ebook_convert(cfg)
    label = src.name or src.recipe
    if not exe:
        log.error("%s: Calibre's ebook-convert not found; install Calibre or set calibre_path", label)
        return []

    with tempfile.TemporaryDirectory(prefix="dailyink-calibre-") as tmp:
        out = Path(tmp) / "recipe.epub"
        recipe = src.recipe if src.recipe.endswith(".recipe") else f"{src.recipe}.recipe"
        cmd = [exe, recipe, str(out), *src.extra_args]
        log.info("%s: running %s", label, " ".join(cmd))
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=src.timeout_minutes * 60
            )
        except subprocess.TimeoutExpired:
            log.error("%s: Calibre recipe timed out after %d min", label, src.timeout_minutes)
            return []
        if proc.returncode != 0 or not out.exists():
            log.error("%s: Calibre recipe failed (exit %s):\n%s", label, proc.returncode,
                      proc.stdout[-3000:] + proc.stderr[-3000:])
            return []
        return articles_from_calibre_epub(out, src, cfg, seen)


def articles_from_calibre_epub(path: Path, src: CalibreSource, cfg: Config, seen: set[str]) -> list[Article]:
    book = epub.read_epub(str(path), options={"ignore_ncx": False})
    items = {it.get_name(): it for it in book.get_items()}

    def fetch_image(url: str) -> bytes | None:
        if not url.startswith(EPUB_ORIGIN):
            return None
        name = unquote(urlparse(url).path.lstrip("/"))
        item = items.get(name) or items.get(posixpath.normpath(name))
        return item.get_content() if item else None

    wanted = {s.lower() for s in src.include_sections}
    unwanted = {s.lower() for s in src.exclude_sections}
    source_name = src.name or book.title or src.recipe
    bonus = {k.lower(): v for k, v in src.section_bonus.items()}
    articles: list[Article] = []
    urls: set[str] = set()
    for section_title, title, href in _walk_toc(book.toc):
        if len(articles) >= src.max_articles:
            break
        sec = (section_title or "").lower()
        if (wanted and sec not in wanted) or sec in unwanted:
            continue
        name = href.split("#", 1)[0]
        item = items.get(name)
        if item is None:
            continue
        raw = item.get_content().decode("utf-8", errors="replace")
        url = _original_url(raw) or f"calibre:{src.recipe}:{title}"
        if url in seen or url in urls:
            continue  # the recipe lists some stories under several sections
        urls.add(url)
        raw, author, deck = _split_meta(raw)

        body, _ = clean_html(raw, EPUB_ORIGIN + name, None, cfg.max_image_width)
        body = _tidy(body, title)
        if not body:
            continue
        finalize = None
        if cfg.images:
            def finalize(raw=raw, name=name, title=title):
                html, images = clean_html(raw, EPUB_ORIGIN + name, fetch_image, cfg.max_image_width)
                return _tidy(html, title), images
        articles.append(
            Article(
                title=title,
                url=url,
                source=source_name,
                section=src.section,
                html=body,
                author=author,
                summary=deck or plain_summary(body),
                priority=src.priority,
                auto_section=src.auto_section,
                category=section_title,
                bonus=bonus.get(sec, 0),
                finalize=finalize,
            )
        )
    log.info("%s: %d article(s)", source_name, len(articles))
    return articles


def _walk_toc(toc, section: str | None = None):
    """Yield (section_title, article_title, href) for every leaf in the TOC."""
    for node in toc:
        if isinstance(node, tuple):
            head, children = node
            yield from _walk_toc(children, getattr(head, "title", None))
        elif isinstance(node, epub.Link):
            if section is None:
                continue  # top-level links are calibre's own index pages
            yield section, node.title, node.href


def _original_url(raw: str) -> str | None:
    """Some recipes store the source URL in the headline's title attribute;
    others put it in calibre's navbar ('downloaded by calibre from <URL>')."""
    soup = BeautifulSoup(raw, "lxml")
    h = soup.find(["h1", "h2"], title=lambda t: t and t.startswith("http"))
    if h:
        return h["title"]
    for bar in soup.find_all(class_=lambda c: c and "calibre_navbar" in c):
        for a in bar.find_all("a", href=True):
            if a["href"].startswith("http") and "calibre-ebook.com" not in a["href"]:
                return a["href"]
    return None


def _split_meta(raw: str) -> tuple[str, str | None, str | None]:
    """Pull byline (.auth) and standfirst (.subhead) out of the recipe's HTML,
    and drop the category label (.cat), so the body starts with the story."""
    soup = BeautifulSoup(raw, "lxml")
    author = deck = None
    auth = soup.find(class_="auth")
    if auth:
        text = auth.get_text(" ", strip=True)
        m = re.match(r"(?:By\s+)?(.+?)\s*(?:\||$)", text)
        author = m.group(1).strip() if m and m.group(1) else None
        auth.decompose()
    sub = soup.find(class_="subhead")
    if sub:
        deck = sub.get_text(" ", strip=True) or None
    for tag in soup.find_all(class_=["cat", "time"]):
        tag.decompose()
    return str(soup), author, deck


def _tidy(body: str, title: str) -> str:
    soup = BeautifulSoup(body, "lxml")
    root = soup.body or soup
    # Our template prints the headline; drop the recipe's copy of it.
    first_h = root.find(["h1", "h2"])
    if first_h and first_h.get_text(strip=True) == title.strip():
        first_h.decompose()
    # Internal calibre links point into the throwaway EPUB.
    for a in root.find_all("a", href=True):
        if a["href"].startswith(EPUB_ORIGIN):
            a.unwrap()
    return "".join(str(c) for c in root.contents).strip()
