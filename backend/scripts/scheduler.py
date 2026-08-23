"""Scheduled weekly re-crawl.

Three ways to run this, in increasing order of how a real deployment would do it.

1. Foreground loop (easiest to demonstrate and to screenshot for the report)::

       python scripts/scheduler.py                 # weekly
       python scripts/scheduler.py --interval 30 --unit seconds --runs 3

2. Operating system scheduler — the right answer in production. It survives
   reboots and does not need a Python process sitting idle::

       # Linux/macOS: crontab -e, then run at 03:00 every Monday
       0 3 * * 1 cd /path/to/project && /usr/bin/python3 scripts/run_crawl.py >> data/cron.log 2>&1

       # Windows Task Scheduler
       schtasks /create /tn "CU-IR weekly crawl" /tr "python C:\\path\\scripts\\run_crawl.py" /sc weekly /d MON /st 03:00

3. ``--once`` for a single immediate run, which is what the OS scheduler calls.

Each run is incremental: existing publications keep their ``first_seen`` date,
genuinely new ones are added, and the index is updated rather than rebuilt.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from src.crawler import PoliteSession, crawl, merge_and_save
from src.indexer import build_index_from_store

UNIT_SECONDS = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400}


def run_once() -> dict:
    started = datetime.now()
    print(f"\n{'=' * 62}\nCrawl started {started:%Y-%m-%d %H:%M:%S}\n{'=' * 62}")
    publications, members = crawl(PoliteSession())
    if not publications:
        print("Crawl returned nothing; index left unchanged.")
        return {"crawled": 0}
    summary = merge_and_save(publications, members)
    build_index_from_store()
    elapsed = (datetime.now() - started).total_seconds()
    print(f"Finished in {elapsed:.1f}s — "
          f"{summary['added']} new, {summary['updated']} updated, "
          f"{summary['total_in_store']} held in total.")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Scheduled crawler.")
    parser.add_argument("--interval", type=float, default=config.CRAWL_INTERVAL_DAYS)
    parser.add_argument("--unit", choices=list(UNIT_SECONDS), default="days")
    parser.add_argument("--runs", type=int, default=0,
                        help="stop after N runs (0 = run indefinitely)")
    parser.add_argument("--once", action="store_true", help="run a single crawl and exit")
    args = parser.parse_args()

    if args.once:
        run_once()
        return 0

    period = args.interval * UNIT_SECONDS[args.unit]
    print(f"Scheduler active: crawling every {args.interval:g} {args.unit}. "
          f"Ctrl-C to stop.")

    completed = 0
    try:
        while True:
            run_once()
            completed += 1
            if args.runs and completed >= args.runs:
                print(f"\nCompleted {completed} scheduled run(s); exiting.")
                break
            next_run = datetime.now() + timedelta(seconds=period)
            print(f"Next crawl scheduled for {next_run:%Y-%m-%d %H:%M:%S} "
                  f"(in {args.interval:g} {args.unit}).")
            time.sleep(period)
    except KeyboardInterrupt:
        print(f"\nScheduler stopped after {completed} run(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
