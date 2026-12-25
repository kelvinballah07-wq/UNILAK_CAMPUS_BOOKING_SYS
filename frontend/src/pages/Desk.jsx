import { Html5Qrcode } from 'html5-qrcode'
import { useCallback, useEffect, useRef, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Avatar, Empty, Modal, PageHeader, ScoreBadge, Skeleton } from '../components/ui'
import { fmtSlot, fmtTime, minutesText, scopeNote } from '../format'

/** Stop a scanner and release the camera, whatever state it is in. */
async function stopScanner(scanner) {
  try { if (scanner.isScanning) await scanner.stop() } catch { /* already stopped */ }
  try { scanner.clear() } catch { /* nothing to clear */ }
}

/** A message that says why the camera could not open, and what to do about it. */
function cameraMessage(err) {
  const name = err?.name || ''
  const text = String(err?.message || err || '')
  if (!window.isSecureContext) {
    return 'The camera only works on https:// or localhost addresses. Type the code under the QR instead.'
  }
  if (name === 'NotAllowedError' || /permission|denied/i.test(text)) {
    return 'Camera permission is blocked. Click the camera icon in the address bar, choose Allow, then try again.'
  }
  if (name === 'NotReadableError' || /could not start|in use|NotReadable/i.test(text)) {
    return 'Another program or browser tab is using the camera (for example Zoom, Teams or the Camera app). Close it, then try again.'
  }
  if (name === 'NotFoundError' || name === 'OverconstrainedError' || /not found|no camera|Requested device/i.test(text)) {
    return 'No camera was found. Connect one, or type the code under the QR instead.'
  }
  return 'Could not open the camera. Reload the page and try again, or type the code under the QR instead.'
}

const CONDITIONS = [
  { id: 'ok', label: 'Good condition', hint: 'Everything is there and works' },
  { id: 'damaged', label: 'Damaged', hint: 'Broken, cracked or not working' },
  { id: 'missing_parts', label: 'Missing parts', hint: 'Cables, lenses or pieces missing' },
]

