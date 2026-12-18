import { useRef, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import PhotoEditor from '../components/PhotoEditor'
import { Alert, Avatar, Modal, PageHeader, PasswordField, PasswordStrength, ScoreBadge } from '../components/ui'
import { fmtDate, roleLabel } from '../format'
import { getReduceMotion, getTheme, setReduceMotion, setTheme, THEMES } from '../prefs'

const TABS = [
  { id: 'profile', label: 'Profile' },
  { id: 'password', label: 'Password' },
  { id: 'preferences', label: 'Preferences' },
]

// Any image the browser can open is accepted; iPhone HEIC photos are converted first.
// The photo is always saved as a small JPEG, whatever format it started in.
const PHOTO_ACCEPT = 'image/*,.heic,.heif,.avif,.jfif,.bmp,.gif,.svg,.ico,.tif,.tiff'
const IMAGE_EXT = /\.(jpe?g|jfif|png|gif|webp|bmp|svg|ico|avif|heic|heif|tiff?)$/i

function looksLikeImage(file) {
  return file.type.startsWith('image/') || IMAGE_EXT.test(file.name)
}

function ProfilePhoto() {
  const { user, refresh } = useAuth()
  const input = useRef(null)
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [confirmRemove, setConfirmRemove] = useState(false)
  const [msg, setMsg] = useState({ ok: '', err: '' })

  const choose = (e) => {
    const picked = e.target.files?.[0]
    e.target.value = '' // lets the same file be chosen again
    if (!picked) return
    if (!looksLikeImage(picked)) return setMsg({ ok: '', err: 'That file is not an image. Choose a photo or picture file.' })
    if (picked.size > 40 * 1024 * 1024) return setMsg({ ok: '', err: 'Choose an image smaller than 40 MB.' })
    setMsg({ ok: '', err: '' })
    setFile(picked)
  }

  const upload = async (blob) => {
    setBusy(true)
    try {
      const form = new FormData()
      form.append('photo', blob, 'photo.jpg')
      await api.put('/auth/me/photo', form)
      await refresh()
      setFile(null)
      setMsg({ ok: 'Profile photo saved.', err: '' })
    } catch (err) { setMsg({ ok: '', err: errorMessage(err) }) } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.delete('/auth/me/photo')
      await refresh()
      setConfirmRemove(false)
      setMsg({ ok: 'Profile photo removed.', err: '' })
    } catch (err) { setMsg({ ok: '', err: errorMessage(err) }) } finally { setBusy(false) }
  }

  return (
    <div className="photo-section">
      <Avatar user={user} size={88} className="photo-large" key={user.photo_url || 'none'} />
      <div className="photo-text">
        <h2>Profile photo</h2>
        <p className="muted small">
          {user.role === 'student'
            ? 'Service desk staff see this photo when you collect equipment, so use a clear photo of your face.'
            : 'Shown next to your name in the menu and to other staff.'}
        </p>
        <div className="photo-actions">
          <button type="button" className="btn btn-small btn-primary" onClick={() => input.current.click()} disabled={busy}>
            {user.photo_url ? 'Change photo' : 'Upload photo'}
          </button>
          {user.photo_url && (
            <button type="button" className="btn btn-small btn-ghost" onClick={() => setConfirmRemove(true)} disabled={busy}>Remove</button>
          )}
          <input ref={input} type="file" accept={PHOTO_ACCEPT} onChange={choose} hidden />
        </div>
        <Alert kind="success" onClose={() => setMsg({ ...msg, ok: '' })}>{msg.ok}</Alert>
        <Alert onClose={() => setMsg({ ...msg, err: '' })}>{msg.err}</Alert>
      </div>
      {file && <PhotoEditor file={file} busy={busy} onCancel={() => setFile(null)} onSave={upload} />}
      {confirmRemove && (
        <Modal title="Remove your photo?" onClose={() => setConfirmRemove(false)}>
          <p>Your initials will be shown instead. You can upload a photo again at any time.</p>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setConfirmRemove(false)} autoFocus>Keep photo</button>
            <button className="btn btn-danger" onClick={remove} disabled={busy}>Remove photo</button>
          </div>
        </Modal>
      )}
    </div>
  )
}

function Profile() {
  const { user, refresh } = useAuth()
  const [form, setForm] = useState({ full_name: user.full_name })
  const [msg, setMsg] = useState({ ok: '', err: '' })
  const [busy, setBusy] = useState(false)
  const changed = form.full_name !== user.full_name

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api.put('/auth/me', form)
      await refresh()
      setMsg({ ok: 'Profile saved.', err: '' })
    } catch (err) { setMsg({ ok: '', err: errorMessage(err) }) } finally { setBusy(false) }
  }

  return (
    <>
    <ProfilePhoto />
    <form onSubmit={save} className="settings-form">
      <h2>Details</h2>
      <Alert kind="success" onClose={() => setMsg({ ...msg, ok: '' })}>{msg.ok}</Alert>
      <Alert onClose={() => setMsg({ ...msg, err: '' })}>{msg.err}</Alert>
      <label>Full name<input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
      {user.role === 'student' && (
        <label>Registration number
          <input value={user.reg_number || 'Not set'} disabled />
          <span className="hint">Your student ID cannot be changed here. If it is wrong, ask an administrator to correct it.</span>
        </label>
      )}
      <label>Email
        <input value={user.email} disabled />
        <span className="hint">{user.email_verified ? 'Confirmed' : 'Not confirmed'}. To change your email, ask an administrator.</span>
      </label>
      <dl className="facts-list">
        <div><dt>Role</dt><dd>{roleLabel(user)}</dd></div>
        {user.role === 'student' && <div><dt>Reliability score</dt><dd><ScoreBadge score={user.reliability_score} /></dd></div>}
        <div><dt>Member since</dt><dd>{fmtDate(user.created_at)}</dd></div>
      </dl>
      <button className="btn btn-primary" disabled={busy || !changed}>{busy ? 'Saving…' : 'Save profile'}</button>
    </form>
    </>
  )
}

