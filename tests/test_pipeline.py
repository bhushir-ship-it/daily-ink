import io
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image as PILImage

from dailyink.clean import clean_html, plain_summary, to_eink_jpeg
from dailyink.config import Config, load_config
from dailyink.epub import build_epub, group_by_section
from dailyink.models import Article
from dailyink.sources.rss import is_paywall_teaser
from dailyink.state import State

ROOT = Path(__file__).resolve().parents[1]


def _png(w=400, h=300) -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", (w, h), (200, 30, 30)).save(buf, "PNG")
    return buf.getvalue()


def test_clean_html_strips_cruft_and_embeds_images():
    html = """
    <div class="post">
      <script>alert(1)</script>
      <p style="color:red" onclick="x()">Real <b>content</b> here.</p>
      <img src="https://cdn.example.com/chart.png" width="600">
      <img src="https://t.example.com/open?id=1" width="1" height="1">
      <div class="subscribe-widget"><p>Subscribe now</p></div>
      <p><a href="/p/other">a relative link</a></p>
      <iframe src="https://youtube.com/embed/x"></iframe>
    </div>"""
    body, images = clean_html(html, "https://example.substack.com/p/post",
                              lambda url: _png() if "chart" in url else None)
    assert "script" not in body and "iframe" not in body and "onclick" not in body
    assert "Subscribe now" not in body
    assert "<b>content</b>" in body
    assert 'href="https://example.substack.com/p/other"' in body
    assert len(images) == 1 and images[0].file_name.startswith("images/")
    assert f'src="{images[0].file_name}"' in body
    assert "open?id" not in body


def test_eink_jpeg_is_grayscale_and_downscaled():
    out = to_eink_jpeg(_png(2000, 1000), 800)
    im = PILImage.open(io.BytesIO(out))
    assert im.mode == "L" and im.width == 800
    assert to_eink_jpeg(_png(20, 20), 800) is None  # icons dropped


def test_summary_skips_captions():
    html = ("<figure><img src='x'><figcaption>Photographer: Someone</figcaption></figure>"
            "<p>The actual first paragraph of the story says something useful.</p>")
    assert plain_summary(html).startswith("The actual first paragraph")


def test_paywall_teaser_detection():
    assert is_paywall_teaser("<p>Intro.</p><p>Keep reading with a 7-day free trial</p>")
    assert is_paywall_teaser("<p>This post is for paid subscribers</p>")
    assert not is_paywall_teaser("<p>" + "word " * 50 + "</p>")


def test_state_dedupes_and_counts_editions(tmp_path):
    st = State(tmp_path / "seen.json")
    assert st.next_edition() == 1
    st.mark(["https://a", "https://b"], datetime.now(timezone.utc))
    st.save(1)
    st2 = State(tmp_path / "seen.json")
    assert st2.seen_urls() == {"https://a", "https://b"} and st2.next_edition() == 2
    # entries older than 30 days are forgotten
    st2.mark(["https://old"], datetime.now(timezone.utc) - timedelta(days=40))
    st2.save(2)
    assert "https://old" not in State(tmp_path / "seen.json").seen_urls()


def _article(title, section, source="Test Source"):
    return Article(title=title, url=f"https://example.com/{title}", source=source, section=section,
                   html="<p>" + "lorem ipsum " * 300 + "</p>", summary="A summary.",
                   published=datetime(2026, 11, 27, 5, tzinfo=timezone.utc))


def test_sections_follow_configured_order():
    arts = [_article("x", "Newsletters"), _article("y", "Bloomberg"), _article("z", "Other")]
    groups = group_by_section(arts, ["Bloomberg", "Substack", "Newsletters"])
    assert list(groups) == ["Bloomberg", "Newsletters", "Other"]


