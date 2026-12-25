import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import AuthShell from '../components/AuthShell'
import { Alert, Bone, PasswordField, PasswordStrength, Skeleton } from '../components/ui'

/** The link in the invitation email: the student sees their details and sets a password. */
export default function Activate() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const navigate = useNavigate()
  const { signIn } = useAuth()
  const [invite, setInvite] = useState(null)
  const [problem, setProblem] = useState(null) // { message, code }
  const [form, setForm] = useState({ password: '', confirm: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!token) {
      setProblem({ message: 'This link is incomplete. Open the link from your invitation email again.', code: 'invalid' })
      return
    }
    api.get('/auth/invite', { params: { token } })
      .then(({ data }) => setInvite(data))
      .catch((err) => setProblem({ message: errorMessage(err), code: err?.response?.data?.code }))
  }, [token])

  const submit = async (e) => {
    e.preventDefault()
    if (form.password !== form.confirm) return setError('The two passwords do not match.')
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/auth/accept-invite', { token, password: form.password })
      signIn(data.token, data.user, false)
      navigate('/resources', { replace: true })
    } catch (err) {
      const code = err?.response?.data?.code
      if (['expired', 'invalid', 'used'].includes(code)) setProblem({ message: errorMessage(err), code })
      else setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      <form className="auth-card" onSubmit={submit}>
        <h1>Set up your account</h1>
        {problem ? (
          <>
            <Alert>{problem.message}</Alert>
            {problem.code === 'used'
              ? <Link to="/login" className="btn btn-primary btn-block">Go to sign in</Link>
              : <Link to="/forgot-password" className="btn btn-primary btn-block">Send me a new link</Link>}
          </>
        ) : !invite ? (
          <div role="status" aria-label="Checking your link"><Bone w="80%" /><div className="sk-gap" /><Skeleton rows={2} variant="form" /></div>
        ) : (
          <>
            <p className="muted">
              Welcome, <strong>{invite.full_name}</strong>. Choose a password to finish setting up your account.
            </p>
            <dl className="invite-details">
              <div><dt>Email</dt><dd>{invite.email}</dd></div>
              {invite.reg_number && <div><dt>Registration number</dt><dd>{invite.reg_number}</dd></div>}
            </dl>
            <Alert>{error}</Alert>
            <PasswordField label="Password" autoComplete="new-password" value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })} />
            <PasswordStrength password={form.password} />
            <PasswordField label="Confirm password" autoComplete="new-password" value={form.confirm}
              onChange={(e) => setForm({ ...form, confirm: e.target.value })} />
            <button className="btn btn-primary btn-block" disabled={busy}>
              {busy ? 'Saving…' : 'Set password and sign in'}
            </button>
            <p className="muted small">Details wrong? Ask the library desk to correct them before you continue.</p>
          </>
        )}
        <p className="muted small center"><Link to="/login">Back to sign in</Link></p>
      </form>
    </AuthShell>
  )
}