function Password() {
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' })
  const [msg, setMsg] = useState({ ok: '', err: '' })
  const [busy, setBusy] = useState(false)

  const save = async (e) => {
    e.preventDefault()
    if (form.new_password !== form.confirm) return setMsg({ ok: '', err: 'The two new passwords do not match.' })
    setBusy(true)
    try {
      const { data } = await api.post('/auth/change-password', {
        current_password: form.current_password, new_password: form.new_password })
      setMsg({ ok: data.message, err: '' })
      setForm({ current_password: '', new_password: '', confirm: '' })
    } catch (err) { setMsg({ ok: '', err: errorMessage(err) }) } finally { setBusy(false) }
  }

  return (
    <form onSubmit={save} className="settings-form">
      <Alert kind="success" onClose={() => setMsg({ ...msg, ok: '' })}>{msg.ok}</Alert>
      <Alert onClose={() => setMsg({ ...msg, err: '' })}>{msg.err}</Alert>
      <PasswordField label="Current password" autoComplete="current-password" value={form.current_password}
        onChange={(e) => setForm({ ...form, current_password: e.target.value })} />
      <PasswordField label="New password" autoComplete="new-password" value={form.new_password}
        onChange={(e) => setForm({ ...form, new_password: e.target.value })} />
      <PasswordStrength password={form.new_password} />
      <PasswordField label="Confirm new password" autoComplete="new-password" value={form.confirm}
        onChange={(e) => setForm({ ...form, confirm: e.target.value })} />
      <button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Change password'}</button>
    </form>
  )
}

function ThemePreview({ id }) {
  // A tiny drawing of a page in each theme; "Device default" is half light, half dark.
  return (
    <span className={`theme-preview theme-preview-${id}`} aria-hidden="true">
      <span className="tp-bar" /><span className="tp-line" /><span className="tp-line short" /><span className="tp-card" />
    </span>
  )
}

function Preferences() {
  const { user, refresh } = useAuth()
  const [emailReminders, setEmailReminders] = useState(user.email_reminders !== false)
  const toggleReminders = async () => {
    const next = !emailReminders
    setEmailReminders(next)
    try { await api.put('/auth/me', { email_reminders: next }); refresh() } catch { setEmailReminders(!next) }
  }
  const [reduce, setReduce] = useState(getReduceMotion())
  const [theme, setThemeState] = useState(getTheme())
  const pick = (id) => { setTheme(id); setThemeState(id) }
  return (
    <div className="settings-form">
      <fieldset className="theme-picker">
        <legend><strong>Appearance</strong></legend>
        <p className="muted small">Choose how pages look on this device.</p>
        <div className="theme-options" role="radiogroup" aria-label="Appearance">
          {THEMES.map((t) => (
            <label key={t.id} className={`theme-option ${theme === t.id ? 'selected' : ''}`}>
              <input type="radio" name="theme" value={t.id} checked={theme === t.id} onChange={() => pick(t.id)} />
              <ThemePreview id={t.id} />
              <span className="theme-label">{t.label}</span>
              <span className="muted small">{t.hint}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="toggle-row">
        <div>
          <strong>Reduce animations</strong>
          <p className="muted small">Turns off movement such as sliding menus and the booking stamp. Your device's own reduced-motion setting is always respected.</p>
        </div>
        <button type="button" role="switch" aria-checked={reduce} className={`switch ${reduce ? 'on' : ''}`}
          onClick={() => { setReduceMotion(!reduce); setReduce(!reduce) }}>
          <span className="sr-only">Reduce animations</span>
        </button>
      </div>
      {user.role === 'student' && (
        <div className="toggle-row">
          <div>
            <strong>Email me reminders</strong>
            <p className="muted small">An email an hour before a booking starts and two hours before equipment is due back. The reminders always appear in your notifications too.</p>
          </div>
          <button type="button" role="switch" aria-checked={emailReminders} className={`switch ${emailReminders ? 'on' : ''}`}
            onClick={toggleReminders}>
            <span className="sr-only">Email me reminders</span>
          </button>
        </div>
      )}
    </div>
  )
}

export default function Settings() {
  const [tab, setTab] = useState('profile')
  return (
    <>
      <PageHeader title="Settings" />
      <div className="settings">
        <nav className="settings-nav" role="tablist" aria-label="Settings sections">
          {TABS.map((t) => (
            <button key={t.id} role="tab" aria-selected={tab === t.id} className={tab === t.id ? 'active' : ''}
              onClick={() => setTab(t.id)}>{t.label}</button>
          ))}
        </nav>
        <section className="panel settings-body" key={tab}>
          {tab === 'profile' && <Profile />}
          {tab === 'password' && <Password />}
          {tab === 'preferences' && <Preferences />}
        </section>
      </div>
    </>
  )
}
