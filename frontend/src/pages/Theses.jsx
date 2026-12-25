import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { Alert, Empty, PageHeader, Skeleton } from '../components/ui'

/** Thesis library: approved final-year projects from past students. */
export default function Theses() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [q, setQ] = useState('')
  const [department, setDepartment] = useState('')
  const [year, setYear] = useState('')

  useEffect(() => {
    const t = setTimeout(() => {
      api.get('/theses', { params: { q: q || undefined, department: department || undefined, year: year || undefined } })
        .then(({ data: d }) => { setData(d); setError('') })
        .catch((err) => setError(errorMessage(err)))
    }, q ? 250 : 0)
    return () => clearTimeout(t)
  }, [q, department, year])

  const items = data?.items || []

  return (
    <>
      <PageHeader title="Thesis library"
        subtitle="Approved final-year projects from past students. Read them online for ideas and references. No booking needed.">
        {data?.can_manage && <Link to="/theses/new" className="btn btn-primary">Add a thesis</Link>}
      </PageHeader>
      <Alert onClose={() => setError('')}>{error}</Alert>
      <div className="thesis-filters">
        <label className="grow">Search
          <input type="search" value={q} placeholder="Title, author or keyword" onChange={(e) => setQ(e.target.value)} />
        </label>
        <label>Department
          <select value={department} onChange={(e) => setDepartment(e.target.value)}>
            <option value="">All departments</option>
            {(data?.departments || []).map((d) => <option key={d}>{d}</option>)}
          </select>
        </label>
        <label>Year
          <select value={year} onChange={(e) => setYear(e.target.value)}>
            <option value="">All years</option>
            {(data?.years || []).map((y) => <option key={y}>{y}</option>)}
          </select>
        </label>
      </div>
      {!data ? <Skeleton rows={4} /> : (
        <>
          <p className="muted small">{items.length} {items.length === 1 ? 'thesis' : 'theses'}</p>
          {items.length === 0 ? (
            <Empty>{q || department || year ? 'No thesis matches this search.' : 'No theses have been added yet.'}</Empty>
          ) : (
            <ul className="thesis-list">
              {items.map((t) => (
                <li key={t.id}>
                  <div className="thesis-main">
                    <h3><Link to={`/theses/${t.id}`}>{t.title}</Link></h3>
                    <p className="muted small">{t.author_name}, {t.department}, {t.year}</p>
                  </div>
                  <span className="muted small thesis-access">{t.allow_download ? 'Read or download' : 'Read online only'}</span>
                  <Link to={`/theses/${t.id}`} className="btn btn-primary btn-small">Open</Link>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </>
  )
}