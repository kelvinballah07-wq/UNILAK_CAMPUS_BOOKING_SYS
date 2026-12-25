import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api from '../api'
import { useAuth } from '../auth'
import { fmtDateTime } from '../format'
import { Bone, FeedbackMessage } from './ui'

const SCORE_KINDS = ['penalty', 'suspended', 'no_show']

/** The bell in the header: opens a panel with the latest notifications and staff feedback. */
export default function NotificationBell({ unread, onRead }) {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState(null)
  const ref = useRef(null)
  const location = useLocation()

  useEffect(() => setOpen(false), [location.pathname])
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false) }
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc) }
  }, [open])

  const toggle = async () => {
    const next = !open
    setOpen(next)
    if (!next) return
    try {
      const { data } = await api.get('/notifications')
      setItems(data.items.slice(0, 6))
      if (data.unread) { await api.post('/notifications/read-all'); onRead() }
    } catch { setItems([]) }
  }

  return (
    <div className="bell-wrap" ref={ref}>
      <button className="bell" onClick={toggle} aria-haspopup="dialog" aria-expanded={open}
        aria-label={`Notifications, ${unread} unread`}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        {unread > 0 && <span className="bell-count" key={unread}>{unread}</span>}
      </button>
      <div className={`bell-panel ${open ? 'open' : ''}`} role="dialog" aria-label="Notifications">
        <div className="bell-head">
          <strong>Notifications</strong>
          <Link to="/notifications">See all</Link>
        </div>
        {items === null ? <div className="bell-skeleton" role="status" aria-label="Loading">{[0, 1, 2].map((i) => <div key={i}><Bone w={["80%", "65%", "72%"][i]} /><Bone w="35%" h={9} /></div>)}</div>
          : items.length === 0 ? <p className="muted small bell-empty">You have no notifications yet.</p> : (
            <ul>
              {items.map((n, i) => (
                <li key={n.id} className={`bell-item note-${n.kind} ${n.is_read ? '' : 'unread'}`} style={{ '--i': i }}>
                  <p>{n.message}</p>
                  <FeedbackMessage sender={n.sender} text={n.feedback} compact />
                  <span className="muted small">{fmtDateTime(n.created_at)}</span>
                  {user.role === 'student' && SCORE_KINDS.includes(n.kind) && <Link className="small" to="/my-bookings#score">See score history</Link>}
                  {n.link && !SCORE_KINDS.includes(n.kind) && <Link className="small" to={n.link}>{n.kind === 'waitlist' ? 'Book it now' : n.kind === 'announcement' ? 'All announcements' : 'Open'}</Link>}
                </li>
              ))}
            </ul>
          )}
      </div>
    </div>
  )
}
