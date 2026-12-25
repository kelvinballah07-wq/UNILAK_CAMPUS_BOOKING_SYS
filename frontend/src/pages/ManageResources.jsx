import { QRCodeSVG } from 'qrcode.react'
import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import OpeningHours from '../components/OpeningHours'
import { Alert, Empty, Modal, PageHeader, Skeleton, StatusBadge } from '../components/ui'
import { AREA_LABELS, fmtDate, fmtDateTime, minutesText, scopeNote, TYPE_LABELS } from '../format'

const BLANK = {
  name: '', area: 'library', resource_type: 'room', location: '', description: '',
  is_equipment: false, requires_approval: false, max_hours: 4,
  max_uses_before_service: 50, service_interval_days: 90,
}

/** Longest booking: rooms and computers in hours (up to 24); equipment in hours or days (up to 14 days). */
function LongestBooking({ editing, setEditing }) {
  const hours = Number(editing.max_hours) || 1
  const canDays = !!editing.is_equipment
  const [unit, setUnit] = useState(canDays && hours >= 24 && hours % 24 === 0 ? 'days' : 'hours')
  const shownUnit = canDays ? unit : 'hours'
  const value = shownUnit === 'days' ? Math.max(1, Math.round(hours / 24)) : hours
  const max = shownUnit === 'days' ? 14 : canDays ? 336 : 24
  const change = (n, u = shownUnit) => setEditing({ ...editing, max_hours: (Number(n) || 0) * (u === 'days' ? 24 : 1) })
  return (
    <label>Longest booking
      <span className="duration">
        <input type="number" min="1" max={max} value={value} onChange={(e) => change(e.target.value)} />
        {canDays ? (
          <span className="segmented" role="radiogroup" aria-label="Unit">
            {['hours', 'days'].map((u) => (
              <button type="button" key={u} role="radio" aria-checked={shownUnit === u}
                className={shownUnit === u ? 'active' : ''}
                onClick={() => { setUnit(u); change(u === 'days' ? Math.max(1, Math.round(hours / 24)) : hours, u) }}>
                {u === 'hours' ? 'Hours' : 'Days'}
              </button>
            ))}
          </span>
        ) : <span className="unit-label">hours</span>}
      </span>
      <span className="hint">{canDays ? 'Students choose how long, up to this, in hours or days.' : 'Rooms and computers are booked by the hour.'}</span>
    </label>
  )
}

const REASONS = { usage_count: 'Use count reached', time_interval: 'Service interval passed', manual: 'Flagged by staff', damage: 'Returned damaged' }

