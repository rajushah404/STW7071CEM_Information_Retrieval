"""Evaluation of the search engine: precision, recall, F1, P@5, MAP.

Ground truth is hand-labelled against ``data/publications.json`` (by
publication id) rather than derived from any lexical rule. The corpus is the
crawler's own real, live output — 64 CHCT publications discovered via the
breadth-first crawl described in ``src/crawler.py`` (see the report for why
that's a partial, discovery-based crawl rather than a full one) — and at that
size it's both possible and more honest to label relevance by reading every
title/abstract directly, rather than pretending a keyword-overlap heuristic is
"ground truth".

Run:  python scripts/evaluate.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.search import SearchEngine

# query -> set of relevant publication ids (see data/publications.json "id")
QUERIES = {
    "chronic kidney disease dietary management": {
        "behavioural-determinants-of-dietary-selfmanagement-in-chronic-kid",
        "dietetic-management-of-hyperkalemia-in-chronic-kidney-disease-an-",
    },
    "COPD self-management": {
        "are-copd-self-management-mobile-applications-effective-a-systemat",
        "mood-monitoring-over-one-year-for-people-with-chronic-obstructive",
        "co-creating-a-digital-resource-to-support-smartwatch-use-in-copd-",
    },
    "postural orthostatic tachycardia syndrome": {
        "exercise-rehabilitation-for-people-with-postural-tachycardia-synd",
        "supportive-self-management-in-postural-orthostatic-tachycardia-sy",
        "understanding-the-experiences-of-people-who-have-postural-orthost",
    },
    "criteria led discharge": {
        "policies-procedures-and-guidelines-for-criteria-led-discharge-a-s",
        "policies-procedures-and-guidelines-for-criteria-led-discharge-a-s-2",
        "an-examination-of-policies-underpinning-implementation-of-criteri",
        "criteria-led-discharge-understanding-the-behaviours-for-successfu",
    },
    "workplace violence hospital staff": {
        "exploring-staff-experiences-and-perceptions-of-patient-perpetrate-2",
        "exploring-post-event-strategies-for-workplace-violence-affecting-",
        "what-happens-after-violence-and-abuse-from-patients",
        "response-engagement-and-support-after-violence-at-work-reset",
    },
    "midwifery leadership": {
        "characteristics-of-strong-midwifery-leaders-and-enablers-of-stron",
        "gender-inclusive-language-in-midwifery-and-perinatal-services-a-g",
    },
}

K_FOR_PRECISION_AT_K = 5


def doc_id(publication: dict) -> str:
    return publication["id"]


def evaluate_query(engine: SearchEngine, query: str, relevant: set[str]) -> dict:
    started = time.perf_counter()
    results = engine.search(query, top_k=200)
    elapsed_ms = (time.perf_counter() - started) * 1000

    ranked_ids = [doc_id(r["publication"]) for r in results]
    retrieved = set(ranked_ids)

    tp = len(retrieved & relevant)
    fp = len(retrieved - relevant)
    fn = len(relevant - retrieved)
    corpus_size = len(engine.publications)
    tn = corpus_size - tp - fp - fn

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    top_k = ranked_ids[:K_FOR_PRECISION_AT_K]
    precision_at_k = len(set(top_k) & relevant) / K_FOR_PRECISION_AT_K

    hits, correct = 0, 0.0
    for rank, rid in enumerate(ranked_ids, start=1):
        if rid in relevant:
            hits += 1
            correct += hits / rank
    average_precision = correct / len(relevant) if relevant else 0.0

    return {
        "query": query,
        "relevant": len(relevant),
        "retrieved": len(retrieved),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall, "f1": f1,
        f"p@{K_FOR_PRECISION_AT_K}": precision_at_k,
        "average_precision": average_precision,
        "response_time_ms": elapsed_ms,
    }


def main() -> None:
    engine = SearchEngine()
    if not engine.publications:
        print("No publications indexed. Run scripts/build_sample_publications.py "
              "and python -m src.indexer first.")
        return

    engine.search("warm up the lemmatiser and pos tagger before timing")

    rows = [evaluate_query(engine, q, rel) for q, rel in QUERIES.items()]

    print(f"Corpus size: {len(engine.publications)} publications\n")
    header = (f"{'query':<42}{'P':>7}{'R':>7}{'F1':>7}"
              f"{'P@5':>7}{'AP':>7}{'ms':>8}")
    print(header)
    print("-" * len(header))
    for r in rows:
        print(f"{r['query']:<42}{r['precision']:>7.2f}{r['recall']:>7.2f}"
              f"{r['f1']:>7.2f}{r[f'p@{K_FOR_PRECISION_AT_K}']:>7.2f}"
              f"{r['average_precision']:>7.2f}{r['response_time_ms']:>8.1f}")

    n = len(rows)
    macro = lambda key: sum(r[key] for r in rows) / n
    print("-" * len(header))
    print(f"{'MACRO AVERAGE':<42}{macro('precision'):>7.2f}{macro('recall'):>7.2f}"
          f"{macro('f1'):>7.2f}{macro(f'p@{K_FOR_PRECISION_AT_K}'):>7.2f}"
          f"{macro('average_precision'):>7.2f} (=MAP){' ':>1}")
    print(f"\nMean response time: {macro('response_time_ms'):.2f} ms")

    print("\nPer-query confusion matrix (TP / FP / FN / TN):")
    for r in rows:
        print(f"  {r['query']:<42} TP={r['tp']} FP={r['fp']} "
              f"FN={r['fn']} TN={r['tn']}")


if __name__ == "__main__":
    main()