def test_build_epub(tmp_path):
    cfg = Config(title="Morning Ledger")
    arts = [_article("Lead story", "Bloomberg"), _article("Second", "Substack"), _article("Third", "Substack")]
    now = datetime(2026, 11, 27, 6, 30, tzinfo=ZoneInfo("America/New_York"))
    out = build_epub(arts, cfg, now, 7, tmp_path / "paper.epub")
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert z.read("mimetype") == b"application/epub+zip"
        front = z.read("EPUB/front.xhtml").decode()
        opf = z.read("EPUB/content.opf").decode()
    assert "Morning Ledger" in front and "No. 7" in front and "Friday, November 27, 2026" in front
    assert "EPUB/images/cover.jpg" in names and "EPUB/style/paper.css" in names
    assert 'href="style/paper.css"' in front
    assert "Morning Ledger: Fri Nov 27, 2026" in opf


def test_example_configs_load():
    cfg = load_config(ROOT / "config.example.yaml")
    assert cfg.title == "The Daily Ink"
    assert cfg.feeds and all(f.url.startswith("https://") for f in cfg.feeds)
    assert cfg.output_dir.is_absolute()
    assert not any(c.enabled for c in cfg.calibre)  # paywalled sources are opt-in
    for example in sorted((ROOT / "examples").glob("*.yaml")):
        load_config(example)


def test_unknown_config_keys_are_reported(tmp_path):
    import pytest

    from dailyink.config import ConfigError

    bad = tmp_path / "config.yaml"
    bad.write_text("title: X\nfeeds:\n  - url: https://x/feed\n    priorty: 3\n")
    with pytest.raises(ConfigError, match="priorty"):
        load_config(bad)


def test_substack_import_parse():
    from dailyink.substack_import import parse, to_yaml

    data = {"subscriptions": [
        {"publication": {"name": "Zeta Letter", "subdomain": "zeta", "custom_domain": None},
         "membership_state": "free_signup"},
        {"publication": {"name": "Alpha Notes", "subdomain": "alpha", "custom_domain": "www.alpha.com"},
         "membership_state": "subscribed"},
    ]}
    pubs = parse(data)
    assert [p["name"] for p in pubs] == ["Alpha Notes", "Zeta Letter"]
    assert pubs[0] == {"name": "Alpha Notes", "url": "https://www.alpha.com/feed", "paid": True}
    assert pubs[1]["url"] == "https://zeta.substack.com/feed" and not pubs[1]["paid"]
    out = to_yaml(pubs, "SUBSTACK_COOKIE")
    assert out.startswith("feeds:") and "# paid subscription" in out


def test_next_run_rolls_to_tomorrow():
    from dailyink.pipeline import next_run

    tz = ZoneInfo("Asia/Dubai")
    assert next_run(datetime(2026, 11, 27, 5, 0, tzinfo=tz), "06:30") == datetime(2026, 11, 27, 6, 30, tzinfo=tz)
    assert next_run(datetime(2026, 11, 27, 6, 30, tzinfo=tz), "06:30") == datetime(2026, 11, 28, 6, 30, tzinfo=tz)


# --- editor -----------------------------------------------------------------

from dailyink.config import BudgetConfig, MarketsConfig
from dailyink.editor import Editor


def _cfg(**budget):
    cfg = Config(
        section_order=["Middle East", "India", "Economy & Markets", "Tech & AI"],
        interests={"Middle East": ["Saudi", "UAE", "Dubai", "Aramco"],
                   "India": ["India", "RBI"],
                   "Tech & AI": ["AI", "Nvidia"]},
        budget=BudgetConfig(**budget),
        markets=MarketsConfig(enabled=True),
    )
    return cfg


def _story(title, words, section="Economy & Markets", priority=3, **kw):
    return Article(title=title, url=f"https://x/{title}", source="S", section=section,
                   html="<p>" + "word " * words + "</p>", priority=priority, **kw)


