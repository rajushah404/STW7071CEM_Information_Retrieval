import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getStats } from '../api'

export default function HomePage() {
  const [stats, setStats] = useState(null)
  const [error, setError] = useState(null)
  const [query, setQuery] = useState('')
  const navigate = useNavigate()

  useEffect(() => {
    getStats().then(setStats).catch((e) => setError(e.message))
  }, [])

  function onSubmit(e) {
    e.preventDefault()
    if (query.trim()) navigate(`/search?q=${encodeURIComponent(query.trim())}`)
  }

  return (
    <section className="hero">
      <p className="eyebrow">Coventry University &middot; vertical index</p>
      <h1>
        Search the publications of the Centre for
        <br />
        Healthcare and Community Transformation
      </h1>

      <form className="searchbar" role="search" onSubmit={onSubmit}>
        <input
          type="search"
          autoFocus
          autoComplete="off"
          required
          placeholder="loneliness, social prescribing, an author's name…"
          aria-label="Search publications"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="submit">Search</button>
      </form>

      <p className="hint">
        Use <code>"quoted phrases"</code> for exact wording, <code>AND</code> to
        require every term, and <code>-word</code> to exclude one.
      </p>

      {error && (
        <div className="notice">
          <p>
            <strong>Could not reach the API.</strong> Is the Flask backend running at{' '}
            <code>http://127.0.0.1:5000</code>?
          </p>
          <p className="fine">{error}</p>
        </div>
      )}

      {stats?.publications ? (
        <dl className="figures">
          <div>
            <dt>Publications</dt>
            <dd>{stats.publications}</dd>
          </div>
          <div>
            <dt>Centre members</dt>
            <dd>{stats.members}</dd>
          </div>
          <div>
            <dt>Index terms</dt>
            <dd>{stats.vocabulary}</dd>
          </div>
          {stats.year_from && (
            <div>
              <dt>Years covered</dt>
              <dd>
                {stats.year_from}–{stats.year_to}
              </dd>
            </div>
          )}
        </dl>
      ) : (
        !error &&
        stats && (
          <div className="notice">
            <p>
              <strong>The index is empty.</strong> Crawl the centre's pureportal pages
              first:
            </p>
            <pre>
              <code>python scripts/run_crawl.py</code>
            </pre>
            <p>
              The crawler reads robots.txt, waits between requests and writes to{' '}
              <code>data/publications.json</code>. It takes a few minutes.
            </p>
          </div>
        )
      )}
    </section>
  )
}
