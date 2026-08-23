"""Query processor and ranked retrieval.

The query goes through the *same* preprocessing pipeline as the documents, then
is scored against the inverted index with cosine similarity over TF-IDF
vectors (lnc.ltc). Three refinements sit on top of the base score:

* **Phrase bonus** — a document whose title or author string contains the raw
  query verbatim is boosted, so "community transformation" outranks a document
  that merely mentions both words far apart.
* **Coverage bonus** — documents matching more of the query terms are preferred,
  which approximates Boolean AND behaviour without discarding partial matches.
* **Recency tie-break** — equal scores are ordered newest first, matching what
  users expect from a scholarly search interface.

Boolean operators are supported for power users: ``AND``, ``OR``, ``NOT``, and
quoted "exact phrases".
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from src.indexer import InvertedIndex
from src.preprocessing import normalise, tokenise

_QUOTED = re.compile(r'"([^"]+)"')


class SearchEngine:
    def __init__(self, index: InvertedIndex | None = None,
                 publications: list[dict] | None = None):
        self.index = index or InvertedIndex.load()
        if publications is None:
            publications = (json.loads(config.PUBLICATIONS_FILE.read_text(encoding="utf-8"))
                            if config.PUBLICATIONS_FILE.exists() else [])
        self.publications = publications
        self.by_url = {p["publication_url"]: p for p in publications}

    # -- query parsing ------------------------------------------------------ #
    @staticmethod
    def parse_query(query: str) -> dict:
        """Split a raw query into phrases, required, optional and excluded terms."""
        phrases = _QUOTED.findall(query)
        stripped = _QUOTED.sub(" ", query)

        must, should, must_not = [], [], []
        tokens = stripped.split()
        i = 0
        while i < len(tokens):
            word = tokens[i]
            upper = word.upper()
            if upper == "NOT" and i + 1 < len(tokens):
                must_not.extend(tokenise(tokens[i + 1]))
                i += 2
                continue
            if upper in {"AND", "OR"}:
                i += 1
                continue
            if word.startswith("-") and len(word) > 1:
                must_not.extend(tokenise(word[1:]))
                i += 1
                continue
            should.extend(tokenise(word))
            i += 1

        for phrase in phrases:
            must.extend(tokenise(phrase))

        explicit_and = " AND " in f" {query.upper()} "
        return {
            "phrases": [normalise(p) for p in phrases],
            "must": must if not explicit_and else must + should,
            "should": should,
            "must_not": must_not,
            "all_terms": list(dict.fromkeys(must + should)),
            "raw": query.strip(),
        }

    # -- scoring ------------------------------------------------------------ #
    def _cosine_scores(self, terms: list[str]) -> dict[str, float]:
        query_tf: dict[str, float] = defaultdict(float)
        for term in terms:
            query_tf[term] += 1.0

        query_weights, norm = {}, 0.0
        for term, tf in query_tf.items():
            weight = (1 + math.log10(tf)) * self.index.idf(term)
            if weight > 0:
                query_weights[term] = weight
                norm += weight ** 2
        norm = math.sqrt(norm) or 1.0

        scores: dict[str, float] = defaultdict(float)
        for term, q_weight in query_weights.items():
            idf = self.index.idf(term)
            for doc_id, tf in self.index.postings.get(term, {}).items():
                scores[doc_id] += (tf * idf) * q_weight

        return {doc: score / (norm * self.index.doc_norms.get(doc, 1.0))
                for doc, score in scores.items()}

    def _searchable_text(self, pub: dict) -> str:
        authors = " ".join(a["name"] for a in pub.get("authors", []))
        return normalise(f"{pub.get('title', '')} {authors} "
                         f"{pub.get('abstract', '')} {pub.get('journal', '')}")

    def search(self, query: str, top_k: int = 20) -> list[dict]:
        parsed = self.parse_query(query)
        if not parsed["all_terms"] and not parsed["phrases"]:
            return []

        scores = self._cosine_scores(parsed["all_terms"])
        if not scores:
            return []

        matched_terms = {}
        for doc_id in scores:
            matched_terms[doc_id] = [
                t for t in parsed["all_terms"]
                if doc_id in self.index.postings.get(t, {})
            ]

        results = []
        for doc_id, base in scores.items():
            pub = self.by_url.get(doc_id)
            if pub is None:
                continue

            text = self._searchable_text(pub)

            if any(t in self.index.postings and doc_id in self.index.postings[t]
                   for t in parsed["must_not"]):
                continue
            if parsed["must"] and not all(
                    doc_id in self.index.postings.get(t, {}) for t in parsed["must"]):
                continue

            score = base
            for phrase in parsed["phrases"]:
                if phrase and phrase in text:
                    score += config.PHRASE_BONUS
            raw_norm = normalise(parsed["raw"])
            if raw_norm and raw_norm in text:
                score += config.PHRASE_BONUS

            n_terms = len(parsed["all_terms"]) or 1
            coverage = len(matched_terms[doc_id]) / n_terms
            score *= (0.6 + 0.4 * coverage)

            results.append({
                "score": round(score, 5),
                "coverage": round(coverage, 3),
                "matched_terms": matched_terms[doc_id],
                "publication": pub,
                "snippet": self.make_snippet(pub, parsed["all_terms"]),
            })

        results.sort(key=lambda r: (-r["score"],
                                    -int(r["publication"].get("year") or 0)))
        return results[:top_k]

    # -- presentation ------------------------------------------------------- #
    @staticmethod
    def make_snippet(pub: dict, terms: list[str], width: int = 240) -> str:
        """Return an abstract/journal fragment centred on the first query match."""
        source = pub.get("abstract") or pub.get("journal") or pub.get("date_text") or ""
        if not source:
            return ""
        lowered = source.lower()
        position = -1
        for term in terms:
            position = lowered.find(term[:6])
            if position != -1:
                break
        if position == -1:
            return source[:width] + ("…" if len(source) > width else "")
        start = max(0, position - width // 3)
        end = min(len(source), start + width)
        prefix = "…" if start > 0 else ""
        suffix = "…" if end < len(source) else ""
        return f"{prefix}{source[start:end].strip()}{suffix}"

    @staticmethod
    def format_result(rank: int, result: dict) -> str:
        """Plain-text rendering with clickable terminal hyperlinks (OSC 8)."""
        pub = result["publication"]

        def link(url: str, label: str) -> str:
            return f"\033]8;;{url}\033\\{label}\033]8;;\033\\" if url else label

        authors = ", ".join(
            link(a["profile_url"], a["name"]) + ("*" if a.get("is_centre_member") else "")
            for a in pub.get("authors", [])[:8]
        )
        year = pub.get("year") or "n.d."
        lines = [
            f"{rank:>2}. {link(pub['publication_url'], pub['title'])}  [{result['score']:.4f}]",
            f"    {authors}",
            f"    {year} · {pub.get('journal') or pub.get('type') or 'Publication'}",
            f"    {pub['publication_url']}",
        ]
        if result["snippet"]:
            lines.append(f"    {result['snippet']}")
        return "\n".join(lines)


def cli() -> None:
    """Interactive command-line search (fallback interface)."""
    engine = SearchEngine()
    if not engine.publications:
        print("No publications indexed yet. Run: python scripts/run_crawl.py")
        return
    print(f"Vertical search over {len(engine.publications)} publications from the "
          f"Centre for Healthcare and Community Transformation.")
    print("Tips: \"exact phrase\", term AND term, -excluded.  Blank line quits.\n")
    while True:
        try:
            query = input("search> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not query:
            break
        results = engine.search(query)
        if not results:
            print("No matching publications. Try fewer or more general terms.\n")
            continue
        print(f"\n{len(results)} results for '{query}':\n")
        for rank, result in enumerate(results, 1):
            print(SearchEngine.format_result(rank, result), "\n")


if __name__ == "__main__":
    cli()