def test_auto_section_moves_story_to_matching_interest():
    cfg = _cfg()
    a = _story("Aramco raises Saudi output", 400, auto_section=True)
    b = _story("Aramco raises Saudi output", 400)  # fixed section: stays put
    ed = Editor(cfg)
    ed.score(a)
    ed.score(b)
    assert a.section == "Middle East" and b.section == "Economy & Markets"
    assert a.score > 2 * a.priority  # interest added


def test_ai_keyword_is_case_sensitive():
    cfg = _cfg()
    a = _story("He said the Thai rain was heavy", 300, auto_section=True)
    Editor(cfg).score(a)
    assert a.section == "Economy & Markets"


def test_budget_is_respected_and_spread_across_sections():
    cfg = _cfg(total_minutes=30, max_minutes=40, markets_minutes=2, briefs=6, brief_minutes=0.25,
               long_read_min_minutes=5, long_read_max_minutes=10, max_article_minutes=6)
    pool = []
    for i in range(8):  # ~3.5 min each
        pool.append(_story(f"Dubai story {i}", 800, auto_section=True))
        pool.append(_story(f"India story {i}", 800, auto_section=True))
        pool.append(_story(f"Nvidia AI story {i}", 800, auto_section=True))
    pool.append(_story("A long essay", 2000, section="Ideas", longform=True))  # ~8.7 min
    pool.append(_story("A huge essay", 9000, section="Ideas", longform=True, priority=5))  # too long
    ed = Editor(cfg).select(pool)
    assert 30 <= ed.minutes <= 40 + 1e-6  # reaches the target, never passes the ceiling
    assert ed.long_read is not None and ed.long_read.title == "A long essay"
    sections = {a.section for a in ed.articles}
    assert {"Middle East", "India", "Tech & AI"} <= sections
    assert len(ed.briefs) == 6
    printed = ed.printed
    assert len({id(a) for a in printed}) == len(printed)  # nothing twice


def test_teasers_and_brief_only_never_print_in_full():
    cfg = _cfg()
    pool = [_story("Short teaser", 60), _story("Link post", 600, brief_only=True)]
    ed = Editor(cfg).select(pool)
    assert ed.articles == [] and {a.title for a in ed.briefs} == {"Short teaser", "Link post"}


# --- markets ----------------------------------------------------------------

def _chart(closes, start=datetime(2025, 12, 1, 21, tzinfo=timezone.utc)):
    stamps = [int((start + timedelta(days=i)).timestamp()) for i in range(len(closes))]
    return {"chart": {"result": [{"meta": {"shortName": "Test Co", "currency": "USD"},
                                  "timestamp": stamps,
                                  "indicators": {"quote": [{"close": closes}]}}]}}


def test_parse_chart_computes_changes():
    from dailyink.markets import parse_chart

    # Daily closes from Dec 1: 100 for 31 days, 110 for 40 days, a gap, then 121.
    closes = [100.0] * 31 + [110.0] * 40 + [None, 121.0]
    q = parse_chart("TEST", _chart(closes))
    assert q.last == 121.0
    assert abs(q.day_pct - 10.0) < 1e-9  # 110 -> 121, skipping the missing close
    assert abs(q.month_pct - 10.0) < 1e-9  # a month ago the close was 110
    assert q.three_month_pct is None  # less than 3 months of history


def test_three_month_change_and_old_cache_entries():
    from dailyink.markets import Quote, parse_chart

    closes = [50.0] * 30 + [80.0] * 70 + [100.0]
    q = parse_chart("TEST", _chart(closes))
    assert abs(q.three_month_pct - 100.0) < 1e-9  # 50 -> 100
    old = {"symbol": "X", "name": "X", "currency": "USD", "last": 1.0, "day_pct": 1.0,
           "month_pct": 2.0, "ytd_pct": 3.0, "as_of": "2026-11-27", "spark": [1, 2]}
    assert Quote.from_cache(old).three_month_pct is None  # cache from the previous version loads


