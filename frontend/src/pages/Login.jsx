import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import AuthShell from '../components/AuthShell'
import { Alert, PasswordField } from '../components/ui'
import { rememberChoice } from '../session'

export default function Login() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: '', password: '', remember: rememberChoice() })
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(location.state?.notice || '')
  const [unverified, setUnverified] = useState(false)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/resources" replace />

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    setUnverified(false)
    try {
      const { data } = await api.post('/auth/login', form)
      signIn(data.token, data.user, form.remember)
      navigate(data.user.role === 'student' ? '/resources' : '/approvals')
    } catch (err) {
      setError(errorMessage(err))
      const code = err?.response?.data?.code
      setUnverified(code === 'email_not_verified' ? 'verify' : code === 'not_activated' ? 'invite' : false)
    } finally {
      setBusy(false)
    }
  }

  const resend = async () => {
    try {
      const { data } = await api.post('/auth/resend-verification', { email: form.email })
      setError('')
      setUnverified(false)
      setNotice(data.message)
    } catch (err) { setError(errorMessage(err)) }
  }

  return (
    <AuthShell>
      <form className="auth-card" onSubmit={submit}>
        <h1>Sign in</h1>
        <p className="muted">Use your university email.</p>
        <Alert kind="success">{notice}</Alert>
        <Alert>
          {error}
          {unverified && (
            <button type="button" className="link-btn" onClick={resend}>
              {unverified === 'invite' ? 'Send my invitation email again' : 'Resend the verification email'}
            </button>
          )}
        </Alert>
        <label>Email
          <input type="email" autoComplete="email" required value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <PasswordField label="Password" autoComplete="current-password" value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          aside={<Link to="/forgot-password" className="small">Forgot password?</Link>} />
        <label className="check remember">
          <input type="checkbox" checked={form.remember}
            onChange={(e) => setForm({ ...form, remember: e.target.checked })} />
          Remember me for 30 days
        </label>
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? <span className="spinner" aria-label="Signing in" /> : 'Sign in'}
        </button>
        <p className="muted small center">
          First time here? The university creates your account and emails you a link to set your password.
        </p>
      </form>
    </AuthShell>
  )
}
