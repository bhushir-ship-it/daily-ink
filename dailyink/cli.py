"""dailyink: a personal morning newspaper for e-readers.

Commands (all take --config, default ./config.yaml):

  dailyink run             build today's paper and email it (the default command)
  dailyink schedule        stay running and publish daily at `schedule:` (Docker / always-on PC)
  dailyink preview         build without sending; open output/preview/index.html in a browser
  dailyink doctor          check config, .env, Calibre and folders (--smtp tests the email login)
  dailyink check-feeds     test every feed in the config: fresh? full text? (--url to test others)
  dailyink discover SITE   find the RSS/Atom feed for a website
  dailyink substack-import list your Substack subscriptions as feeds (needs SUBSTACK_COOKIE)
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from .config import ConfigError, FeedConfig, load_config

COMMANDS = {"run", "schedule", "preview", "doctor", "check-feeds", "discover", "substack-import"}


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    for noisy in ("urllib3", "trafilatura", "PIL", "charset_normalizer", "readability"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dailyink", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default="config.yaml", help="path to config.yaml")
    common.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command")

    r = sub.add_parser("run", parents=[common], help="build today's paper and email it")
    r.add_argument("--no-send", action="store_true", help="build the EPUB but don't email it")
    r.add_argument("--ignore-seen", action="store_true",
                   help="include stories sent in earlier editions (for testing)")
    r.add_argument("--no-save", action="store_true", help="don't record what was sent")
    r.add_argument("--no-calibre", action="store_true", help="skip Calibre sources (faster tests)")

    s = sub.add_parser("schedule", parents=[common], help="publish every day at a set time")
    s.add_argument("at", nargs="?", metavar="HH:MM", help="time of day (default: schedule in config)")
    s.add_argument("--run-now", action="store_true", help="also publish once at startup")

    pv = sub.add_parser("preview", parents=[common], help="build without sending and unpack for a browser")
    pv.add_argument("--fresh", action="store_true", help="ignore what earlier editions already sent")
    pv.add_argument("--no-calibre", action="store_true", help="skip Calibre sources (faster)")
    pv.add_argument("--screenshots", action="store_true", help="also save PNGs (needs Playwright)")

    d = sub.add_parser("doctor", parents=[common], help="check the setup")
    d.add_argument("--smtp", action="store_true", help="test the email login (sends nothing)")

    c = sub.add_parser("check-feeds", parents=[common], help="test feeds for freshness and full text")
    c.add_argument("--url", action="append", default=[], help="test this feed URL instead (repeatable)")
    c.add_argument("--days", type=int, default=7)
    c.add_argument("--json", action="store_true")

    dc = sub.add_parser("discover", parents=[common], help="find a website's feed")
    dc.add_argument("site", nargs="+")
    dc.add_argument("--json", action="store_true")

    si = sub.add_parser("substack-import", parents=[common], help="list your Substack subscriptions")
    si.add_argument("--check", action="store_true")
    si.add_argument("--cookie-env", default="SUBSTACK_COOKIE")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # `dailyink` and `dailyink --no-send` mean `dailyink run ...`.
    if not argv or (argv[0] not in COMMANDS and argv[0] not in ("-h", "--help")):
        argv = ["run", *argv]
    args = build_parser().parse_args(argv)
    _setup_logging(getattr(args, "verbose", False))
    config_path = Path(args.config).resolve()
    load_dotenv(config_path.parent / ".env")

    try:
        return COMMAND_FUNCS[args.command](args, config_path)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2


def cmd_run(args, config_path: Path) -> int:
    from .pipeline import run_once

    run_once(load_config(config_path), send=not args.no_send, ignore_seen=args.ignore_seen,
             save=not args.no_save, calibre=not args.no_calibre)
    return 0


def cmd_schedule(args, config_path: Path) -> int:
    from .pipeline import run_scheduled

    run_scheduled(config_path, args.at, args.run_now)
    return 0


def cmd_preview(args, config_path: Path) -> int:
    from .pipeline import run_once
    from .tools import screenshots, unpack_preview

    cfg = load_config(config_path)
    res = run_once(cfg, send=False, ignore_seen=args.fresh, save=False, calibre=not args.no_calibre)
    if not res.epub:
        print("Nothing to preview: no new stories. Try --fresh.")
        return 1
    dest = cfg.output_dir / "preview"
    front = unpack_preview(res.epub, dest)
    print(f"\nEPUB:    {res.epub}")
    print(f"Preview: {dest / 'index.html'}  (open in a browser)")
    ed = res.edition
    print(f"Edition: {len(ed.articles)} articles, {'1 long read, ' if ed.long_read else ''}"
          f"{len(ed.briefs)} briefs, ~{ed.minutes:.0f} min, from {res.candidates} candidates")
    for a in ed.articles + ([ed.long_read] if ed.long_read else []):
        print(f"  [{a.section}] {a.title}  ({a.source}, {a.reading_minutes} min, score {a.score:.1f})")
    if args.screenshots:
        shots = screenshots(front, dest)
        print("Screenshots: " + (", ".join(str(s) for s in shots) if shots
                                 else "skipped (pip install playwright && playwright install chromium)"))
    return 0


def cmd_doctor(args, config_path: Path) -> int:
    from .tools import doctor

    checks = doctor(config_path, smtp=args.smtp)
    width = max(len(c.item) for c in checks)
    for c in checks:
        print(f"{c.status:4}  {c.item:<{width}}  {c.detail}")
    failed = sum(c.status == "FAIL" for c in checks)
    print(f"\n{'All good.' if not failed else f'{failed} problem(s) to fix.'}")
    return 1 if failed else 0


def cmd_check_feeds(args, config_path: Path) -> int:
    from .tools import check_feeds, to_json

    if not args.verbose:
        logging.getLogger("dailyink.sources").setLevel(logging.WARNING)
    if args.url:
        feeds = [FeedConfig(url=u) for u in args.url]
    else:
        feeds = load_config(config_path).feeds
    reports = check_feeds(feeds, args.days)
    if args.json:
        print(to_json(reports))
        return 0
    for r in reports:
        words = ",".join(str(w) for w in r.sample_words) or "-"
        print(f"{r.verdict:9} {r.posts_7d:3d}/wk  words {words:<11} {r.name[:38]:<38} {r.advice}")
    bad = [r for r in reports if r.verdict in ("broken", "stale")]
    if bad:
        print(f"\n{len(bad)} feed(s) broken or stale.")
    return 0


def cmd_discover(args, config_path: Path) -> int:
    from .tools import discover, to_json

    allfound = []
    for site in args.site:
        found = discover(site)
        allfound += found
        if not args.json:
            if not found:
                print(f"{site}: no feed found")
            for f in found:
                age = f"last post {f.last_post_days:.0f}d ago" if f.last_post_days is not None else "undated"
                print(f"{site}: {f.url}  ({f.title}; {f.entries} entries, {age})")
    if args.json:
        print(to_json(allfound))
    return 0


def cmd_substack_import(args, config_path: Path) -> int:
    from . import substack_import

    argv = ["--env-file", str(config_path.parent / ".env"), "--cookie-env", args.cookie_env]
    if args.check:
        argv.append("--check")
    return substack_import.main(argv)


COMMAND_FUNCS = {
    "run": cmd_run, "schedule": cmd_schedule, "preview": cmd_preview, "doctor": cmd_doctor,
    "check-feeds": cmd_check_feeds, "discover": cmd_discover, "substack-import": cmd_substack_import,
}