def test_markets_render_columns_and_stale_rows():
    from dailyink.markets import Quote, render

    up = Quote("AMZN", "Amazon.com", "USD", 254.12, 3.96, 5.0, 12.5, "2026-11-27")
    down = Quote("^VIX", "VIX", "USD", 23.81, -11.16, -2.0, None, "2026-11-27", stale=True)
    html, images = render({"My holdings": [up, down]})
    assert images == []
    for text in ("<th>3M</th>", ">AMZN<", ">VIX<", "Amazon.com", "254.12", "+3.96%", "&#8722;11.16%",
                 "+12.5%", "VIX*", "Not updated today"):
        assert text in html, text
    assert "spark" not in html and "^VIX" not in html


def test_promo_paragraphs_are_removed_but_stories_kept():
    html = ("<p>The central bank held rates and said subscribers to its bulletin will hear more.</p>"
            "<p>Want more Bloomberg Opinion? OPIN &lt;GO&gt;. Or you can subscribe to our daily newsletter.</p>"
            "<p>Sign up for the Next Africa newsletter and subscribe to the Next Africa podcast on Apple.</p>"
            "<p>Read more: Oil Rallies as OPEC Holds Output</p>")
    body, _ = clean_html(html, "https://x", None)
    assert "central bank held rates" in body
    assert "OPIN" not in body and "Next Africa" not in body and "Read more" not in body


def test_several_kindle_addresses():
    from dailyink.mailer import kindle_addresses

    assert kindle_addresses("a_1@kindle.com") == ["a_1@kindle.com"]
    assert kindle_addresses("a_1@kindle.com, b_2@kindle.com") == ["a_1@kindle.com", "b_2@kindle.com"]
    assert kindle_addresses(" a@kindle.com;b@kindle.com ,") == ["a@kindle.com", "b@kindle.com"]


def test_send_to_kindle_sends_one_email_each(tmp_path, monkeypatch):
    import smtplib

    from dailyink import mailer
    from dailyink.config import EmailConfig

    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, u, p): pass
        def send_message(self, msg):
            if msg["To"].startswith("bad"):
                raise smtplib.SMTPRecipientsRefused({})
            sent.append(msg["To"])

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("KINDLE_EMAIL", "one@kindle.com, bad@kindle.com, two@kindle.com")
    monkeypatch.setenv("SMTP_USER", "me@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "x")
    f = tmp_path / "paper.epub"
    f.write_bytes(b"epub")
    mailer.send_to_kindle(f, "Morning Ledger", EmailConfig())
    assert sent == ["one@kindle.com", "two@kindle.com"]  # the bad one didn't stop the rest


def test_briefs_link_inside_the_paper_not_to_the_web(tmp_path):
    cfg = Config(title="Morning Ledger")
    full = [_article("Lead story", "Middle East")]
    with_body = _article("Brief with a body", "India")  # 600 words: gets a page
    teaser = Article(title="Headline only", url="https://ft.com/x", source="FT", section="Economy",
                     html="<p>Just a teaser line.</p>", summary="Just a teaser line.")
    now = datetime(2026, 11, 28, 6, 30, tzinfo=ZoneInfo("Asia/Dubai"))
    out = build_epub(full, cfg, now, 3, tmp_path / "p.epub", briefs=[with_body, teaser])
    with zipfile.ZipFile(out) as z:
        briefs = z.read("EPUB/briefs.xhtml").decode()
        front = z.read("EPUB/front.xhtml").decode()
        names = z.namelist()
        brief_page = z.read("EPUB/b000.xhtml").decode()
    assert "EPUB/b000.xhtml" in names and "EPUB/b001.xhtml" not in names
    assert 'href="b000.xhtml"' in briefs and "Headline only" in briefs
    assert 'href="http' not in briefs  # nothing on In Brief opens the web browser
    assert 'href="https://ft.com' not in front and 'href="briefs.xhtml"' in front
    assert 'href="briefs.xhtml"' in brief_page  # "back to In Brief"
