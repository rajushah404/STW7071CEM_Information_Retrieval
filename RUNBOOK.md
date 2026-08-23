# Run & Showcase Guide

This project has three parts, all already built and populated with real data — you
don't need to re-crawl or retrain anything to run it.

```
backend/    Python/Flask — crawler, indexer, search ranking, clustering, JSON API
frontend/   React (Vite) — the UI, talking to the backend's JSON API
report/     report.pdf — the write-up (also has the LaTeX source)
```

The backend is API-only (no pages of its own — hitting `http://127.0.0.1:5000`
directly just returns a small JSON endpoint list). The UI is the React app; you
need both running together to see anything visual.

---

## 0. Prerequisites

- **Python 3.10+** — check with `python --version`
- **Node.js 18+** and **npm** — check with `node --version` and `npm --version`

If either is missing on Windows, the quickest fix is `winget install Python.Python.3.12`
or `winget install OpenJS.NodeJS.LTS`, then open a new terminal.

---

## 1. One-time setup

Open a terminal in the project's root folder (the one containing this file), then:

```powershell
# Backend: create a virtual environment and install dependencies
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
cd ..

# Frontend: install Node dependencies
cd frontend
npm install
cd ..
```

This downloads everything needed. NLTK's language data downloads automatically the
first time the backend runs (needs internet the very first time only).

---

## 2. Running it

You need **two terminals open at once** — one for the backend, one for the frontend.
Leave both running for the whole demo.

**Terminal 1 — backend (API):**
```powershell
cd backend
.\.venv\Scripts\activate
python app.py
```
Wait for `Running on http://127.0.0.1:5000`. Leave this terminal open. (Opening that
URL in a browser just shows a small JSON endpoint list — that's expected, the
backend has no pages of its own.)

**Terminal 2 — frontend (UI):**
```powershell
cd frontend
npm run dev
```
Wait for `Local: http://localhost:5173/`. Leave this terminal open too.

**Now open your browser** to `http://localhost:5173` — that's the actual UI.

To stop either server, go to its terminal and press `Ctrl+C`.

---

## 3. A suggested showcase script

A walkthrough that shows every deliverable in about five minutes.

1. **Home page.** Point out the live stats: 64 real publications, 16 confirmed
   centre members, ~2,600 index terms, years 2019–2026. Mention this is a real crawl
   of Coventry's PurePortal, not a mock dataset.
2. **Search something real**, e.g. `COPD self-management` or `midwifery leadership`.
   Point out: matched-term highlighting, the score and "% of terms matched" on each
   result, the left-hand rail naming which authors are centre members, and that
   every title/author is a clickable link out to the real PurePortal page.
3. **Explain the Cloudflare story** (this is the strongest talking point): PurePortal
   blocks bulk-listing pages but not individual ones, so the crawler discovers
   publications by walking outward from the org page through co-authors' own profile
   pages instead — report §2.2 has the full detail, including the raw `curl` proof.
4. **Clustering page.** Paste an unseen sentence (anything about politics, economics,
   or entertainment works well, e.g. *"The central bank raised interest rates again
   this week"*), click **Assign to cluster**, point out the confidence bars and that
   the model never saw category labels during training — only afterwards, to name
   and evaluate the clusters.
5. **Status page.** Show the crawl history entry and the clustering evaluation
   numbers (adjusted Rand index 0.95).
6. **If asked how frontend and backend talk to each other**, open the browser's
   Network tab on a search and show the raw JSON response from `/api/search` —
   the backend is a pure JSON API; every page in the React app is built by fetching
   one of the `/api/*` endpoints listed in `backend/README.md`.

---

## 4. Optional: re-running the crawl or retraining the clustering model

Not needed to demo — the data in `backend/data/` is already real and current — but
useful if you want to prove it live:

```powershell
cd backend
.\.venv\Scripts\activate
python scripts/inspect_page.py     # sanity check: still parses PurePortal?
python scripts/run_crawl.py        # ~8 minutes — polite 5s delay per request
python src/clustering.py           # retrains Task 2 from data/documents.csv
```

## 5. Optional: rebuilding the report

Needs a LaTeX distribution (e.g. MiKTeX) installed and on `PATH`.

```powershell
cd report
latexmk -pdf report.tex
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Frontend shows "Could not reach the API" | Backend isn't running, or is on a different port — check Terminal 1 shows `Running on http://127.0.0.1:5000` |
| `npm run dev` fails immediately | Delete `frontend/node_modules` and re-run `npm install` |
| Backend `ModuleNotFoundError` | The venv isn't activated — re-run `.\.venv\Scripts\activate` in that terminal |
| Port 5000 or 5173 already in use | Something else is using it — close the other process, or change the port (Flask: edit the `app.run(port=...)` line in `backend/app.py`; Vite: `npm run dev -- --port 5174` and update `frontend/.env`'s `VITE_API_BASE` if you also move the backend) |
| Search/clustering pages are empty | `backend/data/` is missing `publications.json`/`cluster_model.joblib` — these are already checked in; if they're genuinely missing, see §4 above |
