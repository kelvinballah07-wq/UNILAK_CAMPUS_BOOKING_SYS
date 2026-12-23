import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Empty, PageHeader, StatusBadge, Skeleton } from '../components/ui'
import { AREA_LABELS, TYPE_LABELS, fmtDuration } from '../format'
import { AnnouncementCard } from './Announcements'

export default function Resources() {
  const { isStaff } = useAuth()
  const [resources, setResources] = useState([])
  const [area, setArea] = useState('')
  const [type, setType] = useState('')
  const [q, setQ] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [news, setNews] = useState([])

  // The two newest announcements, shown above the list
  useEffect(() => {
    api.get('/announcements', { params: { limit: 2 } }).then(({ data }) => setNews(data)).catch(() => {})
  }, [])

  useEffect(() => {
    const params = {}
    if (area) params.area = area
    if (type) params.type = type
    if (q.trim()) params.q = q.trim()
    const timer = setTimeout(() => {
      api.get('/resources', { params })
        .then(({ data }) => setResources(data))
        .catch((err) => setError(errorMessage(err)))
        .finally(() => setLoading(false))
    }, 200)
    return () => clearTimeout(timer)
  }, [area, type, q])

  return (
    <>
      <PageHeader title="Resources" subtitle={isStaff ? 'Choose a resource to see its bookings.' : 'Choose a resource to see its calendar and book a free slot.'} />
      {news.length > 0 && (
        <section className="announcement-strip" aria-label="Announcements">
          {news.map((item) => <AnnouncementCard key={item.id} item={item} compact />)}
          <Link to="/announcements" className="small">All announcements</Link>
        </section>
      )}
      <div className="filters">
        <div className="segmented" role="group" aria-label="Area">
          {[['', 'All'], ['library', 'Library'], ['laboratory', 'Laboratory']].map(([value, label]) => (
            <button key={value} className={area === value ? 'active' : ''} onClick={() => setArea(value)}>
              {label}
            </button>
          ))}
        </div>
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type">
          <option value="">All types</option>
          {Object.entries(TYPE_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <input type="search" placeholder="Search by name or author" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <Alert>{error}</Alert>
      {loading ? <Skeleton rows={6} card /> : resources.length === 0 ? (
        <Empty>No resources match these filters.</Empty>
      ) : (
        <div className="card-grid stagger">
          {resources.map((r, i) => (
            <Link key={r.id} to={`/resources/${r.id}`} className={`resource-card area-${r.area} ${r.status}`} style={{ '--i': i }}>
              <div className="resource-card-top">
                <span className={`area-tag area-${r.area}`}>{AREA_LABELS[r.area]}</span>
                {r.status !== 'available' && <StatusBadge status={r.status} />}
              </div>
              <h3>{r.name}</h3>
              <p className="muted small">{TYPE_LABELS[r.resource_type]}{r.location ? `, ${r.location}` : ''}</p>
              <ul className="facts">
                <li>Up to {fmtDuration(r.max_hours)}{r.is_equipment && r.max_hours >= 24 ? ', hours or days' : ''}</li>
                <li>{r.requires_approval ? 'Needs staff approval' : 'Confirmed instantly'}</li>
                {r.is_equipment && <li>Collect and return at the desk (QR)</li>}
              </ul>
            </Link>
          ))}
        </div>
      )}
    </>
  )
}
