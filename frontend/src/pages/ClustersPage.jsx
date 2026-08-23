import { useEffect, useState } from 'react'
import { assignCluster, getClusters } from '../api'

export default function ClustersPage() {
  const [clustersData, setClustersData] = useState(null)
  const [modelError, setModelError] = useState(null)
  const [text, setText] = useState('')
  const [prediction, setPrediction] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    getClusters().then(setClustersData).catch((e) => setModelError(e.message))
  }, [])

  async function onSubmit(e) {
    e.preventDefault()
    if (!text.trim()) return
    setSubmitting(true)
    try {
      const result = await assignCluster(text.trim())
      setPrediction(result)
    } catch (e) {
      setPrediction({ error: e.message })
    } finally {
      setSubmitting(false)
    }
  }

  if (modelError) {
    return (
      <section className="page">
        <p className="eyebrow">Task 2 &middot; unsupervised</p>
        <h1>Assign a document to a cluster</h1>
        <div className="notice">
          <p>
            <strong>No trained model found.</strong> Train it first:
          </p>
          <pre>
            <code>
              python scripts/build_corpus.py{'\n'}python src/clustering.py
            </code>
          </pre>
        </div>
      </section>
    )
  }

  return (
    <section className="page">
      <p className="eyebrow">Task 2 &middot; unsupervised</p>
      <h1>Assign a document to a cluster</h1>
      <p className="lede">
        The model was trained with K-means on TF-IDF features reduced by latent
        semantic analysis. It never saw the category labels during fitting — they are
        used only to name the clusters it discovered.
      </p>

      <form className="doc-form" onSubmit={onSubmit}>
        <label htmlFor="document">Paste a document — a sentence or a whole article</label>
        <textarea
          id="document"
          rows={6}
          required
          placeholder="Interest rates were held again as inflation stayed above target…"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={submitting}>
          {submitting ? 'Assigning…' : 'Assign to cluster'}
        </button>
      </form>

      {prediction && prediction.error && (
        <div className="notice">
          <p>{prediction.error}</p>
        </div>
      )}

      {prediction && !prediction.error && (
        <div className="verdict">
          <p className="verdict-label">Assigned cluster</p>
          <p className="verdict-name">{prediction.cluster_name}</p>
          <p className="verdict-conf">
            {(prediction.confidence * 100).toFixed(1)}% confidence &middot; cosine
            similarity {prediction.similarity}
          </p>

          <ul className="bars">
            {Object.entries(prediction.scores).map(([name, score]) => (
              <li key={name}>
                <span className="bar-label">{name}</span>
                <span className="bar">
                  <i style={{ width: `${(score * 100).toFixed(1)}%` }} />
                </span>
                <span className="bar-value">{(score * 100).toFixed(1)}%</span>
              </li>
            ))}
          </ul>

          <p className="processed">
            <span>After preprocessing:</span> <code>{prediction.processed_text}</code>
          </p>
        </div>
      )}

      <h2 className="section-rule">The three clusters</h2>
      <div className="cluster-grid">
        {clustersData?.clusters.map((c) => (
          <article className="cluster-card" key={c.id}>
            <p className="cluster-id">Cluster {c.id}</p>
            <h3>{c.name}</h3>
            <p className="cluster-terms">
              {c.top_terms.map((term) => (
                <code key={term}>{term}</code>
              ))}
            </p>
            <p className="fine">{c.size} documents</p>
          </article>
        ))}
      </div>

      {clustersData?.metrics && (
        <>
          <h2 className="section-rule">How well do the clusters match the real categories?</h2>
          <dl className="figures wide">
            <div>
              <dt>Adjusted Rand index</dt>
              <dd>{clustersData.metrics.adjusted_rand_index}</dd>
            </div>
            <div>
              <dt>Normalised mutual info</dt>
              <dd>{clustersData.metrics.normalised_mutual_info}</dd>
            </div>
            <div>
              <dt>Homogeneity</dt>
              <dd>{clustersData.metrics.homogeneity}</dd>
            </div>
            <div>
              <dt>Completeness</dt>
              <dd>{clustersData.metrics.completeness}</dd>
            </div>
            <div>
              <dt>Silhouette</dt>
              <dd>{clustersData.metrics.silhouette}</dd>
            </div>
            <div>
              <dt>Documents</dt>
              <dd>{clustersData.metrics.n_documents}</dd>
            </div>
          </dl>
          <p className="fine">
            Adjusted Rand index of 1.0 would mean the clusters reproduce the three
            categories exactly; 0.0 would mean the agreement is no better than chance.
            Silhouette is low in absolute terms because text vectors remain
            high-dimensional and sparse even after reduction — it is useful for
            comparing values of k, not as an absolute quality score.
          </p>
        </>
      )}
    </section>
  )
}
