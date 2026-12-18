import { useState } from 'react'
import { Link } from 'react-router-dom'
import api, { errorMessage } from '../api'
import AuthShell from '../components/AuthShell'
import { Alert } from '../components/ui'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [done, setDone] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/auth/forgot-password', { email })
      setDone(data.message)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      <form className="auth-card" onSubmit={submit}>
        <h1>Reset your password</h1>
        {done ? (
          <>
            <Alert kind="success">{done}</Alert>
            <p className="muted small">The link expires in 60 minutes and works once. Check your spam folder if you cannot find it.</p>
          </>
        ) : (
          <>
            <p className="muted">Enter your account email and we will send you a link to choose a new password.</p>
            <Alert>{error}</Alert>
            <label>Email<input type="email" required autoComplete="email" value={email}
              onChange={(e) => setEmail(e.target.value)} /></label>
            <button className="btn btn-primary btn-block" disabled={busy}>
              {busy ? <span className="spinner" aria-label="Sending" /> : 'Send reset link'}
            </button>
          </>
        )}
        <p className="muted small center"><Link to="/login">Back to sign in</Link></p>
      </form>
    </AuthShell>
  )
}