/** Check-in step: staff look at the item and record its condition before it goes back on the shelf. */
function ReturnForm({ booking, onCancel, onConfirm }) {
  const [condition, setCondition] = useState('ok')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const needsNote = condition !== 'ok'
  const late = new Date(booking.end_time) < new Date()
  const submit = async (e) => {
    e.preventDefault()
    if (needsNote && !note.trim()) return
    setBusy(true)
    await onConfirm(condition, note.trim())
    setBusy(false)
  }
  return (
    <Modal title={`Return ${booking.resource_name}`} onClose={onCancel}>
      <form onSubmit={submit} className="return-form">
        <div className="person">
          <Avatar user={booking.user} size={44} />
          <div><strong>{booking.user?.full_name}</strong>
            <div className={`small ${late ? 'text-bad' : 'muted'}`}>Due {fmtSlot(booking.start_time, booking.end_time).split(' – ')[1]}{late ? ' (late)' : ''}</div></div>
        </div>
        <fieldset className="conditions">
          <legend>What condition is it in?</legend>
          {CONDITIONS.map((c) => (
            <label key={c.id} className={`condition condition-${c.id} ${condition === c.id ? 'selected' : ''}`}>
              <input type="radio" name="condition" value={c.id} checked={condition === c.id} onChange={() => setCondition(c.id)} />
              <span><strong>{c.label}</strong><span className="muted small">{c.hint}</span></span>
            </label>
          ))}
        </fieldset>
        {needsNote && (
          <label>What is wrong?
            <textarea rows={3} maxLength={500} required autoFocus value={note} onChange={(e) => setNote(e.target.value)}
              placeholder={condition === 'damaged' ? 'e.g. Cracked eyepiece lens' : 'e.g. USB cable and two sensors missing'} />
            <span className="hint">The item will be taken out of service for repair, and the student will see this note.</span>
          </label>
        )}
        <div className="modal-actions">
          <button type="button" className="btn btn-ghost" onClick={onCancel}>Cancel</button>
          <button className={`btn ${needsNote ? 'btn-danger' : 'btn-primary'}`} disabled={busy || (needsNote && !note.trim())}>
            {busy ? 'Checking in…' : needsNote ? 'Check in and flag for repair' : 'Check in'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

export default function Desk() {
  const { user } = useAuth()
  const [code, setCode] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [lists, setLists] = useState({ out: [], to_collect: [] })
  const [listsLoaded, setListsLoaded] = useState(false)
  const [camera, setCamera] = useState(false)
  const lastScan = useRef({ code: '', at: 0 })

  const loadLists = () => api.get('/bookings/out').then(({ data }) => setLists(data)).catch(() => {}).finally(() => setListsLoaded(true))
  useEffect(() => { loadLists() }, [])

  // A return waits here while staff record the item's condition
  const [returning, setReturning] = useState(null) // { code, booking }
  const returningRef = useRef(null)
  returningRef.current = returning

  const finish = async (body) => {
    try {
      const { data } = await api.post('/scan', body)
      setResult(data)
      setCode('')
      setReturning(null)
      loadLists()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const submit = useCallback(async (value) => {
    const clean = value.trim().toUpperCase()
    if (!clean || returningRef.current) return // ignore the camera while the return form is open
    // The camera reads the same code many times a second; handle it once.
    const now = Date.now()
    if (clean === lastScan.current.code && now - lastScan.current.at < 4000) return
    lastScan.current = { code: clean, at: now }
    setError('')
    setResult(null)
    try {
      // Find out first whether this is a collection or a return
      const { data } = await api.get('/scan/lookup', { params: { code: clean } })
      if (data.action === 'check_in') setReturning({ code: clean, booking: data.booking })
      else await finish({ code: clean })
    } catch (err) {
      setError(errorMessage(err))
    }
  }, [])

  // Camera sessions run one after another: a new one starts only once the previous one has
  // fully stopped. Without this, React's double start in development (and leaving the page
  // while the camera is still opening) left a camera running that nothing could stop.
  const cameraQueue = useRef(Promise.resolve())

  useEffect(() => {
    if (!camera) return undefined
    let cancelled = false
    let scanner = null
    cameraQueue.current = cameraQueue.current.then(async () => {
      if (cancelled) return
      scanner = new Html5Qrcode('qr-reader', { verbose: false })
      try {
        await scanner.start({ facingMode: 'environment' }, { fps: 8, qrbox: 220 },
          (text) => submit(text), () => {})
      } catch (err) {
        await stopScanner(scanner)
        scanner = null
        if (!cancelled) { setError(cameraMessage(err)); setCamera(false) }
        return
      }
      if (cancelled) { await stopScanner(scanner); scanner = null }
    })
    return () => {
      cancelled = true
      cameraQueue.current = cameraQueue.current.then(async () => {
        if (scanner) { await stopScanner(scanner); scanner = null }
      })
    }
  }, [camera, submit])

  // Turn the camera off when the tab is hidden, so it is never left running in the background.
  useEffect(() => {
    const hide = () => { if (document.hidden) setCamera(false) }
    document.addEventListener('visibilitychange', hide)
    return () => document.removeEventListener('visibilitychange', hide)
  }, [])

  const now = new Date()

  return (
    <>
      <PageHeader title={user.role === 'staff' && user.department === 'laboratory' ? 'Laboratory desk' : user.role === 'staff' && user.department === 'library' ? 'Library desk' : 'Service desk'}
        subtitle={`${scopeNote(user)}. Scan an item's QR code when a student collects it and again when it comes back.`} />
      <div className="desk">
        <section className="panel">
          <h2>Scan</h2>
          <div className="row">
            <button className={`btn ${camera ? 'btn-ghost' : 'btn-primary'}`} onClick={() => setCamera(!camera)}>
              {camera ? 'Stop camera' : 'Scan with camera'}
            </button>
          </div>
          <div id="qr-reader" className={camera ? 'qr-reader on' : 'qr-reader'} />
          <form className="row" onSubmit={(e) => { e.preventDefault(); lastScan.current.code = ''; submit(code) }}>
            <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="Or type the code, e.g. RES-1A2B3C4D"
              aria-label="Resource code" />
            <button className="btn btn-primary">Submit</button>
          </form>
          <Alert onClose={() => setError('')}>{error}</Alert>
          {result && (
            <div className={`scan-result ${result.action}`}>
              <div className="scan-result-body">
                <strong>{result.action === 'checked_out' ? 'Checked out' : 'Checked in'}</strong>
                <p>{result.message}</p>
                {result.action === 'checked_out' && result.booking?.user && (
                  <p className="small muted">Check that the photo matches the student at the desk.</p>
                )}
              </div>
              {result.booking?.user && <Avatar user={result.booking.user} size={64} className="scan-photo" />}
            </div>
          )}
        </section>

        <section className="panel">
          <h2>Items out{listsLoaded && ` (${lists.out.length})`}</h2>
          {!listsLoaded ? <Skeleton rows={3} /> : lists.out.length === 0 ? <Empty>Nothing is checked out.</Empty> : (
            <ul className="desk-list">
              {lists.out.map((b) => {
                const late = new Date(b.end_time) < now
                return (
                  <li key={b.id} className={late ? 'late' : ''}>
                    <div className="person"><Avatar user={b.user} size={28} /><span><strong>{b.resource_name}</strong> with {b.user.full_name} <ScoreBadge score={b.user.reliability_score} /></span></div>
                    <div className="small">
                      Due {fmtTime(b.end_time)}
                      {late && <>, <span className="text-bad">overdue by {minutesText(Math.floor((now - new Date(b.end_time)) / 60000))}</span></>}
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
          <h2>To collect today</h2>
          {!listsLoaded ? <Skeleton rows={2} /> : lists.to_collect.length === 0 ? <Empty>No equipment collections booked for today.</Empty> : (
            <ul className="desk-list">
              {lists.to_collect.map((b) => (
                <li key={b.id}>
                  <div className="person"><Avatar user={b.user} size={28} /><span><strong>{b.resource_name}</strong> for {b.user.full_name}</span></div>
                  <div className="small muted">{fmtSlot(b.start_time, b.end_time)}</div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      {returning && (
        <ReturnForm booking={returning.booking} onCancel={() => { setReturning(null); lastScan.current.code = '' }}
          onConfirm={(condition, note) => finish({ code: returning.code, condition, note })} />
      )}
    </>
  )
}
