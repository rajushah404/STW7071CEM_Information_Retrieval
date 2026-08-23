# STW7071CEM Information Retrieval — Coursework

Two independent systems:

- **Task 1 — Vertical search engine.** Crawls Coventry University's PurePortal for
  the Centre for Healthcare and Community Transformation, indexes every publication
  with at least one confirmed centre co-author, and serves ranked results through a
  Flask JSON API consumed by a React frontend.
- **Task 2 — Document clustering.** Clusters a 120-document corpus (Economics,
  Entertainment, Politics) with TF-IDF + LSA + K-means, and assigns an unseen
  document to one of the discovered clusters.

**Start here: [`RUNBOOK.md`](RUNBOOK.md)** — step-by-step instructions to run and
demo the whole thing.

## Layout

```
backend/    Flask API only: crawler, indexer, search ranking, clustering
            — no templates/pages of its own — see backend/README.md
frontend/   React (Vite) app — the UI, calling the backend's JSON API
            — see frontend/README.md
report/     report.pdf and its LaTeX source — the full write-up, evaluation
            numbers, and the Cloudflare-workaround story
```

## The short version

PurePortal now blocks its bulk publication/person listings with Cloudflare
Turnstile. Rather than fabricate data, the crawler was rebuilt around the pages
Cloudflare doesn't protect — individual org/person/publication pages — and
discovers real, live CHCT publications by walking outward through co-authors'
profile pages instead. The result is 64 real, verified publications from 16
confirmed centre members: smaller than a full crawl would give, but genuinely real.
Full detail, including the raw proof, is in `report/report.pdf` §2.2.
