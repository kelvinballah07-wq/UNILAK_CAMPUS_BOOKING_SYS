import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { Alert, PageHeader } from '../components/ui'

const MIN_MARK = 14
const MAX_MB = 20
const thisYear = new Date().getFullYear()
const YEARS = Array.from({ length: thisYear - 1999 }, (_, i) => thisYear - i)

/** Library staff add a past student's thesis with its PDF. */
export default function AddThesis() {
  const navigate = useNavigate()
  const [departments, setDepartments] = useState([])
  const [form, setForm] = useState({
    title: '', author_name: '', supervisor: '', department: '', year: String(thisYear),
    abstract: '', keywords: '', final_mark: '', allow_download: false, consent: false,
  })
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const set = (patch) => setForm((f) => ({ ...f, ...patch }))

  useEffect(() => {
    api.get('/theses').then(({ data }) => {
      if (!data.can_manage) navigate('/theses', { replace: true })
      setDepartments(data.departments)
      set({ department: data.departments[0] })
    }).catch((err) => setError(errorMessage(err)))
  }, [navigate])

  const mark = form.final_mark === '' ? null : Number(String(form.final_mark).replace(',', '.'))
  const markOk = mark !== null && !Number.isNaN(mark) && mark >= MIN_MARK && mark <= 20
  const markNote = mark === null ? null
    : Number.isNaN(mark) || mark < 0 || mark > 20 ? { ok: false, text: 'Enter a mark between 0 and 20.' }
      : mark < MIN_MARK ? { ok: false, text: `Below ${MIN_MARK}: this thesis cannot be added.` }
        : { ok: true, text: 'This thesis can be added.' }

  const pickFile = (e) => {
    const f = e.target.files[0] || null
    setError('')
    if (f && f.type && f.type !== 'application/pdf') { setError('Choose a PDF file.'); setFile(null); return }
    if (f && f.size > MAX_MB * 1024 * 1024) { setError(`The PDF must be smaller than ${MAX_MB} MB.`); setFile(null); return }
    setFile(f)
  }

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = new FormData()
      Object.entries(form).forEach(([k, v]) => body.append(k, typeof v === 'boolean' ? (v ? '1' : '0') : v))
      body.append('file', file)
      const { data } = await api.post('/theses', body)
      navigate(`/theses/${data.id}`, { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const ready = form.title.trim() && form.author_name.trim() && form.abstract.trim() && file && markOk && form.consent

  return (
    <>
      <Link to="/theses" className="back-link">Back to thesis library</Link>
      <PageHeader title="Add a thesis" subtitle={`Only final-year projects marked ${MIN_MARK} out of 20 or higher can be added.`} />
      <Alert onClose={() => setError('')}>{error}</Alert>
      <form className="thesis-form" onSubmit={submit}>
        <div className="thesis-fields">
          <label>Thesis title
            <input required maxLength={255} value={form.title} onChange={(e) => set({ title: e.target.value })} />
          </label>
          <div className="form-grid">
            <label>Student name
              <input required maxLength={120} value={form.author_name} onChange={(e) => set({ author_name: e.target.value })} />
            </label>
            <label>Supervisor
              <input maxLength={120} value={form.supervisor} onChange={(e) => set({ supervisor: e.target.value })} />
            </label>
            <label>Department
              <select value={form.department} onChange={(e) => set({ department: e.target.value })}>
                {departments.map((d) => <option key={d}>{d}</option>)}
              </select>
            </label>
            <label>Year
              <select value={form.year} onChange={(e) => set({ year: e.target.value })}>
                {YEARS.map((y) => <option key={y}>{y}</option>)}
              </select>
            </label>
          </div>
          <label>Abstract
            <textarea required rows={6} maxLength={5000} value={form.abstract} onChange={(e) => set({ abstract: e.target.value })} />
          </label>
          <label>Keywords
            <input maxLength={255} value={form.keywords} placeholder="e.g. booking, library, QR code"
              onChange={(e) => set({ keywords: e.target.value })} />
          </label>
          <label>Thesis file (PDF only, up to {MAX_MB} MB)
            <input type="file" accept="application/pdf,.pdf" className="file-drop" onChange={pickFile} />
          </label>
        </div>
        <aside className="panel thesis-rules">
          <label>Final mark out of 20
            <input inputMode="decimal" className="mark-input" value={form.final_mark} placeholder="e.g. 15"
              onChange={(e) => set({ final_mark: e.target.value })} />
          </label>
          {markNote && <p className={`mark-note ${markNote.ok ? 'ok' : 'bad'}`}>{markNote.text}</p>}
          <p className="muted small">Students never see the mark.</p>
          <fieldset className="access-choice">
            <legend>What can students do?</legend>
            <label className="check"><input type="radio" name="access" checked={!form.allow_download}
              onChange={() => set({ allow_download: false })} /> Read online only</label>
            <label className="check"><input type="radio" name="access" checked={form.allow_download}
              onChange={() => set({ allow_download: true })} /> Read online and download</label>
          </fieldset>
          <label className="check">
            <input type="checkbox" checked={form.consent} onChange={(e) => set({ consent: e.target.checked })} />
            The author agreed in writing to share this thesis
          </label>
          <button className="btn btn-primary btn-block" disabled={busy || !ready}>
            {busy ? 'Uploading…' : 'Add to thesis library'}
          </button>
          {!form.consent && <p className="muted small">Confirm the author agreed before adding.</p>}
        </aside>
      </form>
    </>
  )
}
