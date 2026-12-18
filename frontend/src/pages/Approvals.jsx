import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Avatar, Empty, Modal, PageHeader, ScoreBadge, Skeleton } from '../components/ui'
import { bookingLength, fmtSlot, scopeNote } from '../format'

const MAX = 500 // same limit as the server (rules.FEEDBACK_MAX_CHARS)

// Ready-made sentences staff can tap to add to their feedback, then edit.
const SUGGESTIONS = {
  any: ['Please bring your student card.', 'Arrive 10 minutes early to collect it.', 'Please return it on time.'],
  library: ['Keep the room tidy and switch off the lights when you leave.', 'The room is reserved for a class at that time.'],
  laboratory: ['Wear a lab coat and follow the safety rules.', 'The equipment is being serviced at that time.'],
  reject: ['Please choose a shorter time slot.', 'Please book another time this week.'],
}

function FeedbackBox({ booking, value, onChange }) {
  const [more, setMore] = useState(false)
  const area = booking.resource_area === 'laboratory' ? 'laboratory' : 'library'
  const all = [...SUGGESTIONS[area], ...SUGGESTIONS.any, ...SUGGESTIONS.reject]
  const chips = more ? all : all.slice(0, 3)
  const add = (sentence) => {
    const next = value.trim() ? `${value.trim()} ${sentence}` : sentence
    onChange(next.slice(0, MAX))
  }
  const id = `feedback-${booking.id}`
  return (
    <div className="feedback-box">
      <label htmlFor={id}>Feedback to {booking.user.full_name} <span className="muted">(optional)</span></label>
      <textarea id={id} rows={3} maxLength={MAX} value={value} onChange={(e) => onChange(e.target.value)}
        placeholder="Sent with your decision and shown in the student's notifications." />
      <div className="feedback-tools">
        <div className="chips" aria-label="Suggestions">
          {chips.map((c) => (
            <button type="button" key={c} className="chip" onClick={() => add(c)}>{c}</button>
          ))}
          <button type="button" className="chip chip-more" onClick={() => setMore(!more)} aria-expanded={more}>
            {more ? 'Fewer' : `More (${all.length - 3})`}
          </button>
        </div>
        <span className={`counter ${value.length > MAX - 50 ? 'near' : ''}`}>{value.length}/{MAX}</span>
      </div>
    </div>
  )
}

export default function Approvals() {
  const { user } = useAuth()
  const [items, setItems] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(true)
  const [notes, setNotes] = useState({})
  const [busy, setBusy] = useState(null)
  const [confirmReject, setConfirmReject] = useState(null) // booking rejected with no feedback yet

  const load = () => api.get('/bookings/pending')
    .then(({ data }) => setItems(data))
    .catch((err) => setError(errorMessage(err)))
    .finally(() => setLoading(false))

  useEffect(() => { load() }, [])

  const send = async (booking, approve) => {
    const note = (notes[booking.id] || '').trim()
    setBusy(booking.id)
    try {
      await api.post(`/bookings/${booking.id}/decide`, { approve, note })
      setNotice(`${approve ? 'Approved' : 'Rejected'}: ${booking.resource_name} for ${booking.user.full_name}.`
        + (note ? ' Your feedback was sent to their notifications.' : ' They have been notified.'))
      setNotes((n) => { const { [booking.id]: _, ...rest } = n; return rest })
      load()
    } catch (err) { setError(errorMessage(err)); load() } finally { setBusy(null) }
  }

  const decide = (booking, approve) => {
    // Students should know why a request was turned down, so ask before rejecting without feedback.
    if (!approve && !(notes[booking.id] || '').trim()) return setConfirmReject(booking)
    send(booking, approve)
  }

  return (
    <>
      <PageHeader title="Approvals" subtitle={`${scopeNote(user)}. Approve or reject requests, and send the student feedback with your decision.`} />
      <Alert kind="success" onClose={() => setNotice('')}>{notice}</Alert>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {loading ? <Skeleton rows={4} /> : items.length === 0 ? (
        <Empty>No {user.role === 'staff' && user.department ? `${user.department} ` : ''}requests are waiting. You get a notification when a new one comes in.</Empty>
      ) : (
        <div className="stack stagger">
          {items.map((b, i) => (
            <div className="panel approval" key={b.id} style={{ '--i': i }}>
              <div className="approval-main">
                <span className={`area-tag area-${b.resource_area}`}>{b.resource_area === 'laboratory' ? 'Laboratory' : 'Library'}</span>
                <h3>{b.resource_name}</h3>
                <p>{fmtSlot(b.start_time, b.end_time)} <span className="length-tag">{bookingLength(b.start_time, b.end_time)}</span></p>
                <div className="person muted small">
                  <Avatar user={b.user} size={28} />
                  <span>{b.user.full_name}, {b.user.reg_number || 'no reg. number'}, score <ScoreBadge score={b.user.reliability_score} /></span>
                </div>
                {b.purpose && <p className="small">Purpose: {b.purpose}</p>}
              </div>
              <div className="approval-actions">
                <FeedbackBox booking={b} value={notes[b.id] || ''}
                  onChange={(v) => setNotes({ ...notes, [b.id]: v })} />
                <div className="row">
                  <button className="btn btn-ghost" disabled={busy === b.id} onClick={() => decide(b, false)}>Reject</button>
                  <button className="btn btn-primary" disabled={busy === b.id} onClick={() => decide(b, true)}>
                    {(notes[b.id] || '').trim() ? 'Approve and send' : 'Approve'}
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
      {confirmReject && (
        <Modal title="Reject without feedback?" onClose={() => setConfirmReject(null)}>
          <p>{confirmReject.user.full_name} will only see that the request for {confirmReject.resource_name} was rejected.
            A short reason helps them book something that works.</p>
          <div className="modal-actions">
            <button className="btn btn-ghost" autoFocus onClick={() => setConfirmReject(null)}>Add feedback</button>
            <button className="btn btn-danger" onClick={() => { const b = confirmReject; setConfirmReject(null); send(b, false) }}>Reject anyway</button>
          </div>
        </Modal>
      )}
      <p className="muted small signed-as">Feedback is sent as {user.full_name}.</p>
    </>
  )
}
