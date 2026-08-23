# STW7071CEM Information Retrieval — Coursework

Two systems in one project:

- **Task 1 — Vertical search engine.** Crawls the Coventry University PurePortal
  pages of the *Centre for Healthcare and Community Transformation*, indexes every
  publication with at least one confirmed co-author from the centre, and serves
  ranked results through a JSON API. This is the **backend only** — the UI is the
  React app in `../frontend`.
- **Task 2 — Document clustering.** Clusters a 120-document corpus (Economics,
  Entertainment, Politics) with TF-IDF + LSA + K-means, and assigns an unseen
  document to one of the discovered clusters.

---

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

NLTK corpora download automatically on first use. If your machine is offline the
preprocessing module falls back to a regex tokeniser and a built-in stop-word list.

**Before crawling, open `config.py` and set `CONTACT_EMAIL`.** A real contact
address in the User-Agent is part of crawling politely.

---

## Task 1 — running the search engine

```bash
# 1. Check the crawl entry point still parses (30 seconds, a couple of requests)
python scripts/inspect_page.py

# 2. Crawl and build the index (~8 minutes; polite delay is 5s per request)
python scripts/run_crawl.py

# 3. Start the API server (the React frontend in ../frontend talks to this)
python app.py                      # http://127.0.0.1:5000/api/...
```

There is also a terminal interface with clickable links, independent of the API:

```bash
python -m src.search
```

The data already checked into `data/` (64 real publications, crawled and verified
live from PurePortal — see the report, §2.2) means steps 1–2 are optional unless you
want to re-crawl.

### Scheduling the weekly re-crawl

```bash
python scripts/scheduler.py                                  # weekly loop
python scripts/scheduler.py --interval 20 --unit seconds --runs 3   # demo for the report
python scripts/scheduler.py --once                           # single run, for cron
```

In production, use the operating system's scheduler rather than a long-running
Python process:

```
0 3 * * 1 cd /path/to/project && python3 scripts/run_crawl.py >> data/cron.log 2>&1
```

Every run is **incremental**: publications already held keep their `first_seen`
date, new ones are appended, and the index is updated rather than rebuilt.

### Query syntax

| Query | Meaning |
|---|---|
| `social prescribing` | rank by relevance to both terms |
| `"social prescribing"` | require the exact phrase |
| `loneliness AND older` | require every term |
| `wellbeing -children` | exclude documents containing "children" |
| `Hughes` | search author names |

---

## Task 2 — running the clustering system

```bash
python scripts/build_corpus.py     # writes data/documents.csv (120 documents)
python src/clustering.py           # selects k, trains, evaluates, saves plots
```

Then start `app.py` and use the React frontend's Clustering page to paste a
document and see which cluster it belongs to (or `POST /api/cluster` directly).
Two figures are written for the report: `data/elbow_silhouette.png` and
`data/clusters.png`.

### Using real BBC articles instead

The shipped corpus is original text written for this coursework, which avoids
reproducing copyrighted article bodies. To swap in real articles, append rows to
`data/documents.csv` with columns `doc_id,text,category,source`, putting the
article URL in `source` so it can be cited. Nothing else needs to change — but
retrain afterwards.

---

## How it works

### Crawler politeness and strategy
`src/crawler.py` fetches `robots.txt` once and calls `can_fetch()` on every URL
before requesting it, honours any `Crawl-delay` (PurePortal specifies 5s), waits at
least `REQUEST_DELAY` seconds between requests, identifies itself with a contact
address, backs off exponentially on 5xx and honours `Retry-After` on 429.

PurePortal's own `/persons/` and `/publications/` bulk listings are now behind
Cloudflare Turnstile and return 403 to a plain HTTP client. Individual pages are
not protected, so the crawler instead does a breadth-first discovery walk: the
organisation's landing page seeds a batch of publication URLs, each publication
page is fetched for its full detail, and every co-author's own profile page is
fetched both to confirm real centre membership (via an explicit link back to the
organisation) and to surface a few more of their publications. See the report
(§2.2) for the full story and `config.MAX_CRAWL_REQUESTS` for the safety bound.

### Indexing and ranking
`src/indexer.py` builds an inverted index `{term: {doc_id: weighted_tf}}`.
Title terms are weighted 3×, author terms 2×. Weights use logarithmic term
frequency; smoothed IDF `log10(1 + N/df)` is applied at query time, so adding a
document does not force a full rebuild.

`src/search.py` scores documents by cosine similarity, then adds a phrase bonus
for verbatim matches and scales by the fraction of query terms matched, so
documents containing all the terms outrank those containing only one.

### Clustering
`src/clustering.py` runs TF-IDF → TruncatedSVD (40 components) → L2 normalise →
K-means. The LSA step matters: raw TF-IDF vectors over short documents are so
sparse that nearly every pair is orthogonal and K-means has nothing to separate.
Category labels are **never** passed to `fit` — they are used only to name
clusters and to evaluate agreement (adjusted Rand index, NMI,
homogeneity/completeness).

---

## JSON API

`app.py` is an API-only Flask app — no templates, no server-rendered pages. Every
route returns JSON. The React app in `../frontend` is the only consumer.

| Endpoint | Method | Returns |
|---|---|---|
| `/api/stats` | GET | Corpus stats — publication/member/vocabulary counts, year range |
| `/api/search?q=...&page=...` | GET | Paginated ranked results, pre-highlighted, same data as `/search` |
| `/api/clusters` | GET | The three clusters (name, top terms, size) + evaluation metrics |
| `/api/cluster` | POST `{"text": "..."}` | Assigns pasted text to a cluster |
| `/api/status` | GET | Index stats, crawl history, clustering metrics |

CORS is enabled for `/api/*` only, so the React dev server (a different origin) can
call it directly.

---

## Project layout

```
config.py                  all tunable settings
app.py                     Flask JSON API (no templates/static — API-only)
src/preprocessing.py       shared pipeline for documents AND queries
src/crawler.py             discovery-based crawler (see "Crawler politeness" above)
src/indexer.py             inverted index, incremental updates
src/search.py              query processing and ranking, plus CLI
src/clustering.py          Task 2 pipeline
scripts/inspect_page.py    crawl entry-point diagnostic — run before crawling
scripts/run_crawl.py       one crawl + index refresh
scripts/scheduler.py       weekly scheduled crawl
scripts/build_corpus.py    writes the Task 2 corpus
scripts/evaluate.py        Task 1 P/R/F1/P@5/MAP evaluation
data/                      generated: publications.json, index.json, plots
```

The UI lives entirely in `../frontend` (React) — see its own README, or the
top-level `RUNBOOK.md`, for how to run both together.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Crawl returns 0 publications | Selectors changed. Run `python scripts/inspect_page.py --save page.html` and update `parse_publications` in `src/crawler.py`. |
| `robots.txt DISALLOWED` messages | Correct behaviour. Do not disable `RESPECT_ROBOTS`; report which paths are blocked instead. |
| Search returns nothing for known words | The index is stale — rerun `python -m src.indexer`. |
| NLTK download errors | Offline fallback handles it; note it in the report or download corpora manually. |
| Clustering ARI is low | Documents are too short. Longer documents are the single biggest quality lever. |
