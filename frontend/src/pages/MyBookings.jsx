import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Empty, FeedbackMessage, PageHeader, ScoreBadge, StatusBadge, Skeleton } from '../components/ui'
import { bookingLength, fmtDateTime, fmtSlot, minutesText } from '../format'

const ACTIVE = ['pending', 'approved', 'checked_out']

export default function MyBookings() {
  const { user, refresh } = useAuth()
  const [bookings, setBookings] = useState([])
  const [events, setEvents] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [showAll, setShowAll] = useState(false)

  const [waits, setWaits] = useState([])
  const load = () => Promise.all([api.get('/bookings/mine'), api.get('/auth/me/score-events'), api.get('/waitlist/mine')])
    .then(([b, e, w]) => { setBookings(b.data); setEvents(e.data); setWaits(w.data) })
    .catch((err) => setError(errorMessage(err)))
    .finally(() => setLoading(false))

  useEffect(() => { load(); refresh() }, [])  // eslint-disable-line react-hooks/exhaustive-deps

  // Opened from a penalty notification: bring the score history into view.
  const location = useLocation()
  useEffect(() => {
    if (!loading && location.hash === '#score') {
      document.getElementById('score')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [loading, location.hash])

  const leave = async (id) => {
    try { await api.delete(`/waitlist/${id}`); load() } catch (err) { setError(errorMessage(err)) }
  }
  const activeWaits = waits.filter((w) => ['waiting', 'notified'].includes(w.status))

  const cancel = async (id) => {
    if (!confirm('Cancel this booking?')) return
    try {
      await api.post(`/bookings/${id}/cancel`)
      load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const upcoming = bookings.filter((b) => ACTIVE.includes(b.status))
    .sort((a, b) => a.start_time.localeCompare(b.start_time))
  const past = bookings.filter((b) => !ACTIVE.includes(b.status))

  const row = (b) => (
    <tr key={b.id} className={b.is_overdue ? 'row-overdue' : ''}>
      <td><Link to={`/resources/${b.resource_id}`}>{b.resource_name}</Link></td>
      <td>{fmtSlot(b.start_time, b.end_time)}<div className="muted small">{bookingLength(b.start_time, b.end_time)}</div></td>
      <td><StatusBadge status={b.status} overdue={b.is_overdue} />
        {b.decision_note && (b.decided_by
                  ? <FeedbackMessage sender={{ full_name: b.decided_by, photo_url: b.decided_by_photo }} text={b.decision_note} compact />
                  : <div className="muted small">{b.decision_note}</div>)}
        {b.usage?.minutes_late > 0 && <div className="muted small">Returned {minutesText(b.usage.minutes_late)} late</div>}
        {['damaged', 'missing_parts'].includes(b.usage?.return_condition) && (
          <div className="small text-bad">Returned {b.usage.return_condition === 'damaged' ? 'damaged' : 'with missing parts'}: {b.usage.return_note}</div>
        )}
      </td>
      <td className="actions">
        {['pending', 'approved'].includes(b.status) &&
          <button className="btn btn-small btn-ghost" onClick={() => cancel(b.id)}>Cancel</button>}
      </td>
    </tr>
  )

  return (
    <>
      <PageHeader title="My bookings" />
      <Alert onClose={() => setError('')}>{error}</Alert>
      {user.role === 'student' && (
        <section className={`panel score-panel ${location.hash === '#score' ? 'highlight' : ''}`} id="score">
          <div>
            <h2>Reliability score <ScoreBadge score={user.reliability_score} /></h2>
            <p className="muted small">
              Returning on time adds 2 points. A late return costs 10 points, plus 5 for each extra day.
              A no-show costs 5. Below 50, booking is suspended for 7 days.
            </p>
          </div>
          {events.length > 0 && (
            <ul className="score-events">
              {events.slice(0, 5).map((e) => (
                <li key={e.id}>
                  <span className={e.change > 0 ? 'plus' : 'minus'}>{e.change > 0 ? `+${e.change}` : e.change}</span>
                  {e.reason} <span className="muted small">· {fmtDateTime(e.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      <h2>Upcoming</h2>
      {loading ? <Skeleton rows={4} /> : upcoming.length === 0 ? (
        <Empty>No upcoming bookings. <Link to="/resources">Find a resource</Link></Empty>
      ) : (
        <div className="table-wrap"><table>
          <thead><tr><th>Resource</th><th>When</th><th>Status</th><th /></tr></thead>
          <tbody>{upcoming.map(row)}</tbody>
        </table></div>
      )}
      {activeWaits.length > 0 && (
        <>
          <h2>Waiting list</h2>
          <p className="muted small">You get a notification and an email if one of these times becomes free. Book it quickly: the first student to book gets it.</p>
          <div className="table-wrap"><table>
            <thead><tr><th>Resource</th><th>Time you want</th><th>Status</th><th /></tr></thead>
            <tbody>
              {activeWaits.map((w) => (
                <tr key={w.id}>
                  <td><Link to={`/resources/${w.resource_id}`}>{w.resource_name}</Link></td>
                  <td>{fmtSlot(w.start_time, w.end_time)}<div className="muted small">{bookingLength(w.start_time, w.end_time)}</div></td>
                  <td>{w.status === 'notified'
                    ? <span className="badge badge-approved">Free now: book it</span>
                    : <span className="badge badge-pending">Waiting</span>}</td>
                  <td className="actions">
                    {w.status === 'notified' && <Link className="btn btn-small btn-primary" to={`/resources/${w.resource_id}`}>Book</Link>}
                    <button className="btn btn-small btn-ghost" onClick={() => leave(w.id)}>Leave</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </>
      )}
      <h2>History</h2>
      {past.length === 0 ? <Empty>No past bookings yet.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr><th>Resource</th><th>When</th><th>Status</th><th /></tr></thead>
          <tbody>{(showAll ? past : past.slice(0, 15)).map(row)}</tbody>
        </table></div>
      )}
      {past.length > 15 && !showAll && (
        <button className="btn btn-ghost" onClick={() => setShowAll(true)}>Show all {past.length} past bookings</button>
      )}
    </>
  )
}
