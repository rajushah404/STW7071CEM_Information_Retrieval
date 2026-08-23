"""Task 2 — document clustering with TF-IDF + K-means.

Pipeline
--------
    documents.csv
      -> shared preprocessing (same module as the search engine)
      -> TF-IDF vectorisation (unigrams + bigrams, sublinear tf)
      -> K-means (k chosen by elbow + silhouette, confirmed at k=3)
      -> cluster labelling by majority vote against the true categories
      -> assignment of an unseen document to a cluster

Important
---------
The ``category`` column is never passed to ``fit``. K-means is unsupervised; the
labels are used only *after* fitting, for two purposes: naming each cluster in
the user interface, and evaluating cluster quality with adjusted Rand index,
normalised mutual information and homogeneity/completeness.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (adjusted_rand_score, completeness_score,
                             confusion_matrix, homogeneity_score,
                             normalized_mutual_info_score, silhouette_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import Normalizer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from src.preprocessing import preprocess


class DocumentClusterer:
    """TF-IDF + K-means clustering with human-readable cluster names."""

    def __init__(self, n_clusters: int = config.N_CLUSTERS,
                 random_state: int = config.RANDOM_STATE):
        self.n_clusters = n_clusters
        self.random_state = random_state
        self.pipeline: Pipeline | None = None
        self.cluster_names: dict[int, str] = {}
        self.cluster_terms: dict[int, list[str]] = {}
        self.metrics: dict = {}

    # -- data ---------------------------------------------------------------- #
    @staticmethod
    def load_corpus(path=config.CORPUS_FILE) -> pd.DataFrame:
        if not path.exists():
            raise FileNotFoundError(
                f"{path} not found — run: python scripts/build_corpus.py")
        df = pd.read_csv(path)
        df = df.dropna(subset=["text"]).reset_index(drop=True)
        df["clean"] = df["text"].apply(preprocess)
        df = df[df["clean"].str.strip().astype(bool)].reset_index(drop=True)
        return df

    # Vectoriser settings selected by grid search over min_df, max_df, n-gram
    # range and LSA dimensionality (see report, Table 5).
    N_COMPONENTS = 40

    def _vectoriser(self) -> TfidfVectorizer:
        return TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 2),
            min_df=2,
            max_df=0.5,
            sublinear_tf=True,
        )

    def _make_pipeline(self, n_clusters: int) -> Pipeline:
        """TF-IDF -> LSA -> L2 normalise -> K-means.

        Latent semantic analysis is essential here: raw TF-IDF vectors over a
        short-document corpus are so sparse that almost every pair of documents
        is near-orthogonal, and K-means has nothing to separate. Projecting to
        40 dense components lets documents that share *topic* rather than exact
        wording fall close together. L2 normalisation afterwards makes Euclidean
        K-means equivalent to spherical (cosine) K-means.
        """
        return Pipeline([
            ("tfidf", self._vectoriser()),
            ("svd", TruncatedSVD(n_components=self.N_COMPONENTS,
                                 random_state=self.random_state)),
            ("normalise", Normalizer(copy=False)),
            ("kmeans", KMeans(
                n_clusters=n_clusters,
                random_state=self.random_state,
                n_init=25,
                max_iter=500,
            )),
        ])

    # -- choosing k ---------------------------------------------------------- #
    def choose_k(self, texts: list[str], k_range=range(2, 9)) -> pd.DataFrame:
        """Elbow (inertia) and silhouette scan to justify the choice of k."""
        matrix = Pipeline([
            ("tfidf", self._vectoriser()),
            ("svd", TruncatedSVD(n_components=self.N_COMPONENTS,
                                 random_state=self.random_state)),
            ("normalise", Normalizer(copy=False)),
        ]).fit_transform(texts)

        rows = []
        for k in k_range:
            model = KMeans(n_clusters=k, random_state=self.random_state,
                           n_init=25, max_iter=500).fit(matrix)
            rows.append({
                "k": k,
                "inertia": round(float(model.inertia_), 4),
                "silhouette": round(float(
                    silhouette_score(matrix, model.labels_)), 4),
            })
        return pd.DataFrame(rows)

    # -- fitting ------------------------------------------------------------- #
    def fit(self, df: pd.DataFrame) -> "DocumentClusterer":
        texts = df["clean"].tolist()
        self.pipeline = self._make_pipeline(self.n_clusters)
        assignments = self.pipeline.fit_predict(texts)
        df = df.assign(cluster=assignments)

        self.cluster_terms = self.top_terms()
        self.cluster_names = self._name_clusters(df)
        self.metrics = self.evaluate(df)
        return self

    def top_terms(self, n: int = 12) -> dict[int, list[str]]:
        """The n highest-weighted features at each cluster centroid."""
        vectoriser = self.pipeline.named_steps["tfidf"]
        svd = self.pipeline.named_steps["svd"]
        kmeans = self.pipeline.named_steps["kmeans"]
        # Centroids live in LSA space; project them back to term space so the
        # descriptive terms are readable.
        centroids = svd.inverse_transform(kmeans.cluster_centers_)
        vocabulary = np.array(vectoriser.get_feature_names_out())
        order = centroids.argsort()[:, ::-1]
        return {int(c): vocabulary[order[c, :n]].tolist()
                for c in range(self.n_clusters)}

    def _name_clusters(self, df: pd.DataFrame) -> dict[int, str]:
        """Name each cluster by majority true category, falling back to top terms."""
        names = {}
        for cluster in sorted(df["cluster"].unique()):
            subset = df[df["cluster"] == cluster]
            if "category" in subset and subset["category"].notna().any():
                label, count = Counter(subset["category"]).most_common(1)[0]
                purity = count / len(subset)
                names[int(cluster)] = f"{label.title()} ({purity:.0%} pure)"
            else:
                names[int(cluster)] = ", ".join(self.cluster_terms[int(cluster)][:3])
        return names

    # -- evaluation ---------------------------------------------------------- #
    def evaluate(self, df: pd.DataFrame) -> dict:
        texts = df["clean"].tolist()
        matrix = self.pipeline[:-1].transform(texts)
        labels = df["cluster"].to_numpy()

        metrics = {
            "n_documents": int(len(df)),
            "n_clusters": self.n_clusters,
            "silhouette": round(float(silhouette_score(matrix, labels)), 4),
            "inertia": round(float(self.pipeline.named_steps["kmeans"].inertia_), 4),
            "cluster_sizes": {int(k): int(v)
                              for k, v in Counter(labels.tolist()).items()},
        }

        if "category" in df:
            truth = df["category"].tolist()
            metrics.update({
                "adjusted_rand_index": round(float(adjusted_rand_score(truth, labels)), 4),
                "normalised_mutual_info": round(float(
                    normalized_mutual_info_score(truth, labels)), 4),
                "homogeneity": round(float(homogeneity_score(truth, labels)), 4),
                "completeness": round(float(completeness_score(truth, labels)), 4),
            })
            categories = sorted(set(truth))
            metrics["contingency"] = {
                "categories": categories,
                "matrix": confusion_matrix(
                    truth, [f"c{c}" for c in labels],
                    labels=categories + [f"c{c}" for c in sorted(set(labels))]
                )[:len(categories), len(categories):].tolist(),
            }
        return metrics

    # -- inference ----------------------------------------------------------- #
    def predict(self, text: str) -> dict:
        """Assign an unseen document to a cluster, with distance-based confidence."""
        if self.pipeline is None:
            raise RuntimeError("Model not fitted or loaded.")
        clean = preprocess(text)
        if not clean.strip():
            return {"error": "Enter a document with at least a few meaningful words."}

        vector = self.pipeline[:-1].transform([clean])[0]
        kmeans = self.pipeline.named_steps["kmeans"]
        distances = kmeans.transform(vector.reshape(1, -1))[0]
        cluster = int(np.argmin(distances))

        # The document vector is L2-normalised, so cosine similarity to each
        # centroid is a directly interpretable measure of topical closeness.
        centroids = kmeans.cluster_centers_
        norms = np.linalg.norm(centroids, axis=1)
        norms[norms == 0] = 1.0
        similarity = centroids @ vector / norms

        # Softmax over similarities turns them into comparable confidences.
        # The temperature is small because similarities are tightly bunched.
        exponent = np.exp((similarity - similarity.max()) / 0.10)
        confidence = exponent / exponent.sum()

        return {
            "cluster": cluster,
            "cluster_name": self.cluster_names.get(cluster, f"Cluster {cluster}"),
            "confidence": round(float(confidence[cluster]), 4),
            "similarity": round(float(similarity[cluster]), 4),
            "distances": [round(float(d), 4) for d in distances],
            "scores": {self.cluster_names.get(i, f"Cluster {i}"): round(float(c), 4)
                       for i, c in enumerate(confidence)},
            "top_terms": self.cluster_terms.get(cluster, []),
            "processed_text": clean,
            "matched_terms": sorted(
                set(clean.split()) & set(" ".join(self.cluster_terms.get(cluster, [])).split())
            ),
        }

    # -- persistence --------------------------------------------------------- #
    def save(self, path=config.CLUSTER_MODEL_FILE) -> None:
        joblib.dump({
            "pipeline": self.pipeline,
            "cluster_names": self.cluster_names,
            "cluster_terms": self.cluster_terms,
            "metrics": self.metrics,
            "n_clusters": self.n_clusters,
        }, path)

    @classmethod
    def load(cls, path=config.CLUSTER_MODEL_FILE) -> "DocumentClusterer":
        bundle = joblib.load(path)
        model = cls(n_clusters=bundle["n_clusters"])
        model.pipeline = bundle["pipeline"]
        model.cluster_names = bundle["cluster_names"]
        model.cluster_terms = bundle["cluster_terms"]
        model.metrics = bundle["metrics"]
        return model


# --------------------------------------------------------------------------- #
# Plots (saved to data/ for direct inclusion in the report)
# --------------------------------------------------------------------------- #
def plot_k_selection(scan: pd.DataFrame, path=config.CLUSTER_ELBOW_FILE) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    ax1.plot(scan["k"], scan["inertia"], marker="o", color="#10243B")
    ax1.set(xlabel="k", ylabel="Inertia (within-cluster SSE)", title="Elbow method")
    ax1.grid(alpha=.3)
    ax2.plot(scan["k"], scan["silhouette"], marker="o", color="#0E7C7B")
    ax2.set(xlabel="k", ylabel="Mean silhouette (cosine)", title="Silhouette analysis")
    ax2.grid(alpha=.3)
    best = int(scan.loc[scan["silhouette"].idxmax(), "k"])
    ax2.axvline(best, ls="--", color="#C2544A",
                label=f"best silhouette at k={best}")
    ax2.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"[plot] {path}")


def plot_clusters(model: DocumentClusterer, df: pd.DataFrame,
                  path=config.CLUSTER_PLOT_FILE) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    coords = model.pipeline[:-1].transform(df["clean"].tolist())[:, :2]
    labels = model.pipeline.predict(df["clean"].tolist())

    fig, ax = plt.subplots(figsize=(7.5, 6))
    palette = ["#10243B", "#0E7C7B", "#C2544A", "#E8B33D", "#6B5B95"]
    for cluster in sorted(set(labels)):
        mask = labels == cluster
        ax.scatter(coords[mask, 0], coords[mask, 1], s=34, alpha=.75,
                   color=palette[cluster % len(palette)],
                   label=model.cluster_names.get(int(cluster), f"Cluster {cluster}"))
    ax.set(xlabel="LSA component 1", ylabel="LSA component 2",
           title=f"Document clusters (k={model.n_clusters}, TF-IDF + K-means)")
    ax.legend(frameon=False)
    ax.grid(alpha=.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"[plot] {path}")


def train() -> DocumentClusterer:
    df = DocumentClusterer.load_corpus()
    print(f"[corpus] {len(df)} documents, "
          f"{df['category'].nunique() if 'category' in df else '?'} categories")

    model = DocumentClusterer()
    scan = model.choose_k(df["clean"].tolist())
    print("\n[k selection]")
    print(scan.to_string(index=False))
    plot_k_selection(scan)

    model.fit(df)
    plot_clusters(model, df)
    model.save()

    print("\n[clusters]")
    for cluster, name in sorted(model.cluster_names.items()):
        print(f"  {cluster}: {name}")
        print(f"     top terms: {', '.join(model.cluster_terms[cluster][:10])}")

    print("\n[metrics]")
    print(json.dumps({k: v for k, v in model.metrics.items() if k != "contingency"},
                     indent=2))
    return model


if __name__ == "__main__":
    train()
