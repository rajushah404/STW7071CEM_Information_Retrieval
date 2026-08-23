import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { getStats } from '../api'

function navClass({ isActive }) {
  return isActive ? 'on' : undefined
}

export default function Layout() {
  const [footerStats, setFooterStats] = useState(null)

  useEffect(() => {
    getStats().then(setFooterStats).catch(() => setFooterStats(null))
  }, [])

  return (
    <>
      <header className="masthead">
        <NavLink className="wordmark" to="/">
          <span className="wordmark-mark"></span>
          <span className="wordmark-text">Centre&nbsp;Search</span>
        </NavLink>
        <nav>
          <NavLink to="/" end className={navClass}>Search</NavLink>
          <NavLink to="/clusters" className={navClass}>Clustering</NavLink>
          <NavLink to="/status" className={navClass}>Status</NavLink>
        </nav>
      </header>

      <main>
        <Outlet />
      </main>

      <footer>
        <p>
          Vertical search restricted to the Centre for Healthcare and Community
          Transformation, Coventry University.
          {footerStats?.publications
            ? ` ${footerStats.publications} publications indexed${
                footerStats.index_built ? `, last built ${footerStats.index_built.slice(0, 10)}` : ''
              }.`
            : ''}
        </p>
        <p className="fine">
          STW7071CEM Information Retrieval coursework — React frontend. Real, live data
          from{' '}
          <a href="https://pureportal.coventry.ac.uk" target="_blank" rel="noopener noreferrer">
            pureportal.coventry.ac.uk
          </a>
          , crawled under its robots.txt rules — via individual page discovery rather
          than the site's own (Cloudflare-protected) bulk listings, so this is
          necessarily a partial view of the centre's output (see the report for detail).
        </p>
      </footer>
    </>
  )
}
