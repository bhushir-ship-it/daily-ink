"""The editor: score every candidate story and fit the paper into a reading budget.

Each story gets a score from
  - the source's priority (1-5, set per feed in config.yaml),
  - how strongly it matches your interests (keywords per section, title hits
    count triple),
  - a bonus for the source's own section (Calibre recipes: section_bonus),
  - a little recency.

Stories from sources marked auto_section move to the interest section they
match best, so a wire story about Aramco lands in "Middle East".

Then the budget is filled (aiming for total_minutes, never past max_minutes)
in this order:
  1. the markets page (fixed allowance),
  2. one long read from a long-form source,
  3. full articles, round-robin across sections in section_order, best first,
     within each section's cap,
  4. "In brief": the next best stories as headline + two lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from .config import Config
from .models import Article

TITLE_WEIGHT = 3
MAX_INTEREST = 12
OFF_TOPIC_PENALTY = 4  # general news (auto_section sources) matching none of your interests


@dataclass
class Edition:
    articles: list[Article] = field(default_factory=list)  # printed in full, in section order
    long_read: Article | None = None
    briefs: list[Article] = field(default_factory=list)
    minutes: float = 0.0

    @property
    def printed(self) -> list[Article]:
        return self.articles + ([self.long_read] if self.long_read else []) + self.briefs


def _compile(keywords: list[str]) -> list[re.Pattern]:
    pats = []
    for k in keywords:
        # Short all-caps terms (AI, UAE, RBI, GDP) match case-sensitively so
        # "AI" doesn't fire on "said" or "Thai".
        flags = 0 if (k.isupper() and len(k) <= 5) else re.I
        pats.append(re.compile(r"(?<![\w-])" + re.escape(k) + r"(?![\w-])", flags))
    return pats


class Editor:
    def __init__(self, cfg: Config, now: datetime | None = None):
        self.cfg = cfg
        self.now = now or datetime.now(timezone.utc)
        self.interests = {sec: _compile(words) for sec, words in cfg.interests.items()}
        self.skip = re.compile("|".join(cfg.skip_titles), re.I) if cfg.skip_titles else None

    # -- scoring -------------------------------------------------------------

    def interest_scores(self, a: Article) -> dict[str, int]:
        lead = " ".join(BeautifulSoup(a.html, "lxml").get_text(" ").split()[:400])
        title = f"{a.title} {a.summary}"
        out = {}
        for sec, pats in self.interests.items():
            hits = sum(TITLE_WEIGHT * len(p.findall(title)) + len(p.findall(lead)) for p in pats)
            if hits:
                out[sec] = min(hits, MAX_INTEREST)
        return out

    def score(self, a: Article) -> None:
        interests = self.interest_scores(a)
        if a.auto_section and interests:
            best = max(interests, key=interests.get)
            if interests[best] >= TITLE_WEIGHT:  # at least one title hit, or several body hits
                a.section = best
        interest = max(interests.values(), default=0)
        recency = 0.0
        if a.published:
            hours = (self.now - a.published).total_seconds() / 3600
            recency = max(0.0, 2 - hours / 12)  # +2 if brand new, 0 after a day
        bonus = a.bonus
        penalty = OFF_TOPIC_PENALTY if (a.auto_section and not interests) else 0
        a.score = 2 * a.priority + interest + bonus + recency - penalty

    # -- selection -----------------------------------------------------------

    def select(self, candidates: list[Article], markets_page: bool = True) -> Edition:
        b = self.cfg.budget
        if self.skip:
            candidates = [a for a in candidates if not self.skip.search(a.title)]
        for a in candidates:
            self.score(a)
        pool = sorted(candidates, key=lambda a: a.score, reverse=True)
        ed = Edition(minutes=b.markets_minutes if markets_page else 0)
        reserve = b.briefs * b.brief_minutes
        used: set[int] = set()

        ceiling = max(b.max_minutes, b.total_minutes)

        def fits(m: float) -> bool:
            # Keep adding while under the target; a story may run past the
            # target, but never past the ceiling.
            return (ed.minutes + reserve < b.total_minutes
                    and ed.minutes + m + reserve <= ceiling)

        # 1. The long read
        if b.long_read_max_minutes > 0:
            for a in pool:
                if (a.longform and not a.brief_only
                        and b.long_read_min_minutes <= a.minutes <= b.long_read_max_minutes
                        and fits(a.minutes)):
                    ed.long_read = a
                    ed.minutes += a.minutes
                    used.add(id(a))
                    break

        # 2. Full articles, round-robin across sections
        order = list(self.cfg.section_order)
        order += sorted({a.section for a in pool} - set(order))
        queues = {s: [a for a in pool if a.section == s and id(a) not in used
                      and self._full_ok(a)] for s in order}
        spent = {s: 0.0 for s in order}
        progress = True
        while progress:
            progress = False
            for s in order:
                cap = b.section_minutes.get(s)
                q = queues[s]
                while q:
                    a = q[0]
                    if (cap is not None and spent[s] + a.minutes > cap) or not fits(a.minutes):
                        q.pop(0)  # too long for what's left; a shorter one may still fit
                        continue
                    q.pop(0)
                    ed.articles.append(a)
                    ed.minutes += a.minutes
                    spent[s] += a.minutes
                    used.add(id(a))
                    progress = True
                    break

        # 3. In brief: best of the rest, spread across sections
        per_sec: dict[str, int] = {}
        for a in pool:
            if len(ed.briefs) >= b.briefs:
                break
            if id(a) in used or per_sec.get(a.section, 0) >= b.briefs_per_section:
                continue
            ed.briefs.append(a)
            per_sec[a.section] = per_sec.get(a.section, 0) + 1
            ed.minutes += b.brief_minutes
            used.add(id(a))

        rank = {s: i for i, s in enumerate(order)}
        ed.articles.sort(key=lambda a: (rank.get(a.section, 99), -a.score))
        return ed

    def _full_ok(self, a: Article) -> bool:
        b = self.cfg.budget
        return (not a.brief_only and a.word_count >= b.min_article_words
                and a.minutes <= b.max_article_minutes)