export default function ManageResources() {
  const { user } = useAuth()
  const myArea = user.role === 'staff' ? user.department : null // null: both areas
  const [tab, setTab] = useState('resources')
  const [resources, setResources] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [records, setRecords] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [editing, setEditing] = useState(null)
  const [qr, setQr] = useState(null)
  const [flagging, setFlagging] = useState(null)   // {resource, mode: 'flag'|'clear'}
  const [note, setNote] = useState('')

  const load = () => Promise.all([api.get('/resources', { params: { all: 1, ...(myArea ? { area: myArea } : {}) } }),
    api.get('/resources/maintenance')])
    .then(([r, m]) => { setResources(r.data); setRecords(m.data) })
    .catch((err) => setError(errorMessage(err)))
    .finally(() => setLoaded(true))
  useEffect(() => { load() }, [])

  const save = async (e) => {
    e.preventDefault()
    try {
      if (editing.id) await api.put(`/resources/${editing.id}`, editing)
      else await api.post('/resources', editing)
      setNotice(`Saved ${editing.name}.`)
      setEditing(null)
      load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const changeFlag = async () => {
    const { resource, mode } = flagging
    try {
      await api.post(`/resources/${resource.id}/${mode === 'flag' ? 'flag' : 'clear-flag'}`, { notes: note })
      setNotice(mode === 'flag' ? `${resource.name} is out of service.` : `${resource.name} is back in service.`)
      setFlagging(null)
      setNote('')
      load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const field = (name) => ({
    value: editing[name] ?? '',
    onChange: (e) => setEditing({ ...editing, [name]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }),
  })

  const flagged = resources.filter((r) => r.status === 'flagged')

  return (
    <>
      <PageHeader title="Manage resources" subtitle={`${scopeNote(user)}. Add items, print QR labels and handle maintenance.`}>
        <button className="btn btn-primary" onClick={() => setEditing({ ...BLANK, area: myArea || BLANK.area })}>Add resource</button>
      </PageHeader>
      <Alert kind="success" onClose={() => setNotice('')}>{notice}</Alert>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {flagged.length > 0 && (
        <Alert kind="warn">{flagged.length} item{flagged.length > 1 ? 's are' : ' is'} flagged for maintenance: {flagged.map((r) => r.name).join(', ')}.</Alert>
      )}
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === 'resources'} className={tab === 'resources' ? 'active' : ''} onClick={() => setTab('resources')}>Resources</button>
        <button role="tab" aria-selected={tab === 'maintenance'} className={tab === 'maintenance' ? 'active' : ''} onClick={() => setTab('maintenance')}>Maintenance history</button>
        <button role="tab" aria-selected={tab === 'hours'} className={tab === 'hours' ? 'active' : ''} onClick={() => setTab('hours')}>Opening hours</button>
      </div>

      {tab !== 'hours' && !loaded ? <Skeleton rows={6} variant="table" cols={6} /> : tab === 'resources' ? (
        <div className="table-wrap"><table>
          <thead><tr><th>Name</th><th>Area</th><th>Type</th><th>Status</th><th>Uses since service (X)</th><th>Last service (Y days)</th><th /></tr></thead>
          <tbody>
            {resources.map((r) => (
              <tr key={r.id}>
                <td><strong>{r.name}</strong><div className="muted small">{r.location}</div></td>
                <td>{AREA_LABELS[r.area]}</td>
                <td>{TYPE_LABELS[r.resource_type]}{r.requires_approval && <div className="muted small nowrap">needs approval</div>}</td>
                <td><StatusBadge status={r.status} /></td>
                <td>{r.is_equipment ? (
                  <div className="meter-cell">
                    <div className="meter"><span style={{ width: `${Math.min(100, 100 * r.uses_since_service / r.max_uses_before_service)}%` }} /></div>
                    {r.uses_since_service} / {r.max_uses_before_service}
                  </div>) : <span className="muted">—</span>}</td>
                <td>{r.is_equipment ? <>{fmtDate(r.last_service_at)}<div className="muted small">every {r.service_interval_days} days</div></> : <span className="muted">—</span>}</td>
                <td className="actions">
                  <button className="btn btn-small btn-ghost" onClick={() => setEditing({ ...r })}>Edit</button>
                  <button className="btn btn-small btn-ghost" onClick={() => setQr(r)}>QR</button>
                  {r.is_equipment && r.status === 'available' &&
                    <button className="btn btn-small btn-ghost" onClick={() => setFlagging({ resource: r, mode: 'flag' })}>Flag</button>}
                  {r.status === 'flagged' &&
                    <button className="btn btn-small btn-primary" onClick={() => setFlagging({ resource: r, mode: 'clear' })}>Clear flag</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      ) : tab === 'hours' ? (
        <section className="panel"><OpeningHours user={user} /></section>
      ) : records.length === 0 ? <Empty>No maintenance records yet.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr><th>Item</th><th>Reason</th><th>Flagged</th><th>Cleared</th><th>Downtime</th><th>Notes</th></tr></thead>
          <tbody>
            {records.map((m) => (
              <tr key={m.id}>
                <td>{m.resource_name}</td>
                <td>{REASONS[m.reason]}{m.reason === 'usage_count' && <span className="muted small"> ({m.uses_at_flag} uses)</span>}</td>
                <td>{fmtDateTime(m.flagged_at)}</td>
                <td>{m.cleared_at ? <>{fmtDateTime(m.cleared_at)}<div className="muted small">{m.cleared_by}</div></> : <StatusBadge status="flagged" />}</td>
                <td>{m.downtime_minutes != null ? minutesText(m.downtime_minutes)
                  : <span className="muted">{minutesText(Math.floor((Date.now() - new Date(m.flagged_at)) / 60000))} so far</span>}</td>
                <td className="small pre-line">{m.notes}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}

      {editing && (
        <Modal title={editing.id ? `Edit ${editing.name}` : 'Add resource'} onClose={() => setEditing(null)} wide>
          <form onSubmit={save} className="form-grid">
            <label className="span-2">Name<input required {...field('name')} /></label>
            <label>Area<select {...field('area')} disabled={!!myArea} title={myArea ? 'You manage this area only' : undefined}>{Object.entries(AREA_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
            <label>Type<select {...field('resource_type')}>{Object.entries(TYPE_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
            <label className="span-2">Location<input {...field('location')} /></label>
            <label className="span-2">Description<textarea rows={2} {...field('description')} /></label>
            <LongestBooking editing={editing} setEditing={setEditing} />
            {editing.id && editing.status !== 'flagged' && (
              <label>Status<select {...field('status')}><option value="available">Available</option><option value="retired">Retired</option></select></label>
            )}
            <label className="check span-2"><input type="checkbox" checked={!!editing.requires_approval} onChange={field('requires_approval').onChange} /> Bookings need staff approval</label>
            <label className="check span-2"><input type="checkbox" checked={!!editing.is_equipment} onChange={field('is_equipment').onChange} /> Equipment that is collected and returned by QR scan</label>
            {editing.is_equipment && <>
              <label>Uses before service (X)<input type="number" min="1" {...field('max_uses_before_service')} /></label>
              <label>Days between services (Y)<input type="number" min="1" {...field('service_interval_days')} /></label>
            </>}
            <div className="modal-actions span-2">
              <button type="button" className="btn btn-ghost" onClick={() => setEditing(null)}>Cancel</button>
              <button className="btn btn-primary">Save</button>
            </div>
          </form>
        </Modal>
      )}

      {qr && (
        <Modal title={`QR code: ${qr.name}`} onClose={() => setQr(null)}>
          <div className="qr-print" id="qr-print">
            <QRCodeSVG value={qr.qr_token} size={220} marginSize={2} />
            <strong>{qr.name}</strong>
            <code>{qr.qr_token}</code>
            <span className="small">Scan at the service desk to collect or return</span>
          </div>
          <div className="modal-actions">
            <button className="btn btn-primary" onClick={() => {
              const root = document.documentElement
              root.classList.add('print-qr')
              const done = () => { root.classList.remove('print-qr'); window.removeEventListener('afterprint', done) }
              window.addEventListener('afterprint', done)
              window.print()
            }}>Print label</button>
          </div>
        </Modal>
      )}

      {flagging && (
        <Modal title={flagging.mode === 'flag' ? `Flag ${flagging.resource.name}` : `Clear flag on ${flagging.resource.name}`}
          onClose={() => setFlagging(null)}>
          <p className="small">
            {flagging.mode === 'flag'
              ? 'The item will be taken out of service. Future bookings are cancelled and the students notified.'
              : 'Confirm that the item has been serviced. Its use count is reset and it can be booked again.'}
          </p>
          <label>Notes<textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)}
            placeholder={flagging.mode === 'flag' ? 'What is wrong?' : 'What was done?'} /></label>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setFlagging(null)}>Cancel</button>
            <button className={`btn ${flagging.mode === 'flag' ? 'btn-danger' : 'btn-primary'}`} onClick={changeFlag}>
              {flagging.mode === 'flag' ? 'Take out of service' : 'Return to service'}
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
