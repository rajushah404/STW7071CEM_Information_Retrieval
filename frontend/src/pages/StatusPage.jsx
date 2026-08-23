import { useEffect, useState } from 'react'
import { getStatus } from '../api'

export default function StatusPage() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    getStatus().then(setData).catch((e) => setError(e.message))
  }, [])

  if (error) {
    return (
      <div className="notice">
        <p>
          <strong>Could not reach the API.</strong> {error}
        </p>
      </div>
    )
  }
  if (!data) return null

  const { index, crawl_log: log, cluster_metrics: cm } = data

  return (
    <section className="page">
      <p className="eyebrow">System</p>
      <h1>Index and crawl status</h1>

      <dl className="figures wide">
        <div>
          <dt>Documents indexed</dt>
          <dd>{index.documents}</dd>
        </div>
        <div>
          <dt>Distinct terms</dt>
          <dd>{index.vocabulary}</dd>
        </div>
        <div>
          <dt>Postings</dt>
          <dd>{index.postings}</dd>
        </div>
        <div>
          <dt>Index built</dt>
          <dd>{index.built_at ? index.built_at.slice(0, 16) : '—'}</dd>
        </div>
      </dl>

      <h2 className="section-rule">Crawl history</h2>
      {log.length > 0 ? (
        <>
          <table className="log">
            <thead>
              <tr>
                <th>Run</th>
                <th>Crawled</th>
                <th>New</th>
                <th>Updated</th>
                <th>Total held</th>
                <th>Members</th>
              </tr>
            </thead>
            <tbody>
              {log.map((entry) => (
                <tr key={entry.timestamp}>
                  <td className="mono">{entry.timestamp.slice(0, 16).replace('T', ' ')}</td>
                  <td>{entry.crawled}</td>
                  <td>{entry.added}</td>
                  <td>{entry.updated}</td>
                  <td>{entry.total_in_store}</td>
                  <td>{entry.members}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="fine">
            Each row is one scheduled run. &ldquo;New&rdquo; counts publications seen
            for the first time — this is what makes the weekly crawl an incremental
            update rather than a rebuild.
          </p>
        </>
      ) : (
        <div className="notice">
          <p>
            No crawl has run yet. Start one with <code>python scripts/run_crawl.py</code>,
            or schedule the weekly job with <code>python scripts/scheduler.py</code>.
          </p>
        </div>
      )}

      {cm && (
        <>
          <h2 className="section-rule">Clustering model</h2>
          <dl className="figures wide">
            <div>
              <dt>Documents</dt>
              <dd>{cm.n_documents}</dd>
            </div>
            <div>
              <dt>Clusters</dt>
              <dd>{cm.n_clusters}</dd>
            </div>
            <div>
              <dt>Adjusted Rand index</dt>
              <dd>{cm.adjusted_rand_index}</dd>
            </div>
            <div>
              <dt>Silhouette</dt>
              <dd>{cm.silhouette}</dd>
            </div>
          </dl>
        </>
      )}
    </section>
  )
}
