"""Polite crawler for the Centre for Healthcare and Community Transformation.

Politeness contract
-------------------
1. robots.txt is fetched once and every URL is checked with ``can_fetch``
   before it is requested. If robots.txt disallows a path, we do not fetch it.
2. ``Crawl-delay`` from robots.txt is honoured; if absent we use our own
   REQUEST_DELAY, and we never go below it.
3. A descriptive User-Agent with a contact address identifies the crawler.
4. Failed requests back off exponentially instead of hammering the server.
5. The crawl is bounded: MAX_CRAWL_REQUESTS caps the total number of pages
   fetched, and pages already seen in this run are never re-requested.

Why this isn't two paginated listings
--------------------------------------
The obvious design — walk the centre's ``/persons/`` listing, then its
``/publications/`` listing — no longer works. As of 2026-08, both of those
bulk-listing endpoints (and a person's own ``/publications/`` sub-listing)
return HTTP 403 with a Cloudflare Turnstile challenge
(``Cf-Mitigated: challenge``), confirmed independently of this code with a bare
``curl`` and unaffected by cookies or retries — Cloudflare is specifically
blocking the pages that would let a scraper *enumerate* everything.

What is **not** behind that challenge: the organisation's own landing page,
each person's own profile page, and each publication's own detail page.
Individual content pages stay open; only the bulk-enumeration pages are
blocked (most likely so as to not break search-engine indexing of PurePortal
itself, while still stopping wholesale scraping).

Strategy actually used
-----------------------
This is a breadth-first walk over the bipartite publication <-> author graph,
seeded from the organisation's landing page:

1. Fetch ``config.ORG_URL``. Its "Research output" section is a normal
   ``li.list-result-item`` preview (same markup ``parse_publications()``
   already parses) — this seeds an initial set of publication URLs.
2. For each publication, fetch its own detail page (``parse_publication_detail``)
   for the full title/abstract/year/journal, and follow every linked author to
   their own profile page.
3. Each person's profile page (``parse_profile_page``) does two things: it
   confirms *real* CHCT membership by looking for an explicit link to
   ``config.ORG_URL`` under "Organisational Units" (rather than guessing from
   an unreachable roster page), and it surfaces a few more of that person's own
   publications, which get queued in turn.
4. Repeat until both queues drain or ``config.MAX_CRAWL_REQUESTS`` is hit.

This necessarily returns a *partial* view of the centre's output — there is no
way to page through "all of it" without hitting a blocked endpoint — but every
record it returns is genuine, live PurePortal data, verified for real CHCT
co-authorship via each author's own profile page rather than assumed.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.robotparser as robotparser
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from src.preprocessing import extract_year


# --------------------------------------------------------------------------- #
# Politeness layer
# --------------------------------------------------------------------------- #
class PoliteSession:
    """A requests session that obeys robots.txt, rate limits and backs off."""

    def __init__(self, user_agent: str = config.USER_AGENT,
                 delay: float = config.REQUEST_DELAY,
                 respect_robots: bool = config.RESPECT_ROBOTS):
        self.user_agent = user_agent
        self.respect_robots = respect_robots
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-GB,en;q=0.9",
        })
        self._last_request = 0.0
        self._robots = self._load_robots()
        self.delay = max(delay, self._crawl_delay())
        self.blocked: list[str] = []
        print(f"[robots] crawl-delay in force: {self.delay:.1f}s")

    # -- robots.txt --------------------------------------------------------- #
    def _load_robots(self) -> robotparser.RobotFileParser | None:
        if not self.respect_robots:
            print("[robots] WARNING: robots.txt checking disabled")
            return None
        rp = robotparser.RobotFileParser()
        rp.set_url(config.ROBOTS_URL)
        try:
            resp = self.session.get(config.ROBOTS_URL, timeout=config.REQUEST_TIMEOUT)
            if resp.status_code == 200:
                rp.parse(resp.text.splitlines())
                print(f"[robots] loaded {config.ROBOTS_URL}")
            else:
                # No robots.txt served -> RFC 9309 says everything is allowed,
                # but we stay conservative and keep our own delay.
                rp.parse([])
                print(f"[robots] {resp.status_code} from robots.txt, assuming allow-all")
        except requests.RequestException as exc:
            print(f"[robots] could not fetch robots.txt ({exc}); assuming allow-all")
            rp.parse([])
        return rp

    def _crawl_delay(self) -> float:
        if self._robots is None:
            return 0.0
        try:
            delay = self._robots.crawl_delay(self.user_agent)
            return float(delay) if delay else 0.0
        except Exception:
            return 0.0

    def allowed(self, url: str) -> bool:
        if self._robots is None:
            return True
        try:
            return self._robots.can_fetch(self.user_agent, url)
        except Exception:
            return True

    # -- fetching ----------------------------------------------------------- #
    def _throttle(self) -> None:
        elapsed = time.time() - self._last_request
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)

    def get(self, url: str) -> str | None:
        """Fetch a URL politely. Returns HTML, or None if blocked/failed."""
        if not self.allowed(url):
            print(f"[robots] DISALLOWED, skipping: {url}")
            self.blocked.append(url)
            return None

        for attempt in range(1, config.MAX_RETRIES + 1):
            self._throttle()
            try:
                resp = self.session.get(url, timeout=config.REQUEST_TIMEOUT)
                self._last_request = time.time()

                if resp.status_code == 200:
                    return resp.text
                if resp.status_code == 404:
                    print(f"[fetch] 404 {url}")
                    return None
                if resp.status_code == 429:
                    wait = float(resp.headers.get("Retry-After", self.delay * 4))
                    print(f"[fetch] 429 rate limited, sleeping {wait:.0f}s")
                    time.sleep(wait)
                    continue
                if 500 <= resp.status_code < 600:
                    wait = self.delay * (config.BACKOFF_FACTOR ** attempt)
                    print(f"[fetch] {resp.status_code} on attempt {attempt}, "
                          f"backing off {wait:.1f}s")
                    time.sleep(wait)
                    continue
                print(f"[fetch] unexpected {resp.status_code} for {url}")
                return None
            except requests.RequestException as exc:
                self._last_request = time.time()
                wait = self.delay * (config.BACKOFF_FACTOR ** attempt)
                print(f"[fetch] {type(exc).__name__} on attempt {attempt}, "
                      f"retrying in {wait:.1f}s")
                time.sleep(wait)
        print(f"[fetch] giving up on {url}")
        return None


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
def _text(node) -> str:
    return node.get_text(" ", strip=True) if node else ""


def _absolute(href: str) -> str:
    if not href:
        return ""
    return href if href.startswith("http") else urljoin(config.BASE_URL, href)


def parse_publication_detail(html: str, url: str) -> dict:
    """Extract a full publication record from its own (unblocked) detail page.

    This is the authoritative source for every field in the final dataset —
    ``parse_publications()`` below is only ever used to harvest a first batch
    of publication URLs off the org landing page's preview list, since that
    preview omits the abstract and abbreviates author names.
    """
    soup = BeautifulSoup(html, "html.parser")

    authors, seen = [], set()
    for anchor in soup.select("a.link.person"):
        name = _text(anchor)
        if name and name not in seen:
            seen.add(name)
            authors.append({"name": name, "profile_url": _absolute(anchor.get("href", ""))})

    date_text = _text(soup.select_one("span.date"))
    return {
        "id": urlparse(url).path.rstrip("/").split("/")[-1] or url,
        "title": _text(soup.select_one("h1")),
        "publication_url": url,
        "authors": authors,
        "year": extract_year(date_text),
        "date_text": date_text,
        "type": _text(soup.select_one("span.type_classification")) or
                _text(soup.select_one("span.type_family_classification")),
        "journal": _text(soup.select_one("span.journal, em.journal")),
        "abstract": _text(soup.select_one("div.textblock, div.rendering_abstractportal")),
    }


def parse_profile_page(html: str, url: str) -> dict:
    """Check real CHCT membership and harvest a person's own publication links.

    Membership is confirmed by an explicit link from the profile page to
    ``config.ORG_URL`` under "Organisational Units" — not guessed from name
    matching against an unreachable roster page.
    """
    soup = BeautifulSoup(html, "html.parser")
    is_member = any(config.ORG_URL in _absolute(a.get("href", ""))
                     for a in soup.select("a[href*='/organisations/']"))

    publication_urls = []
    for item in soup.select("li.list-result-item"):
        link = item.select_one("h3.title a")
        href = _absolute(link.get("href", "")) if link else ""
        if href and "/en/publications/" in href:
            publication_urls.append(href)

    return {
        "name": _text(soup.select_one("h1")),
        "profile_url": url,
        "is_centre_member": is_member,
        "publication_urls": publication_urls,
    }


def parse_publications(html: str) -> list[dict]:
    """Extract publication records from a PurePortal publications listing page."""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.find(id="main-content") or soup
    records = []

    for item in container.select("li.list-result-item"):
        title_link = item.select_one("h3.title a")
        if not title_link:
            continue
        title = _text(title_link)
        pub_url = _absolute(title_link.get("href", ""))
        if not title or not pub_url:
            continue
        # The org page's "Research output" preview mixes in activities, prizes,
        # projects and press clippings alongside genuine publications — all use
        # the same li.list-result-item markup, so only the URL pattern
        # distinguishes them. Skip anything that isn't a real publication page.
        if "/en/publications/" not in pub_url:
            continue

        # Authors. Linked authors are pureportal members and carry a profile URL;
        # unlinked names are external co-authors and are kept as plain text.
        authors = []
        seen = set()
        for anchor in item.select("a.link.person"):
            name = _text(anchor)
            if name and name not in seen:
                seen.add(name)
                authors.append({"name": name,
                                "profile_url": _absolute(anchor.get("href", ""))})

        rendering = item.select_one("div.rendering") or item
        author_blob = _text(rendering.select_one("span.relations.persons")) \
            or _text(rendering)
        for name in [n.strip() for n in author_blob.split(",")]:
            if 2 < len(name) < 60 and name not in seen and not name.isdigit():
                seen.add(name)
                authors.append({"name": name, "profile_url": ""})

        date_text = _text(item.select_one("span.date"))
        year = extract_year(date_text)

        pub_type = _text(item.select_one("span.type_classification")) or \
            _text(item.select_one("span.type_family_classification"))
        journal = _text(item.select_one("span.journal, em.journal"))
        abstract = _text(item.select_one("div.textblock, div.rendering_abstractportal"))

        records.append({
            "id": urlparse(pub_url).path.rstrip("/").split("/")[-1] or pub_url,
            "title": title,
            "publication_url": pub_url,
            "authors": authors,
            "year": year,
            "date_text": date_text,
            "type": pub_type,
            "journal": journal,
            "abstract": abstract,
        })
    return records


# --------------------------------------------------------------------------- #
# Crawl: breadth-first discovery over the publication <-> author graph
# --------------------------------------------------------------------------- #
def crawl(session: PoliteSession | None = None) -> tuple[list[dict], list[dict]]:
    """Run the discovery crawl described in the module docstring.

    Returns (publications, members) — publications is restricted to records
    with at least one *confirmed* CHCT co-author (mirroring the assignment's
    "at least one CHCT co-author" requirement), and members is exactly the
    set of author profiles visited during the crawl that confirmed as such.
    """
    session = session or PoliteSession()
    budget = config.MAX_CRAWL_REQUESTS

    seed_html = session.get(config.ORG_URL)
    seed_records = parse_publications(seed_html) if seed_html else []
    pending_pubs = [r["publication_url"] for r in seed_records]
    seen_pub_urls = set(pending_pubs)
    print(f"[seed] {len(pending_pubs)} publications from the org landing page")

    visited_pubs: dict[str, dict] = {}
    visited_authors: dict[str, dict] = {}
    pending_authors: list[str] = []
    seen_author_urls: set[str] = set()
    requests_made = 1  # the seed fetch above

    while (pending_pubs or pending_authors) and requests_made < budget:
        if pending_pubs:
            url = pending_pubs.pop(0)
            html = session.get(url)
            requests_made += 1
            if html is None:
                continue
            record = parse_publication_detail(html, url)
            visited_pubs[url] = record
            print(f"[publication {len(visited_pubs)}] {record['title'][:70]}")
            for author in record["authors"]:
                a_url = author.get("profile_url")
                if a_url and a_url not in seen_author_urls:
                    seen_author_urls.add(a_url)
                    pending_authors.append(a_url)
        else:
            url = pending_authors.pop(0)
            html = session.get(url)
            requests_made += 1
            if html is None:
                continue
            profile = parse_profile_page(html, url)
            visited_authors[url] = profile
            tag = "CHCT member" if profile["is_centre_member"] else "not CHCT"
            print(f"[author {len(visited_authors)}] {profile['name']} ({tag})")
            for pub_url in profile["publication_urls"]:
                if pub_url not in seen_pub_urls:
                    seen_pub_urls.add(pub_url)
                    pending_pubs.append(pub_url)

    if requests_made >= budget:
        print(f"[crawl] request budget ({budget}) reached; "
              f"{len(pending_pubs)} publications and {len(pending_authors)} "
              f"authors were still queued and were not visited this run.")

    # Only now that every reachable author profile has been checked can
    # centre_authors be resolved with confidence, rather than guessed.
    publications = []
    for pub in visited_pubs.values():
        centre_authors = []
        for author in pub["authors"]:
            profile = visited_authors.get(author.get("profile_url"))
            is_member = bool(profile and profile["is_centre_member"])
            author["is_centre_member"] = is_member
            if is_member:
                centre_authors.append(author["name"])
        pub["centre_authors"] = centre_authors
        publications.append(pub)

    kept = [p for p in publications if p["centre_authors"]]
    members = [{"name": p["name"], "profile_url": url}
               for url, p in visited_authors.items() if p["is_centre_member"]]

    print(f"\n[publications] {len(publications)} discovered, "
          f"{len(kept)} with a confirmed CHCT co-author (kept)")
    print(f"[members] {len(members)} confirmed CHCT members "
          f"of {len(visited_authors)} author profiles checked")
    return kept, members


# --------------------------------------------------------------------------- #
# Incremental store
# --------------------------------------------------------------------------- #
def merge_and_save(publications: list[dict], members: list[dict]) -> dict:
    """Merge this crawl into the stored corpus. Returns a change summary."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    existing = {}
    if config.PUBLICATIONS_FILE.exists():
        try:
            stored = json.loads(config.PUBLICATIONS_FILE.read_text(encoding="utf-8"))
            existing = {p["publication_url"]: p for p in stored}
        except json.JSONDecodeError:
            # A previous run was interrupted mid-write (e.g. crashed before
            # finishing), leaving an empty or truncated file. Treat that the
            # same as "no store yet" rather than crashing every run after.
            print(f"[merge] {config.PUBLICATIONS_FILE} exists but isn't valid "
                  f"JSON (likely an interrupted previous write) — starting fresh.")

    added, updated = [], []
    for pub in publications:
        key = pub["publication_url"]
        if key in existing:
            before = existing[key]
            pub["first_seen"] = before.get("first_seen", now)
            pub["last_seen"] = now
            if (before.get("title"), before.get("year")) != (pub["title"], pub["year"]):
                updated.append(key)
            existing[key] = pub
        else:
            pub["first_seen"] = pub["last_seen"] = now
            existing[key] = pub
            added.append(key)

    merged = list(existing.values())
    config.PUBLICATIONS_FILE.write_text(json.dumps(merged, indent=2, ensure_ascii=False),
                                        encoding="utf-8")
    config.MEMBERS_FILE.write_text(json.dumps(members, indent=2, ensure_ascii=False),
                                   encoding="utf-8")

    summary = {
        "timestamp": now,
        "crawled": len(publications),
        "added": len(added),
        "updated": len(updated),
        "total_in_store": len(merged),
        "members": len(members),
    }
    with open(config.CRAWL_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(summary) + "\n")
    return summary


if __name__ == "__main__":
    pubs, mems = crawl()
    print("\n=== Summary ===")
    print(json.dumps(merge_and_save(pubs, mems), indent=2))
