import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { DAY_NAMES, loadHours } from '../hours'
import { AREA_LABELS, fmtDate } from '../format'
import { Alert, Modal, Skeleton } from './ui'

/** Weekly hours for one desk: open/closed per day with opening and closing times. */
function WeekEditor({ area, schedule, onSaved }) {
  const [week, setWeek] = useState(() => schedule.weekly.map((d) => ({
    weekday: d.weekday, closed: !!d.closed, opens: d.opens || '08:00', closes: d.closes || '18:00',
  })))
  const [msg, setMsg] = useState({ ok: '', err: '' })
  const [busy, setBusy] = useState(false)
  const set = (i, patch) => setWeek((w) => w.map((d, j) => (j === i ? { ...d, ...patch } : d)))

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api.put(`/hours/${area}`, { weekly: week })
      setMsg({ ok: `${AREA_LABELS[area]} opening hours saved. New bookings must fit them.`, err: '' })
      onSaved()
    } catch (err) { setMsg({ ok: '', err: errorMessage(err) }) } finally { setBusy(false) }
  }

  return (
    <form onSubmit={save} className="hours-form">
      <Alert kind="success" onClose={() => setMsg({ ...msg, ok: '' })}>{msg.ok}</Alert>
      <Alert onClose={() => setMsg({ ...msg, err: '' })}>{msg.err}</Alert>
      <div className="table-wrap"><table className="hours-table">
        <thead><tr><th>Day</th><th>Open</th><th>Opens</th><th>Closes</th></tr></thead>
        <tbody>
          {week.map((d, i) => (
            <tr key={d.weekday} className={d.closed ? 'is-closed' : ''}>
              <td><strong>{DAY_NAMES[d.weekday]}</strong></td>
              <td>
                <label className="switch-label">
                  <input type="checkbox" checked={!d.closed} onChange={(e) => set(i, { closed: !e.target.checked })}
                    aria-label={`${DAY_NAMES[d.weekday]} open`} />
                  {d.closed ? 'Closed' : 'Open'}
                </label>
              </td>
              <td><input type="time" step="900" value={d.opens} disabled={d.closed}
                onChange={(e) => set(i, { opens: e.target.value })} aria-label={`${DAY_NAMES[d.weekday]} opens`} /></td>
              <td><input type="time" step="900" value={d.closes} disabled={d.closed}
                onChange={(e) => set(i, { closes: e.target.value })} aria-label={`${DAY_NAMES[d.weekday]} closes`} /></td>
            </tr>
          ))}
        </tbody>
      </table></div>
      <p className="muted small">Bookings must start and end inside these hours. A loan of several days can run
        through closed days, but it must start and end while the desk is open. Existing bookings are not changed.</p>
      <button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Save opening hours'}</button>
    </form>
  )
}

