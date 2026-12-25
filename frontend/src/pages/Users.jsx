import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Avatar, Modal, PageHeader, ScoreBadge, Skeleton } from '../components/ui'
import { AREA_LABELS, fmtDateTime } from '../format'

const TEMPLATE = 'Full name,Registration number,Email\nAmina Uwase,UNILAK/2024/0101,amina.uwase@unilak.ac.rw\n'

/** Admin: add one student, or a whole class list from a CSV file. Each gets an invitation email. */
function AddStudents({ onClose, onDone }) {
  const [tab, setTab] = useState('one')
  const [form, setForm] = useState({ full_name: '', reg_number: '', email: '' })
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [report, setReport] = useState(null)

  const addOne = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/admin/students', form)
      onDone(data.invite_sent
        ? `${data.user.full_name} was added and an invitation was emailed to ${data.user.email}.`
        : `${data.user.full_name} was added, but the invitation email could not be sent. Use "Resend invite".`)
      onClose()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const upload = async (e) => {
    e.preventDefault()
    if (!file) return setError('Choose the class list file first.')
    setBusy(true)
    setError('')
    try {
      const body = new FormData()
      body.append('file', file)
      const { data } = await api.post('/admin/students/import', body)
      setReport(data)
      if (data.created) onDone(`${data.created} student${data.created === 1 ? '' : 's'} added. Invitations are being emailed.`, true)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const template = URL.createObjectURL(new Blob([TEMPLATE], { type: 'text/csv' }))

  return (
    <Modal title="Add students" onClose={onClose} wide>
      <div className="segmented" role="tablist">
        <button type="button" role="tab" aria-selected={tab === 'one'} className={tab === 'one' ? 'active' : ''}
          onClick={() => { setTab('one'); setError('') }}>One student</button>
        <button type="button" role="tab" aria-selected={tab === 'list'} className={tab === 'list' ? 'active' : ''}
          onClick={() => { setTab('list'); setError('') }}>Class list (CSV)</button>
      </div>
      <p className="muted small">
        Each student receives an email with a link to set their password. Registration numbers and emails
        must be unique, so a student can never have two accounts.
      </p>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {tab === 'one' ? (
        <form onSubmit={addOne} className="stack">
          <label>Full name
            <input required autoFocus value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </label>
          <label>Registration number
            <input required value={form.reg_number} placeholder="e.g. UNILAK/2024/0101"
              onChange={(e) => setForm({ ...form, reg_number: e.target.value })} />
          </label>
          <label>University email
            <input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </label>
          <div className="modal-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Adding…' : 'Add and send invitation'}</button>
          </div>
        </form>
      ) : report ? (
        <div className="stack">
          <p><strong>{report.created}</strong> student{report.created === 1 ? '' : 's'} added
            {report.created > 0 && ', and their invitations are being emailed'}.</p>
          {report.skipped.length > 0 && (
            <>
              <p>{report.skipped.length} row{report.skipped.length === 1 ? ' was' : 's were'} not added:</p>
              <ul className="import-skipped">
                {report.skipped.map((s) => <li key={s.line}><span className="muted">Line {s.line}:</span> {s.reason}</li>)}
              </ul>
            </>
          )}
          <div className="modal-actions">
            <button type="button" className="btn btn-ghost" onClick={() => { setReport(null); setFile(null) }}>Upload another file</button>
            <button type="button" className="btn btn-primary" onClick={onClose}>Done</button>
          </div>
        </div>
      ) : (
        <form onSubmit={upload} className="stack">
          <p className="small">
            The first row must name the columns <strong>Full name</strong>, <strong>Registration number</strong> and
            <strong> Email</strong>. In Excel or Google Sheets, use File, then Download or Save as, then CSV.{' '}
            <a href={template} download="class-list-template.csv">Download a template</a>.
          </p>
          <label>Class list
            <input type="file" accept=".csv,text/csv" onChange={(e) => { setFile(e.target.files[0] || null); setError('') }} />
          </label>
          <div className="modal-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button className="btn btn-primary" disabled={busy || !file}>{busy ? 'Adding…' : 'Add students'}</button>
          </div>
        </form>
      )}
    </Modal>
  )
}

export default function Users() {
  const { user: me } = useAuth()
  const isAdmin = me.role === 'admin'
  const [users, setUsers] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [filter, setFilter] = useState('')
  const [error, setError] = useState('')
  const [history, setHistory] = useState(null)
  const [removing, setRemoving] = useState(null) // user whose photo is about to be removed
  const [editing, setEditing] = useState(null) // { user, value, error } for the registration number
  const [adding, setAdding] = useState(false)
  const [deactivating, setDeactivating] = useState(null) // user about to be deactivated
  const [showDeactivated, setShowDeactivated] = useState(false)
  const [notice, setNotice] = useState('')

  const load = () => api.get('/users').then(({ data }) => setUsers(data)).catch((err) => setError(errorMessage(err))).finally(() => setLoaded(true))
  useEffect(() => { load() }, [])

  const setRole = async (u, role) => {
    try { await api.put(`/users/${u.id}`, { role }); load() } catch (err) { setError(errorMessage(err)) }
  }
  const setDepartment = async (u, department) => {
    try { await api.put(`/users/${u.id}`, { department: department || null }); load() } catch (err) { setError(errorMessage(err)) }
  }
  const lift = async (u) => {
    try { await api.post(`/users/${u.id}/lift-suspension`); load() } catch (err) { setError(errorMessage(err)) }
  }
  const showHistory = async (u) => {
    try {
      const { data } = await api.get(`/users/${u.id}/score-events`)
      setHistory({ user: u, events: data })
    } catch (err) { setError(errorMessage(err)) }
  }

  const saveRegNumber = async (e) => {
    e.preventDefault()
    try {
      await api.put(`/users/${editing.user.id}`, { reg_number: editing.value })
      setEditing(null)
      load()
    } catch (err) { setEditing({ ...editing, error: errorMessage(err) }) }
  }

  const resendInvite = async (u) => {
    try {
      const { data } = await api.post(`/admin/users/${u.id}/invite`)
      setNotice(data.message)
      load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const deactivate = async () => {
    try {
      const { data } = await api.post(`/admin/users/${deactivating.id}/deactivate`)
      setDeactivating(null)
      setNotice(data.message)
      load()
    } catch (err) { setDeactivating(null); setError(errorMessage(err)) }
  }
  const reactivate = async (u) => {
    try {
      const { data } = await api.post(`/admin/users/${u.id}/reactivate`)
      setNotice(data.message)
      load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const removePhoto = async () => {
    try { await api.delete(`/users/${removing.id}/photo`); setRemoving(null); load() } catch (err) { setError(errorMessage(err)) }
  }

  const deactivatedCount = users.filter((u) => u.deactivated_at).length
  const shown = users.filter((u) => (!filter || u.role === filter) && (showDeactivated || !u.deactivated_at))

  return (
    <>
      <PageHeader title="Users" subtitle={isAdmin ? 'Change roles, assign staff to the library or laboratory, correct student IDs and lift suspensions.' : 'Student reliability scores and suspensions.'}>
        {isAdmin && <button className="btn btn-primary" onClick={() => setAdding(true)}>Add students</button>}
        <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Role">
          <option value="">All roles</option><option value="student">Students</option>
          <option value="staff">Staff</option><option value="admin">Admins</option>
        </select>
      </PageHeader>
      {isAdmin && deactivatedCount > 0 && (
        <label className="check" style={{ marginBottom: 12 }}>
          <input type="checkbox" checked={showDeactivated} onChange={(e) => setShowDeactivated(e.target.checked)} />
          Show deactivated accounts ({deactivatedCount})
        </label>
      )}
      <Alert kind="success" onClose={() => setNotice('')}>{notice}</Alert>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {!loaded ? <Skeleton rows={8} variant="table" cols={6} /> : <div className="table-wrap"><table className="users-table">
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Department</th><th>Score</th><th>Suspended until</th><th /></tr></thead>
        <tbody>
          {shown.map((u) => (
            <tr key={u.id} className={u.deactivated_at ? 'row-deactivated' : ''}>
              <td>
                <div className="person">
                  <Avatar user={u} size={36} />
                  <div>
                    <strong>{u.full_name}</strong>
                    <div className="muted small">{u.reg_number}</div>
                    {u.deactivated_at && (
                      <span className="badge badge-off" title={`Deactivated ${fmtDateTime(u.deactivated_at)}`}>Deactivated</span>
                    )}
                    {!u.activated && !u.deactivated_at && (
                      <span className="badge badge-pending" title={u.invited_at ? `Invited ${fmtDateTime(u.invited_at)}` : 'Not invited yet'}>
                        Invited, not set up yet
                      </span>
                    )}
                  </div>
                </div>
              </td>
              <td>{u.email}</td>
              <td>{isAdmin && u.id !== me.id ? (
                <select value={u.role} onChange={(e) => setRole(u, e.target.value)} aria-label={`Role of ${u.full_name}`}>
                  <option value="student">Student</option><option value="staff">Staff</option><option value="admin">Admin</option>
                </select>) : <span className="cap">{u.role}</span>}</td>
              <td>{u.role !== 'staff' ? <span className="muted">—</span> : isAdmin ? (
                <select value={u.department || ''} onChange={(e) => setDepartment(u, e.target.value)}
                  aria-label={`Department of ${u.full_name}`} className={u.department ? '' : 'unassigned'}>
                  <option value="library">Library</option>
                  <option value="laboratory">Laboratory</option>
                  <option value="">Not set (both)</option>
                </select>) : (u.department ? AREA_LABELS[u.department] : 'Both')}</td>
              <td>{u.role === 'student' ? <ScoreBadge score={u.reliability_score} /> : <span className="muted">—</span>}</td>
              <td>{u.is_suspended ? fmtDateTime(u.suspended_until) : <span className="muted">—</span>}</td>
              <td className="actions">
                {u.role === 'student' && <button className="btn btn-small btn-ghost" onClick={() => showHistory(u)}>Score history</button>}
                {isAdmin && u.role === 'student' && (
                  <button className="btn btn-small btn-ghost" onClick={() => setEditing({ user: u, value: u.reg_number || '', error: '' })}>Edit ID</button>
                )}
                {isAdmin && u.id !== me.id && (u.deactivated_at
                  ? <button className="btn btn-small btn-primary" onClick={() => reactivate(u)}>Reactivate</button>
                  : <button className="btn btn-small btn-ghost btn-danger-text" onClick={() => setDeactivating(u)}>Deactivate</button>)}
                {isAdmin && !u.activated && !u.deactivated_at && <button className="btn btn-small btn-ghost" onClick={() => resendInvite(u)}>Resend invite</button>}
                {isAdmin && u.is_suspended && <button className="btn btn-small btn-primary" onClick={() => lift(u)}>Lift suspension</button>}
                {isAdmin && u.photo_url && u.id !== me.id && <button className="btn btn-small btn-ghost" onClick={() => setRemoving(u)}>Remove photo</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table></div>}
      {deactivating && (
        <Modal title={`Deactivate ${deactivating.full_name}?`} onClose={() => setDeactivating(null)}>
          <div className="person person-row"><Avatar user={deactivating} size={40} />
            <div><strong>{deactivating.full_name}</strong><div className="muted small">{deactivating.reg_number || deactivating.email}</div></div>
          </div>
          <ul className="consequences">
            <li>They are signed out and can no longer sign in or book.</li>
            <li>Their upcoming bookings are cancelled, and students waiting for those times are told.</li>
            <li>Their history, score and penalties are kept. You can reactivate the account at any time.</li>
          </ul>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setDeactivating(null)} autoFocus>Keep active</button>
            <button className="btn btn-danger" onClick={deactivate}>Deactivate account</button>
          </div>
        </Modal>
      )}
      {adding && <AddStudents onClose={() => setAdding(false)} onDone={(msg) => { setNotice(msg); load() }} />}
      {editing && (
        <Modal title="Registration number" onClose={() => setEditing(null)}>
          <form onSubmit={saveRegNumber}>
            <div className="person person-row"><Avatar user={editing.user} size={40} /><strong>{editing.user.full_name}</strong></div>
            <Alert onClose={() => setEditing({ ...editing, error: '' })}>{editing.error}</Alert>
            <label>Registration number
              <input autoFocus value={editing.value} placeholder="e.g. UNILAK/2023/0001"
                onChange={(e) => setEditing({ ...editing, value: e.target.value, error: '' })} />
              <span className="hint">Students cannot change this themselves.</span>
            </label>
            <div className="modal-actions">
              <button type="button" className="btn btn-ghost" onClick={() => setEditing(null)}>Cancel</button>
              <button className="btn btn-primary" disabled={editing.value.trim() === (editing.user.reg_number || '')}>Save</button>
            </div>
          </form>
        </Modal>
      )}
      {removing && (
        <Modal title="Remove this photo?" onClose={() => setRemoving(null)}>
          <div className="person person-lg"><Avatar user={removing} size={72} /><strong>{removing.full_name}</strong></div>
          <p>Use this when a photo is unsuitable. {removing.full_name.split(' ')[0]} can upload a new one in Settings.</p>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setRemoving(null)} autoFocus>Keep photo</button>
            <button className="btn btn-danger" onClick={removePhoto}>Remove photo</button>
          </div>
        </Modal>
      )}
      {history && (
        <Modal title={`Score history: ${history.user.full_name}`} onClose={() => setHistory(null)}>
          {history.events.length === 0 ? <p className="muted">No changes yet. The score is still 100.</p> : (
            <ul className="score-events">
              {history.events.map((e) => (
                <li key={e.id}>
                  <span className={e.change > 0 ? 'plus' : 'minus'}>{e.change > 0 ? `+${e.change}` : e.change}</span>
                  {e.reason} → {e.score_after} <span className="muted small">· {fmtDateTime(e.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Modal>
      )}
    </>
  )
}
