"""Build data/documents.csv for Task 2 (document clustering).

The corpus below is 120 original news-style documents written for this
coursework — 40 each for Economics, Entertainment and Politics. Using original
text avoids reproducing copyrighted BBC article bodies while giving a corpus
with the same register and vocabulary distribution.

To use real articles instead
----------------------------
Append your own rows to data/documents.csv with columns ``text,category,source``
(or call ``add_document()`` below), keeping the source URL in the ``source``
column so it can be cited in the report's references. The clustering pipeline
reads whatever is in the CSV — nothing else needs to change.

The ``category`` column is *not* used to fit the model. K-means is unsupervised;
the labels exist only so we can evaluate how well the discovered clusters line
up with the real topics.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from scripts._documents import ECONOMICS, ENTERTAINMENT, POLITICS

SOURCE_NOTE = ("Original text written for STW7071CEM coursework; replace with "
               "cited BBC/news articles if required")


def build(path=config.CORPUS_FILE) -> int:
    rows = []
    for category, documents in (("economics", ECONOMICS),
                                ("entertainment", ENTERTAINMENT),
                                ("politics", POLITICS)):
        for i, text in enumerate(documents, 1):
            rows.append({
                "doc_id": f"{category[:3]}_{i:03d}",
                "text": " ".join(text.split()),
                "category": category,
                "source": SOURCE_NOTE,
            })

    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["doc_id", "text", "category", "source"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"[corpus] wrote {len(rows)} documents to {path}")
    for category in ("economics", "entertainment", "politics"):
        n = sum(1 for r in rows if r["category"] == category)
        print(f"         {category:<14} {n}")
    return len(rows)


def add_document(text: str, category: str, source: str,
                 path=config.CORPUS_FILE) -> None:
    """Append a real (cited) article to the corpus."""
    existing = sum(1 for _ in open(path, encoding="utf-8")) - 1 if path.exists() else 0
    with open(path, "a", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(
            [f"add_{existing + 1:03d}", " ".join(text.split()), category, source])


if __name__ == "__main__":
    build()
