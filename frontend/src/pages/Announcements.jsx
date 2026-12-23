import { useCallback, useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Avatar, Empty, PageHeader, Skeleton } from '../components/ui'
import { fmtDate, fmtDateTime } from '../format'

const TITLE_MAX = 120
const MESSAGE_MAX = 1000
const AUDIENCE = { library: 'Library', laboratory: 'Laboratory', all: 'Library and laboratory' }

/** One announcement as students and staff see it. */
export function AnnouncementCard({ item, onEnd, compact }) {
  const ended = new Date(item.ends_at) <= new Date()
  return (
    <article className={`announcement ${compact ? 'announcement-compact' : ''} ${ended ? 'is-ended' : ''}`}>
      <header>
        <Avatar user={item.sender || { full_name: 'Staff' }} size={compact ? 28 : 36} />
        <div>
          <h3>{item.title}</h3>
          <p className="muted small">
            {item.sender?.full_name || 'Staff'}, {AUDIENCE[item.audience]} · {fmtDateTime(item.created_at)}
          </p>
        </div>
      </header>
      <p className="announcement-text">{item.message}</p>
      {!compact && (
        <footer className="muted small">
          {ended ? `Ended ${fmtDate(item.ends_at)}` : `Shown until ${fmtDate(item.ends_at)}`}
          {item.recipients !== undefined && ` · sent to ${item.recipients} student${item.recipients === 1 ? '' : 's'}${item.emailed ? ', also by email' : ''}`}
          {onEnd && !ended && <button type="button" className="btn btn-ghost btn-small" onClick={() => onEnd(item)}>End now</button>}
        </footer>
      )}
    </article>
  )
}

function NewAnnouncement({ user, onPosted }) {
  const fixedArea = user.role === 'staff' && user.department // a librarian or lab technician
  const [form, setForm] = useState({ title: '', message: '', audience: fixedArea || 'all', ends_on: '', send_email: false })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const set = (patch) => setForm((f) => ({ ...f, ...patch }))

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/announcements', form)
      setForm({ title: '', message: '', audience: fixedArea || 'all', ends_on: '', send_email: false })
      onPosted(data)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel">
      <h2>New announcement</h2>
      <p className="muted">Every student receives it in their notifications, and it is listed on this page until it ends.</p>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <form onSubmit={submit} className="stack">
        <label>
          Title
          <input value={form.title} maxLength={TITLE_MAX} required onChange={(e) => set({ title: e.target.value })}
            placeholder="e.g. The computer lab closes at 2 pm on Friday" />
        </label>
        <label className="feedback-box">
          Message
          <textarea rows={4} value={form.message} maxLength={MESSAGE_MAX} required
            onChange={(e) => set({ message: e.target.value })} />
          <span className={`counter ${form.message.length > MESSAGE_MAX - 50 ? 'near' : ''}`}>{form.message.length}/{MESSAGE_MAX}</span>
        </label>
        <div className="form-grid">
          <label>
            From
            {fixedArea
              ? <input value={AUDIENCE[fixedArea]} disabled />
              : (
                <select value={form.audience} onChange={(e) => set({ audience: e.target.value })}>
                  <option value="all">Library and laboratory</option>
                  <option value="library">Library</option>
                  <option value="laboratory">Laboratory</option>
                </select>
              )}
          </label>
          <label>
            Show until
            <input type="date" value={form.ends_on} onChange={(e) => set({ ends_on: e.target.value })} />
            <span className="muted small">Optional. Left empty, it shows for 30 days.</span>
          </label>
        </div>
        <label className="check">
          <input type="checkbox" checked={form.send_email} onChange={(e) => set({ send_email: e.target.checked })} />
          Also send it by email (students who turned emails off are skipped)
        </label>
        <div>
          <button className="btn btn-primary" disabled={busy || !form.title.trim() || !form.message.trim()}>
            {busy ? 'Sending…' : 'Send announcement'}
          </button>
        </div>
      </form>
    </section>
  )
}

export default function Announcements() {
  const { user, isStaff } = useAuth()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [showEnded, setShowEnded] = useState(false)

  const load = useCallback(() => {
    api.get('/announcements', { params: showEnded ? { all: 1 } : {} })
      .then(({ data }) => setItems(data))
      .catch((err) => setError(errorMessage(err)))
      .finally(() => setLoading(false))
  }, [showEnded])
  useEffect(() => { load() }, [load])

  const posted = (item) => {
    setNotice(`Announcement sent to ${item.recipients} student${item.recipients === 1 ? '' : 's'}${item.emailed ? ' and emailed' : ''}.`)
    load()
  }
  const end = async (item) => {
    try {
      await api.delete(`/announcements/${item.id}`)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }
  const canEnd = (item) => isStaff && (user.role === 'admin' || item.sender_id === user.id)

  return (
    <>
      <PageHeader title="Announcements"
        subtitle={isStaff ? 'Send a message to all students, such as a closure or new equipment.' : 'News from the library and the laboratories.'} />
      {notice && <Alert kind="success" onClose={() => setNotice('')}>{notice}</Alert>}
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {isStaff && <NewAnnouncement user={user} onPosted={posted} />}
      {isStaff && (
        <label className="check" style={{ marginBottom: 12 }}>
          <input type="checkbox" checked={showEnded} onChange={(e) => setShowEnded(e.target.checked)} />
          Show ended announcements
        </label>
      )}
      {loading ? <Skeleton rows={3} card /> : items.length === 0
        ? <Empty>No announcements right now.</Empty>
        : <div className="stack">{items.map((item) => <AnnouncementCard key={item.id} item={item} onEnd={canEnd(item) ? end : null} />)}</div>}
    </>
  )
}
