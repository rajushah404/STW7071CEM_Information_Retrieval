"""Run one crawl and refresh the index.

    python scripts/run_crawl.py             # normal run
    python scripts/run_crawl.py --dry-run   # crawl but do not write anything
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from src.crawler import PoliteSession, crawl, merge_and_save
from src.indexer import build_index_from_store


def main() -> int:
    parser = argparse.ArgumentParser(description="Crawl the centre's publications.")
    parser.add_argument("--dry-run", action="store_true",
                        help="crawl without writing to disk")
    parser.add_argument("--delay", type=float, default=config.REQUEST_DELAY,
                        help="minimum seconds between requests")
    args = parser.parse_args()

    print(f"Target : {config.ORG_URL}")
    print(f"Agent  : {config.USER_AGENT}")
    if config.CONTACT_EMAIL.startswith("your.email"):
        print("WARNING: set CONTACT_EMAIL in config.py before running for real.\n")

    session = PoliteSession(delay=args.delay)
    publications, members = crawl(session)

    if not publications:
        print("\nNo publications retrieved. Check the organisation URL and "
              "whether robots.txt permits these paths.")
        return 1

    if args.dry_run:
        print(f"\n[dry run] would store {len(publications)} publications "
              f"and {len(members)} members. Nothing written.")
        print(json.dumps(publications[0], indent=2)[:900])
        return 0

    summary = merge_and_save(publications, members)
    print("\n=== Crawl summary ===")
    print(json.dumps(summary, indent=2))

    index = build_index_from_store()
    print("\n=== Index ===")
    print(json.dumps(index.stats(), indent=2))
    if session.blocked:
        print(f"\n{len(session.blocked)} URLs skipped because robots.txt "
              f"disallowed them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
