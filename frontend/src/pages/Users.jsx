import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Avatar, Modal, PageHeader, ScoreBadge } from '../components/ui'
import { AREA_LABELS, fmtDateTime } from '../format'

export default function Users() {
  const { user: me } = useAuth()
  const isAdmin = me.role === 'admin'
  const [users, setUsers] = useState([])
  const [filter, setFilter] = useState('')
  const [error, setError] = useState('')
  const [history, setHistory] = useState(null)
  const [removing, setRemoving] = useState(null) // user whose photo is about to be removed
  const [editing, setEditing] = useState(null) // { user, value, error } for the registration number

  const load = () => api.get('/users').then(({ data }) => setUsers(data)).catch((err) => setError(errorMessage(err)))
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

  const removePhoto = async () => {
    try { await api.delete(`/users/${removing.id}/photo`); setRemoving(null); load() } catch (err) { setError(errorMessage(err)) }
  }

  const shown = users.filter((u) => !filter || u.role === filter)

  return (
    <>
      <PageHeader title="Users" subtitle={isAdmin ? 'Change roles, assign staff to the library or laboratory, correct student IDs and lift suspensions.' : 'Student reliability scores and suspensions.'}>
        <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Role">
          <option value="">All roles</option><option value="student">Students</option>
          <option value="staff">Staff</option><option value="admin">Admins</option>
        </select>
      </PageHeader>
      <Alert onClose={() => setError('')}>{error}</Alert>
      <div className="table-wrap"><table>
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Department</th><th>Score</th><th>Suspended until</th><th /></tr></thead>
        <tbody>
          {shown.map((u) => (
            <tr key={u.id}>
              <td>
                <div className="person">
                  <Avatar user={u} size={36} />
                  <div><strong>{u.full_name}</strong><div className="muted small">{u.reg_number}</div></div>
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
                {isAdmin && u.is_suspended && <button className="btn btn-small btn-primary" onClick={() => lift(u)}>Lift suspension</button>}
                {isAdmin && u.photo_url && u.id !== me.id && <button className="btn btn-small btn-ghost" onClick={() => setRemoving(u)}>Remove photo</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table></div>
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
