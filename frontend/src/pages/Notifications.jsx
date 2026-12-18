import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { Alert, Empty, FeedbackMessage, PageHeader, Skeleton } from '../components/ui'
import { fmtDateTime } from '../format'

const SCORE_KINDS = ['penalty', 'suspended', 'no_show']

export default function Notifications() {
  const { user } = useAuth()
  const [items, setItems] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.get('/notifications')
      .then(({ data }) => {
        setItems(data.items)
        if (data.unread) api.post('/notifications/read-all').catch(() => {})
      })
      .catch((err) => setError(errorMessage(err)))
      .finally(() => setLoading(false))
  }, [])

  return (
    <>
      <PageHeader title="Notifications" />
      <Alert>{error}</Alert>
      {loading ? <Skeleton rows={4} /> : items.length === 0 ? <Empty>No notifications yet.</Empty> : (
        <ul className="notifications stagger">
          {items.map((n, i) => (
            <li key={n.id} style={{ '--i': i }} className={`note note-${n.kind} ${n.is_read ? '' : 'unread'}`}>
              <span className="note-body">
                <span>{n.message}</span>
                <FeedbackMessage sender={n.sender} text={n.feedback} />
                {user.role === 'student' && SCORE_KINDS.includes(n.kind) && <Link to="/my-bookings#score">See score history</Link>}
                {n.link && !SCORE_KINDS.includes(n.kind) && <Link to={n.link}>{n.kind === 'waitlist' ? 'Book it now' : 'Open'}</Link>}
              </span>
              <span className="muted small">{fmtDateTime(n.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
