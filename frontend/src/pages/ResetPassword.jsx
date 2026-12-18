import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import api, { errorMessage } from '../api'
import AuthShell from '../components/AuthShell'
import { Alert, PasswordField, PasswordStrength } from '../components/ui'

export default function ResetPassword() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [form, setForm] = useState({ password: '', confirm: '' })
  const [error, setError] = useState('')
  const [linkBroken, setLinkBroken] = useState(false)
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    if (form.password !== form.confirm) return setError('The two passwords do not match.')
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/auth/reset-password', { token: params.get('token'), password: form.password })
      navigate('/login', { state: { notice: data.message } })
    } catch (err) {
      setError(errorMessage(err))
      setLinkBroken(['expired', 'invalid', 'used'].includes(err?.response?.data?.code))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      <form className="auth-card" onSubmit={submit}>
        <h1>Choose a new password</h1>
        <Alert>{error}</Alert>
        {linkBroken ? (
          <Link to="/forgot-password" className="btn btn-primary btn-block">Send a new reset link</Link>
        ) : (
          <>
            <PasswordField label="New password" autoComplete="new-password" value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })} />
            <PasswordStrength password={form.password} />
            <PasswordField label="Confirm new password" autoComplete="new-password" value={form.confirm}
              onChange={(e) => setForm({ ...form, confirm: e.target.value })} />
            <button className="btn btn-primary btn-block" disabled={busy}>
              {busy ? <span className="spinner" aria-label="Saving" /> : 'Save new password'}
            </button>
          </>
        )}
        <p className="muted small center"><Link to="/login">Back to sign in</Link></p>
      </form>
    </AuthShell>
  )
}
