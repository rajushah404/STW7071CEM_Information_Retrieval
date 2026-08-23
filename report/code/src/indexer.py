"""Inverted index with field-weighted TF-IDF.

Structure written to ``data/index.json``::

    {
      "postings": { term: { doc_id: weighted_term_frequency } },
      "doc_norms": { doc_id: euclidean_length_of_tfidf_vector },
      "doc_terms": { doc_id: [terms...] },          # needed for incremental delete
      "n_docs": int,
      "built_at": iso8601
    }

Weighting
---------
A term occurring in the title is worth more than the same term in the abstract,
so each field's term counts are multiplied by ``config.FIELD_WEIGHTS`` before
being summed. Document weights use logarithmic term frequency, ``1 + log10(tf)``,
combined with inverse document frequency ``log10(N / df)`` at query time
(the classic ``lnc.ltc`` scheme). IDF is *not* baked into the stored postings,
which is what makes incremental updates cheap: adding a document changes N and
every df, but only the postings of that one document need rewriting.
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from src.preprocessing import tokenise


class InvertedIndex:
    def __init__(self):
        self.postings: dict[str, dict[str, float]] = defaultdict(dict)
        self.doc_norms: dict[str, float] = {}
        self.doc_terms: dict[str, list[str]] = {}
        self.built_at: str | None = None

    # -- construction ------------------------------------------------------- #
    @staticmethod
    def document_fields(pub: dict) -> dict[str, str]:
        """Flatten a publication record into weighted searchable fields."""
        authors = " ".join(a["name"] for a in pub.get("authors", []))
        return {
            "title": pub.get("title", ""),
            "authors": authors,
            "abstract": " ".join(filter(None, [pub.get("abstract", ""),
                                               pub.get("journal", ""),
                                               pub.get("type", "")])),
            "year": pub.get("year") or "",
        }

    def _weighted_counts(self, pub: dict) -> dict[str, float]:
        counts: dict[str, float] = defaultdict(float)
        for field, text in self.document_fields(pub).items():
            weight = config.FIELD_WEIGHTS.get(field, 1.0)
            for token in tokenise(text):
                counts[token] += weight
        return counts

    def add_document(self, doc_id: str, pub: dict) -> None:
        """Insert or replace a single document."""
        if doc_id in self.doc_terms:
            self.remove_document(doc_id)

        counts = self._weighted_counts(pub)
        if not counts:
            return
        for term, count in counts.items():
            self.postings[term][doc_id] = round(1 + math.log10(count), 6)
        self.doc_terms[doc_id] = sorted(counts)
        self.doc_norms[doc_id] = 0.0        # recomputed in finalise()

    def remove_document(self, doc_id: str) -> None:
        for term in self.doc_terms.pop(doc_id, []):
            self.postings.get(term, {}).pop(doc_id, None)
            if not self.postings.get(term):
                self.postings.pop(term, None)
        self.doc_norms.pop(doc_id, None)

    def finalise(self) -> None:
        """Recompute document vector lengths. Call after any batch of updates."""
        n = max(len(self.doc_terms), 1)
        # Smoothed IDF: log10(1 + N/df). Unlike the textbook log10(N/df) this
        # never collapses to zero, so a term appearing in every document still
        # contributes a little. That matters on small collections, where plain
        # IDF would silently discard the corpus's most characteristic words.
        idf = {t: math.log10(1 + n / len(p)) for t, p in self.postings.items()}
        norms: dict[str, float] = defaultdict(float)
        for term, postings in self.postings.items():
            weight = idf[term]
            if weight <= 0:
                continue
            for doc_id, tf in postings.items():
                norms[doc_id] += (tf * weight) ** 2
        self.doc_norms = {d: math.sqrt(v) or 1.0 for d, v in norms.items()}
        for doc_id in self.doc_terms:
            self.doc_norms.setdefault(doc_id, 1.0)
        self.built_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def build(self, publications: list[dict]) -> "InvertedIndex":
        for pub in publications:
            self.add_document(pub["publication_url"], pub)
        self.finalise()
        return self

    def update(self, publications: list[dict]) -> dict:
        """Incremental refresh: add new docs, replace changed ones, drop deletions."""
        incoming = {p["publication_url"]: p for p in publications}
        current = set(self.doc_terms)
        added = set(incoming) - current
        removed = current - set(incoming)

        for doc_id in removed:
            self.remove_document(doc_id)
        for doc_id, pub in incoming.items():
            self.add_document(doc_id, pub)
        self.finalise()
        return {"added": len(added), "removed": len(removed),
                "total": len(self.doc_terms), "vocabulary": len(self.postings)}

    # -- statistics --------------------------------------------------------- #
    @property
    def n_docs(self) -> int:
        return len(self.doc_terms)

    def idf(self, term: str) -> float:
        df = len(self.postings.get(term, {}))
        if df == 0:
            return 0.0
        return math.log10(1 + self.n_docs / df)

    def stats(self) -> dict:
        return {"documents": self.n_docs,
                "vocabulary": len(self.postings),
                "postings": sum(len(p) for p in self.postings.values()),
                "built_at": self.built_at}

    # -- persistence -------------------------------------------------------- #
    def save(self, path: Path = config.INDEX_FILE) -> None:
        path.write_text(json.dumps({
            "postings": {t: p for t, p in sorted(self.postings.items())},
            "doc_norms": self.doc_norms,
            "doc_terms": self.doc_terms,
            "n_docs": self.n_docs,
            "built_at": self.built_at,
        }, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path = config.INDEX_FILE) -> "InvertedIndex":
        index = cls()
        if not path.exists():
            return index
        raw = json.loads(path.read_text(encoding="utf-8"))
        index.postings = defaultdict(dict, raw.get("postings", {}))
        index.doc_norms = raw.get("doc_norms", {})
        index.doc_terms = raw.get("doc_terms", {})
        index.built_at = raw.get("built_at")
        return index


def build_index_from_store() -> InvertedIndex:
    """Rebuild/refresh the index from data/publications.json."""
    if not config.PUBLICATIONS_FILE.exists():
        raise FileNotFoundError(
            f"{config.PUBLICATIONS_FILE} not found — run the crawler first.")
    publications = json.loads(config.PUBLICATIONS_FILE.read_text(encoding="utf-8"))
    index = InvertedIndex.load()
    summary = index.update(publications)
    index.save()
    print(f"[index] {summary}")
    return index


if __name__ == "__main__":
    build_index_from_store()