/** Closed days (public holidays, exam weeks) for one desk, or both for an administrator. */
function Closures({ areas, closures, onChanged, isAdmin }) {
  const today = new Date().toISOString().slice(0, 10)
  const [form, setForm] = useState({ start_date: today, end_date: today, reason: '', area: areas[0] })
  const [msg, setMsg] = useState({ ok: '', err: '' })
  const [confirm, setConfirm] = useState(false)
  const [removing, setRemoving] = useState(null)

  const add = async () => {
    setConfirm(false)
    try {
      const { data } = await api.post('/closures', { ...form, area: form.area === 'both' ? null : form.area })
      const n = data.bookings_cancelled
      setMsg({ ok: `Closed ${fmtDate(form.start_date)}${form.end_date !== form.start_date ? ` to ${fmtDate(form.end_date)}` : ''}. `
        + (n ? `${n} booking${n === 1 ? ' was' : 's were'} cancelled and the students told.` : 'No bookings were affected.'), err: '' })
      setForm({ ...form, reason: '' })
      onChanged()
    } catch (err) { setMsg({ ok: '', err: errorMessage(err) }) }
  }
  const remove = async () => {
    try { await api.delete(`/closures/${removing.id}`); setRemoving(null); onChanged() } catch (err) { setMsg({ ok: '', err: errorMessage(err) }); setRemoving(null) }
  }

  return (
    <div className="closures">
      <h3>Closed days</h3>
      <p className="muted small">Public holidays, exam weeks or staff training. Bookings that start or end on these days are cancelled, and the students are told.</p>
      <Alert kind="success" onClose={() => setMsg({ ...msg, ok: '' })}>{msg.ok}</Alert>
      <Alert onClose={() => setMsg({ ...msg, err: '' })}>{msg.err}</Alert>
      <form className="closure-form" onSubmit={(e) => { e.preventDefault(); setConfirm(true) }}>
        <label>First day<input type="date" min={today} value={form.start_date} required
          onChange={(e) => setForm({ ...form, start_date: e.target.value, end_date: e.target.value > form.end_date ? e.target.value : form.end_date })} /></label>
        <label>Last day<input type="date" min={form.start_date} value={form.end_date} required
          onChange={(e) => setForm({ ...form, end_date: e.target.value })} /></label>
        {isAdmin && (
          <label>Desk<select value={form.area} onChange={(e) => setForm({ ...form, area: e.target.value })}>
            <option value="library">Library</option><option value="laboratory">Laboratory</option><option value="both">Both</option>
          </select></label>
        )}
        <label className="grow">Reason<input value={form.reason} maxLength={120} required placeholder="e.g. Public holiday"
          onChange={(e) => setForm({ ...form, reason: e.target.value })} /></label>
        <button className="btn btn-primary">Add closed days</button>
      </form>
      {closures.length === 0 ? <p className="muted">No closed days coming up.</p> : (
        <ul className="closure-list">
          {closures.map((c) => (
            <li key={c.id}>
              <span><strong>{fmtDate(c.start_date)}{c.end_date !== c.start_date ? ` – ${fmtDate(c.end_date)}` : ''}</strong>
                {' '}{c.reason}<span className="muted small"> · {c.area ? AREA_LABELS[c.area] : 'Library and laboratory'}</span></span>
              <button className="btn btn-small btn-ghost" onClick={() => setRemoving(c)}>Remove</button>
            </li>
          ))}
        </ul>
      )}
      {confirm && (
        <Modal title="Close the desk on these days?" onClose={() => setConfirm(false)}>
          <p>Students will not be able to book from {fmtDate(form.start_date)} to {fmtDate(form.end_date)} ({form.reason || 'no reason given'}).
            Bookings that start or end then will be cancelled, and the students will be told.</p>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setConfirm(false)} autoFocus>Go back</button>
            <button className="btn btn-danger" onClick={add}>Close these days</button>
          </div>
        </Modal>
      )}
      {removing && (
        <Modal title="Open these days again?" onClose={() => setRemoving(null)}>
          <p>Students will be able to book {fmtDate(removing.start_date)}{removing.end_date !== removing.start_date ? ` to ${fmtDate(removing.end_date)}` : ''} again. Cancelled bookings are not restored.</p>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setRemoving(null)}>Keep closed</button>
            <button className="btn btn-primary" onClick={remove}>Open again</button>
          </div>
        </Modal>
      )}
    </div>
  )
}

/** Opening hours tab: library staff edit the library, lab staff the laboratory, admins both. */
export default function OpeningHours({ user }) {
  const myArea = user.role === 'staff' ? user.department : null
  const areas = myArea ? [myArea] : ['library', 'laboratory']
  const [area, setArea] = useState(areas[0])
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const reload = () => loadHours(true).then((h) => (h ? setData(h) : setError('Could not load opening hours.')))
  useEffect(() => { reload() }, [])

  if (!data) return error ? <Alert>{error}</Alert> : <Skeleton rows={7} variant="table" cols={4} />
  const closures = [...new Map(areas.flatMap((a) => data[a].closures).map((c) => [c.id, c])).values()]
    .sort((a, b) => a.start_date.localeCompare(b.start_date))
  return (
    <div className="opening-hours">
      {areas.length > 1 && (
        <div className="segmented" role="tablist" aria-label="Desk">
          {areas.map((a) => <button key={a} className={area === a ? 'active' : ''} onClick={() => setArea(a)}>{AREA_LABELS[a]}</button>)}
        </div>
      )}
      <h3>{AREA_LABELS[area]} opening hours</h3>
      <WeekEditor key={area} area={area} schedule={data[area]} onSaved={reload} />
      <Closures areas={areas} closures={closures} onChanged={reload} isAdmin={!myArea} />
    </div>
  )
}
