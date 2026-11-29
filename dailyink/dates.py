"""Date formatting that works on Windows too (strftime's %-d is Unix-only)."""

from __future__ import annotations

from datetime import datetime


def long_date(d: datetime) -> str:  # Friday, November 28, 2026
    return f"{d:%A}, {d:%B} {d.day}, {d.year}"


def short_date(d: datetime) -> str:  # Nov 28, 2026
    return f"{d:%b} {d.day}, {d.year}"


def book_date(d: datetime) -> str:  # Fri Nov 28, 2026
    return f"{d:%a} {d:%b} {d.day}, {d.year}"


def clock(d: datetime) -> str:  # 6:30 AM
    return f"{d.hour % 12 or 12}:{d:%M} {d:%p}"


def stamp(d: datetime) -> str:  # Nov 28, 6:30 AM
    return f"{d:%b} {d.day}, {clock(d)}"
