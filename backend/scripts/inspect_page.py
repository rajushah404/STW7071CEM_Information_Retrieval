"""Selector diagnostic — run this FIRST, before the full crawl.

PurePortal occasionally changes its markup. This script fetches the org
landing page (the crawl's actual entry point — see src/crawler.py's module
docstring for why it's no longer the /publications/ or /persons/ listings,
both of which now return a Cloudflare challenge), reports which CSS selectors
matched and how many elements each found, and prints the first parsed
publication and its first author's profile page. If a selector reports 0
matches, fix it in ``src/crawler.py`` before running the full crawl — that
saves you from a long, polite, and completely empty crawl.

    python scripts/inspect_page.py                  # org landing page + one publication + one author
    python scripts/inspect_page.py --save page.html  # keep the HTML to inspect
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from src.crawler import (PoliteSession, parse_profile_page,
                         parse_publication_detail, parse_publications)

SELECTORS = [
    ("#main-content", "main results container"),
    ("li.list-result-item", "publication rows (org page preview)"),
    ("h3.title a", "titles and their links"),
    ("a.link.person", "author links (pureportal profiles)"),
    ("span.date", "publication dates"),
    ("span.type_classification", "publication type"),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", help="write the fetched HTML to this file")
    args = parser.parse_args()

    session = PoliteSession()
    url = config.ORG_URL
    print(f"\nrobots.txt allows this URL: {session.allowed(url)}")
    print(f"Fetching {url}\n")

    html = session.get(url)
    if html is None:
        print("No HTML returned. Either robots.txt disallows the path, the URL is "
              "wrong, the request failed, or PurePortal is Cloudflare-challenging "
              "even this page now (it wasn't as of 2026-08-22). Check config.ORG_URL.")
        return 1

    if args.save:
        Path(args.save).write_text(html, encoding="utf-8")
        print(f"HTML saved to {args.save}\n")

    soup = BeautifulSoup(html, "html.parser")
    print(f"Page title: {soup.title.get_text(strip=True) if soup.title else '—'}")
    print(f"HTML length: {len(html):,} characters\n")

    print(f"{'selector':<30} {'found':>6}   description")
    print("-" * 74)
    for selector, description in SELECTORS:
        count = len(soup.select(selector))
        flag = " " if count else "!"
        print(f"{flag}{selector:<29} {count:>6}   {description}")

    seed_records = parse_publications(html)
    print(f"\nOrg landing page seeded {len(seed_records)} publication(s).")
    if not seed_records:
        print("Nothing parsed. Open the saved HTML and find the element that wraps "
              "each result, then update the selectors in src/crawler.py "
              "(parse_publications).")
        return 0

    first_url = seed_records[0]["publication_url"]
    print(f"\nFetching one publication detail page to check parse_publication_detail(): "
          f"{first_url}")
    pub_html = session.get(first_url)
    if pub_html is None:
        print("Could not fetch it — that page may have moved or is now blocked too.")
        return 1
    record = parse_publication_detail(pub_html, first_url)
    print(json.dumps(record, indent=2, ensure_ascii=False)[:1400])

    if record["authors"]:
        author_url = record["authors"][0]["profile_url"]
        if author_url:
            print(f"\nFetching that publication's first author to check "
                  f"parse_profile_page(): {author_url}")
            author_html = session.get(author_url)
            if author_html:
                profile = parse_profile_page(author_html, author_url)
                print(json.dumps(profile, indent=2, ensure_ascii=False)[:800])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
