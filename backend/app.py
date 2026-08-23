"""JSON API for both coursework tasks. The UI lives in ../frontend (React) —
this backend has no HTML/template concerns of its own.

    GET  /              service info / endpoint list
    GET  /api/stats      corpus stats (publications, members, vocabulary, years)
    GET  /api/search     ranked results, paginated, pre-highlighted
    GET  /api/clusters   the three clusters + their evaluation metrics
    POST /api/cluster    assign a pasted document to a cluster: {"text": "..."}
    GET  /api/status     index stats, crawl history, clustering metrics

Run with:  python app.py     then the API is at http://127.0.0.1:5000
           (start ../frontend separately — see its README — to get a UI on top)
"""
from __future__ import annotations

import html
import json
import math
import re
from datetime import datetime

from flask import Flask, jsonify, request
from flask_cors import CORS

import config
from src.clustering import DocumentClusterer
from src.indexer import InvertedIndex
from src.preprocessing import tokenise
from src.search import SearchEngine

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})

# Loaded lazily so the app still starts before the first crawl.
_engine: SearchEngine | None = None
_clusterer: DocumentClusterer | None = None


def get_engine(reload: bool = False) -> SearchEngine:
    global _engine
    if _engine is None or reload:
        _engine = SearchEngine(index=InvertedIndex.load())
    return _engine


def get_clusterer() -> DocumentClusterer | None:
    global _clusterer
    if _clusterer is None and config.CLUSTER_MODEL_FILE.exists():
        _clusterer = DocumentClusterer.load()
    return _clusterer


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def highlight(text: str, query: str) -> str:
    """Wrap query-matching words in <mark>, matching on preprocessed stems.
    The frontend renders these spans directly rather than re-implementing the
    same stemming/matching rule in JavaScript."""
    if not text:
        return ""
    escaped = html.escape(str(text))
    stems = {t[:5] for t in tokenise(query or "") if len(t) > 2}
    if not stems:
        return escaped
    pattern = re.compile(r"\b(" + "|".join(re.escape(s) for s in stems) + r")\w*",
                         re.IGNORECASE)
    return pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", escaped)


def corpus_stats(engine: SearchEngine) -> dict:
    years = [int(p["year"]) for p in engine.publications
             if str(p.get("year") or "").isdigit()]
    # Dedupe by profile URL, not by name string — the same real person's name
    # is sometimes rendered differently across records (e.g. "Gemma Pearce" vs
    # "Pearce, G."), so counting distinct centre_authors name strings would
    # overcount how many actual people that is.
    members = set()
    for pub in engine.publications:
        for author in pub.get("authors", []):
            if author.get("is_centre_member") and author.get("profile_url"):
                members.add(author["profile_url"])
    return {
        "publications": len(engine.publications),
        "members": len(members),
        "vocabulary": len(engine.index.postings),
        "year_from": min(years) if years else None,
        "year_to": max(years) if years else None,
    }


def result_payload(rank: int, result: dict, query: str) -> dict:
    """The one place that turns a SearchEngine result into JSON."""
    pub = result["publication"]
    authors = [{
        "name": a["name"],
        "name_html": highlight(a["name"], query),
        "profile_url": a.get("profile_url") or None,
        "is_centre_member": bool(a.get("is_centre_member")),
    } for a in pub.get("authors", [])[:8]]
    return {
        "rank": rank,
        "score": result["score"],
        "coverage": result["coverage"],
        "title": pub["title"],
        "title_html": highlight(pub["title"], query),
        "url": pub["publication_url"],
        "year": pub.get("year"),
        "journal": pub.get("journal") or None,
        "type": pub.get("type") or None,
        "snippet": result.get("snippet") or None,
        "snippet_html": highlight(result.get("snippet") or "", query) or None,
        "authors": authors,
        "authors_truncated": max(len(pub.get("authors", [])) - 8, 0),
        "centre_authors": pub.get("centre_authors", []),
    }


def crawl_log_entries() -> list[dict]:
    if not config.CRAWL_LOG.exists():
        return []
    lines = config.CRAWL_LOG.read_text(encoding="utf-8").strip().splitlines()
    return [json.loads(line) for line in lines if line][-10:]


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
@app.route("/")
def index():
    return jsonify({
        "service": "Centre Search API",
        "endpoints": [
            "/api/stats", "/api/search", "/api/clusters", "/api/cluster", "/api/status",
        ],
    })


@app.route("/api/stats")
def api_stats():
    engine = get_engine()
    return jsonify({
        **corpus_stats(engine),
        "index_built": engine.index.built_at,
    })


@app.route("/api/search")
def api_search():
    query = (request.args.get("q") or "").strip()
    if not query:
        return jsonify({"error": "missing q parameter"}), 400

    page = max(int(request.args.get("page", 1)), 1)
    per_page = int(request.args.get("per_page", config.RESULTS_PER_PAGE))

    engine = get_engine()
    started = datetime.now()
    results = engine.search(query, top_k=200)
    elapsed = (datetime.now() - started).total_seconds()

    pages = max(math.ceil(len(results) / per_page), 1)
    page = min(page, pages)
    start = (page - 1) * per_page
    window = results[start:start + per_page]

    parsed = SearchEngine.parse_query(query)
    return jsonify({
        "query": query,
        "parsed": parsed,
        "total": len(results),
        "elapsed": elapsed,
        "page": page,
        "pages": pages,
        "start_rank": start + 1,
        "results": [result_payload(start + i, r, query)
                    for i, r in enumerate(window, 1)],
    })


@app.route("/api/clusters")
def api_clusters():
    model = get_clusterer()
    if model is None:
        return jsonify({"error": "model not trained"}), 503
    clusters_out = [{
        "id": cid,
        "name": model.cluster_names.get(cid, f"Cluster {cid}"),
        "top_terms": model.cluster_terms.get(cid, [])[:10],
        "size": model.metrics.get("cluster_sizes", {}).get(str(cid))
                or model.metrics.get("cluster_sizes", {}).get(cid),
    } for cid in sorted(model.cluster_names)]
    metrics = {k: v for k, v in model.metrics.items() if k != "contingency"}
    return jsonify({"clusters": clusters_out, "metrics": metrics})


@app.route("/api/cluster", methods=["POST"])
def api_cluster():
    model = get_clusterer()
    if model is None:
        return jsonify({"error": "model not trained"}), 503
    payload = request.get_json(silent=True) or {}
    text = payload.get("text", "")
    if not text.strip():
        return jsonify({"error": "missing text"}), 400
    return jsonify(model.predict(text))


@app.route("/api/status")
def api_status():
    engine = get_engine(reload=True)
    model = get_clusterer()
    return jsonify({
        "index": engine.index.stats(),
        "crawl_log": list(reversed(crawl_log_entries())),
        "cluster_metrics": model.metrics if model else None,
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)
