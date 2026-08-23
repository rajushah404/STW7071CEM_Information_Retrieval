# Centre Search — React frontend

A React (Vite) single-page app over the Flask JSON API in `../backend`. Same three
pages as the backend's own server-rendered UI (Search, Clustering, Status) — this is
an additional interface, not a replacement; both talk to the same underlying
`SearchEngine`/`DocumentClusterer` and always return identical data.

See the top-level `RUNBOOK.md` for full step-by-step instructions to run both the
backend and this frontend together. Short version:

```bash
npm install
npm run dev        # http://localhost:5173, expects the backend on http://127.0.0.1:5000
```

## Project layout

```
src/
  api.js                    fetch wrapper for every backend endpoint
  App.jsx                   routes: / , /search , /clusters , /status
  components/Layout.jsx      shared masthead + footer
  pages/HomePage.jsx         search box + corpus stats
  pages/SearchResultsPage.jsx ranked results, highlighting, pagination
  pages/ClustersPage.jsx     assign-a-document form + the three clusters
  pages/StatusPage.jsx       index/crawl/clustering status
  style.css                  ported directly from the Flask UI's stylesheet,
                             so both interfaces look identical
```

`VITE_API_BASE` (see `.env.example`) points at the backend; defaults to
`http://127.0.0.1:5000` if unset.

## Building for a static showcase

```bash
npm run build       # writes dist/
npm run preview      # serves dist/ locally to sanity-check the production build
```

`dist/` still needs the Flask backend running and reachable at `VITE_API_BASE` —
this is a pure client that fetches all its data, not a standalone static site.
