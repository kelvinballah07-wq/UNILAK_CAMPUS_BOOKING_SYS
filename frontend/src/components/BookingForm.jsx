import { useEffect, useMemo, useState } from 'react'
import api from '../api'
import { fmtDateTime, fmtDuration, fmtSlot } from '../format'
import { hoursProblem } from '../hours'
import { Modal } from './ui'

const HOUR = 3600000
const MAX_ADVANCE_DAYS = 14 // same as rules.MAX_ADVANCE_DAYS on the server
const BLOCKING = ['pending', 'approved', 'checked_out', 'booked'] // statuses that hold a slot

const pad = (n) => String(n).padStart(2, '0')
const toDateInput = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const toTimeInput = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`

/** Which units a resource can be booked in: equipment allowed a day or more can also be booked in days. */
export function unitsFor(resource) {
  return resource.is_equipment && resource.max_hours >= 24 ? ['hours', 'days'] : ['hours']
}

/** The form values for a time picked on the calendar (or the next full hour). */
export function draftFrom(resource, start, end, allDay) {
  const units = unitsFor(resource)
  let s = start
  if (!s) {
    s = new Date(Date.now() + HOUR)
    s.setMinutes(0, 0, 0)
  }
  if (allDay) {
    // A day picked in month view: start at 09:00 and, for equipment, offer whole days
    const days = Math.max(1, Math.round((end - start) / (24 * HOUR)))
    s = new Date(start)
    s.setHours(9, 0, 0, 0)
    if (units.includes('days')) return { date: toDateInput(s), time: '09:00', amount: days, unit: 'days' }
    return { date: toDateInput(s), time: '09:00', amount: 1, unit: 'hours' }
  }
  const hours = end ? (end - start) / HOUR : 1
  const amount = Number.isInteger(hours) && hours >= 1 ? hours : 1
  return { date: toDateInput(s), time: toTimeInput(s), amount, unit: 'hours' }
}

/**
 * The booking form: when to start and how long, in hours or (for equipment) days.
 * It works out the end time, checks the calendar for clashes as the student types,
 * and only then lets them book.
 */
export default function BookingForm({ resource, initial, busy, onCancel, onSubmit, schedule }) {
  const units = unitsFor(resource)
  const [form, setForm] = useState(initial)
  const [purpose, setPurpose] = useState('')
  const [clash, setClash] = useState(null) // null = not checked yet, false = free, {..} = the clashing booking
  const set = (patch) => setForm((f) => ({ ...f, ...patch }))

  const maxFor = (unit) => (unit === 'days' ? Math.floor(resource.max_hours / 24) : resource.max_hours)
  const amount = Number(form.amount)
  const start = useMemo(() => new Date(`${form.date}T${form.time || '00:00'}`), [form.date, form.time])
  const end = useMemo(() => new Date(start.getTime() + amount * (form.unit === 'days' ? 24 : 1) * HOUR),
    [start, amount, form.unit])

  // Problems the student can fix before asking the server
  const problem = (() => {
    if (!form.date || !form.time || Number.isNaN(start.getTime())) return 'Choose a start date and time.'
    if (!Number.isInteger(amount) || amount < 1) return `Enter a whole number of ${form.unit}.`
    if (amount > maxFor(form.unit)) {
      return `${resource.name} can be booked for at most ${fmtDuration(resource.max_hours)}.`
    }
    if (start < new Date(Date.now() - 60000)) return 'The start time has already passed.'
    if (start > new Date(Date.now() + MAX_ADVANCE_DAYS * 24 * HOUR)) {
      return `Bookings can start at most ${MAX_ADVANCE_DAYS} days ahead.`
    }
    return hoursProblem(schedule, resource.area, start, end)
  })()

  // Waiting list: offered when the chosen time is taken
  const [waiting, setWaiting] = useState('') // '', 'joining', 'joined' or an error message
  useEffect(() => { setWaiting('') }, [start, end])
  const joinWaitlist = async () => {
    setWaiting('joining')
    try {
      await api.post('/waitlist', { resource_id: resource.id, start_time: start.toISOString(), end_time: end.toISOString() })
      setWaiting('joined')
    } catch (err) {
      setWaiting(err?.response?.data?.error || 'Could not join the waiting list. Try again.')
    }
  }

  // Check the calendar for anything overlapping the chosen period
  useEffect(() => {
    if (problem) { setClash(null); return undefined }
    setClash(null)
    const timer = setTimeout(() => {
      api.get(`/resources/${resource.id}/bookings`, { params: { start: start.toISOString(), end: end.toISOString() } })
        .then(({ data }) => {
          const hit = data.find((b) => BLOCKING.includes(b.status)
            && new Date(b.start_time) < end && new Date(b.end_time) > start)
          setClash(hit || false)
        })
        .catch(() => setClash(false)) // the server checks again when booking
    }, 250)
    return () => clearTimeout(timer)
  }, [problem, start, end, resource.id])

  const changeUnit = (unit) => {
    // Keep the same length where it makes sense: 48 hours <-> 2 days
    let next = amount
    if (unit === 'days' && form.unit === 'hours') next = Math.max(1, Math.round(amount / 24))
    if (unit === 'hours' && form.unit === 'days') next = Math.min(resource.max_hours, amount * 24)
    set({ unit, amount: next })
  }

  const submit = (e) => {
    e.preventDefault()
    if (problem || clash) return
    onSubmit({ start, end, purpose })
  }

  const quick = form.unit === 'days' ? [1, 2, 3, 5, 7] : [1, 2, 3, 4, 8]
  const returnWord = resource.is_equipment ? 'Return by' : 'Ends'

  return (
    <Modal title={`Book ${resource.name}`} onClose={onCancel} className="booking-modal">
      <form onSubmit={submit} className="booking-form">
        <fieldset>
          <legend>When do you need it?</legend>
          <div className="row-2">
            <label>Date<input type="date" value={form.date} min={toDateInput(new Date())}
              onChange={(e) => set({ date: e.target.value })} required /></label>
            <label>Start time<input type="time" step="900" value={form.time}
              onChange={(e) => set({ time: e.target.value })} required /></label>
          </div>
        </fieldset>

        <fieldset>
          <legend>For how long?</legend>
          <div className="duration">
            <input type="number" min="1" max={maxFor(form.unit)} step="1" inputMode="numeric"
              aria-label={`Number of ${form.unit}`} value={form.amount}
              onChange={(e) => set({ amount: e.target.value })} required />
            {units.length > 1 ? (
              <div className="segmented" role="radiogroup" aria-label="Unit">
                {units.map((u) => (
                  <button type="button" key={u} role="radio" aria-checked={form.unit === u}
                    className={form.unit === u ? 'active' : ''} onClick={() => changeUnit(u)}>
                    {u === 'hours' ? 'Hours' : 'Days'}
                  </button>
                ))}
              </div>
            ) : <span className="unit-label">hours</span>}
          </div>
          <div className="quick-picks" aria-label="Quick picks">
            {quick.filter((n) => n <= maxFor(form.unit)).map((n) => (
              <button type="button" key={n} className={`chip ${amount === n ? 'chip-on' : ''}`}
                onClick={() => set({ amount: n })}>
                {n} {form.unit === 'days' ? (n === 1 ? 'day' : 'days') : (n === 1 ? 'hour' : 'hours')}
              </button>
            ))}
          </div>
          <p className="muted small">Up to {fmtDuration(resource.max_hours)} for this {resource.is_equipment ? 'item' : 'resource'}.</p>
        </fieldset>

        <div className={`period ${problem || clash ? 'period-bad' : clash === false ? 'period-ok' : ''}`} aria-live="polite">
          {problem ? <span>{problem}</span> : (
            <>
              <div className="period-times">
                <span><small>Start</small>{fmtDateTime(start)}</span>
                <span className="period-arrow" aria-hidden="true">→</span>
                <span><small>{returnWord}</small>{fmtDateTime(end)}</span>
              </div>
              <p>
                {clash === null && 'Checking the calendar…'}
                {clash === false && `Available for all ${fmtDuration(amount * (form.unit === 'days' ? 24 : 1))}.`}
                {clash && `Already booked ${fmtSlot(clash.start_time, clash.end_time)}. Choose another time, or join the waiting list.`}
              </p>
              {clash && (
                waiting === 'joined' ? (
                  <p className="waitlist-joined">You are on the waiting list. If this time becomes free you will get a notification and an email.</p>
                ) : (
                  <div className="waitlist-offer">
                    <button type="button" className="btn btn-small btn-ghost" onClick={joinWaitlist} disabled={waiting === 'joining'}>
                      {waiting === 'joining' ? 'Joining…' : 'Notify me if it becomes free'}
                    </button>
                    {waiting && waiting !== 'joining' && <span className="small">{waiting}</span>}
                  </div>
                )
              )}
            </>
          )}
        </div>

        <label>Purpose (optional)
          <input value={purpose} maxLength={255} onChange={(e) => setPurpose(e.target.value)}
            placeholder={resource.is_equipment ? 'e.g. Final-year project experiments' : 'e.g. Group project meeting'} />
        </label>
        {resource.requires_approval && <p className="muted small">This booking will wait for staff approval.</p>}
        {resource.is_equipment && form.unit === 'days' && (
          <p className="muted small">Collect it at the desk from 15 minutes before the start. Late returns lose reliability points.</p>
        )}
        <div className="modal-actions">
          <button type="button" className="btn btn-ghost" onClick={onCancel}>Back</button>
          <button className="btn btn-primary" disabled={busy || !!problem || clash !== false}>
            {busy ? 'Booking…' : resource.requires_approval ? 'Send request' : 'Book'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
