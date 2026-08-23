import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { search } from '../api'

export default function SearchResultsPage() {
  const [params, setParams] = useSearchParams()
  const query = params.get('q') || ''
  const page = parseInt(params.get('page') || '1', 10)

  const [data, setData] = useState(null)
  const [inputValue, setInputValue] = useState(query)
  const [error, setError] = useState(null)

  useEffect(() => {
    setInputValue(query)
    if (!query) return
    setData(null)
    setError(null)
    search(query, page)
      .then(setData)
      .catch((e) => setError(e.message))
  }, [query, page])

  function onSubmit(e) {
    e.preventDefault()
    if (inputValue.trim()) setParams({ q: inputValue.trim() })
  }

  if (!query) {
    return (
      <div className="notice">
        <p>Type a query on the search page first.</p>
      </div>
    )
  }

  return (
    <>
      <div className="results-head">
        <form className="searchbar compact" role="search" onSubmit={onSubmit}>
          <input
            type="search"
            autoComplete="off"
            required
            aria-label="Search publications"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
          />
          <button type="submit">Search</button>
        </form>

        {data && (
          <p className="tally">
            {data.total} result{data.total === 1 ? '' : 's'} in {data.elapsed.toFixed(3)}s
            {data.parsed.all_terms.length > 0 && (
              <>
                {' '}
                &middot; matched on{' '}
                {data.parsed.all_terms.map((t) => (
                  <code key={t}>{t}</code>
                ))}
              </>
            )}
            {data.parsed.must_not.length > 0 && (
              <>
                {' '}
                &middot; excluding{' '}
                {data.parsed.must_not.map((t) => (
                  <code key={t}>{t}</code>
                ))}
              </>
            )}
          </p>
        )}
      </div>

      {error && (
        <div className="notice">
          <p>
            <strong>Search failed.</strong> {error}
          </p>
        </div>
      )}

      {data && data.results.length === 0 && (
        <div className="notice">
          <p>
            <strong>No publications matched &ldquo;{query}&rdquo;.</strong>
          </p>
          <p>
            Try fewer terms, drop any quotation marks, or search for a centre member by
            surname. The index only covers this one research centre, so general topics
            outside healthcare and community research will return nothing.
          </p>
        </div>
      )}

      {data && data.results.length > 0 && (
        <ol className="results" start={data.start_rank}>
          {data.results.map((r) => (
            <li className="result" key={r.url}>
              <div className="rail" title="Centre members among the authors">
                {r.centre_authors.length > 0 ? (
                  r.centre_authors.slice(0, 3).map((name) => <span key={name}>{name}</span>)
                ) : (
                  <span className="rail-none">centre publication</span>
                )}
              </div>

              <div className="body">
                <h2>
                  <a href={r.url} target="_blank" rel="noopener noreferrer"
                     dangerouslySetInnerHTML={{ __html: r.title_html }} />
                </h2>

                <p className="authors">
                  {r.authors.map((a, i) => (
                    <span key={a.profile_url || a.name}>
                      {a.profile_url ? (
                        <a href={a.profile_url} target="_blank" rel="noopener noreferrer"
                           className={a.is_centre_member ? 'member' : ''}
                           dangerouslySetInnerHTML={{ __html: a.name_html }} />
                      ) : (
                        <span className={a.is_centre_member ? 'member' : ''}
                              dangerouslySetInnerHTML={{ __html: a.name_html }} />
                      )}
                      {i < r.authors.length - 1 && <span className="sep">&middot;</span>}
                    </span>
                  ))}
                  {r.authors_truncated > 0 && (
                    <>
                      <span className="sep">&middot;</span>
                      <span className="more">+{r.authors_truncated} more</span>
                    </>
                  )}
                </p>

                <p className="meta">
                  <span className="year">{r.year || 'n.d.'}</span>
                  {r.journal && <span className="sep">&middot;</span>}
                  {r.journal}
                  {r.type && <span className="sep">&middot;</span>}
                  {r.type}
                </p>

                {r.snippet_html && (
                  <p className="snippet" dangerouslySetInnerHTML={{ __html: r.snippet_html }} />
                )}

                <p className="scoreline">
                  <a className="url" href={r.url} target="_blank" rel="noopener noreferrer">
                    {r.url}
                  </a>
                  <span
                    className="score"
                    title="Cosine similarity of TF-IDF vectors, adjusted for term coverage and phrase match"
                  >
                    {r.score.toFixed(4)} &middot; {Math.round(r.coverage * 100)}% of terms
                  </span>
                </p>
              </div>
            </li>
          ))}
        </ol>
      )}

      {data && data.pages > 1 && (
        <nav className="pager">
          {data.page > 1 && (
            <Link to={`/search?q=${encodeURIComponent(query)}&page=${data.page - 1}`}>
              ← Previous
            </Link>
          )}
          <span>
            Page {data.page} of {data.pages}
          </span>
          {data.page < data.pages && (
            <Link to={`/search?q=${encodeURIComponent(query)}&page=${data.page + 1}`}>
              Next →
            </Link>
          )}
        </nav>
      )}
    </>
  )
}
