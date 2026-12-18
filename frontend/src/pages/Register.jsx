import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import AuthShell from '../components/AuthShell'
import { Alert, PasswordField, PasswordStrength } from '../components/ui'

export default function Register() {
  const { user } = useAuth()
  const [form, setForm] = useState({ full_name: '', reg_number: '', email: '', password: '', confirm: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(null)      // {email, message}
  const [resent, setResent] = useState('')

  if (user) return <Navigate to="/resources" replace />
  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    if (form.password !== form.confirm) return setError('The two passwords do not match.')
    setBusy(true)
    setError('')
    try {
      const { confirm, ...payload } = form   // eslint-disable-line no-unused-vars
      const { data } = await api.post('/auth/register', payload)
      setSent(data)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const resend = async () => {
    try {
      const { data } = await api.post('/auth/resend-verification', { email: sent.email })
      setResent(data.message)
    } catch (err) { setError(errorMessage(err)) }
  }

  if (sent) {
    return (
      <AuthShell>
        <div className="auth-card check-email">
          <div className="envelope" aria-hidden="true">
            <svg viewBox="0 0 64 48" width="72" height="54"><rect x="2" y="2" width="60" height="44" rx="6" /><path d="M4 6l28 22L60 6" /></svg>
          </div>
          <h1>Check your email</h1>
          <p>{sent.message}</p>
          <p className="muted small">The link expires in 24 hours. Check your spam folder if you cannot find it.</p>
          <Alert kind="success">{resent}</Alert>
          <Alert>{error}</Alert>
          <button className="btn btn-ghost btn-block" onClick={resend}>Resend email</button>
          <p className="muted small center"><Link to="/login">Back to sign in</Link></p>
        </div>
      </AuthShell>
    )
  }

  return (
    <AuthShell>
      <form className="auth-card" onSubmit={submit}>
        <h1>Create a student account</h1>
        <p className="muted">We will send a link to confirm your email.</p>
        <Alert>{error}</Alert>
        <label>Full name<input required autoComplete="name" value={form.full_name} onChange={set('full_name')} /></label>
        <label>Registration number<input value={form.reg_number} onChange={set('reg_number')}
          placeholder="e.g. UNILAK/2023/0001" /></label>
        <label>Email<input type="email" required autoComplete="email" value={form.email} onChange={set('email')} /></label>
        <PasswordField label="Password" autoComplete="new-password" value={form.password} onChange={set('password')} />
        <PasswordStrength password={form.password} />
        <PasswordField label="Confirm password" autoComplete="new-password" value={form.confirm} onChange={set('confirm')} />
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? <span className="spinner" aria-label="Creating account" /> : 'Create account'}
        </button>
        <p className="muted small center">Already registered? <Link to="/login">Sign in</Link></p>
      </form>
    </AuthShell>
  )
}
