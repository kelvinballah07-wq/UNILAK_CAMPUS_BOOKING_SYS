import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import AuthShell from '../components/AuthShell'
import { Bone } from '../components/ui'

export default function VerifyEmail() {
  const [params] = useSearchParams()
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const [state, setState] = useState({ status: 'working', message: '' })
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return   // React StrictMode runs effects twice in development
    started.current = true
    api.post('/auth/verify-email', { token: params.get('token') })
      .then(({ data }) => {
        signIn(data.token, data.user)
        setState({ status: 'done', message: data.message })
        setTimeout(() => navigate('/resources'), 1800)
      })
      .catch((err) => setState({ status: 'failed', message: errorMessage(err) }))
  }, [params, signIn, navigate])

  return (
    <AuthShell>
      <div className="auth-card verify">
        {state.status === 'working' && <><Bone w={64} h={64} round className="sk-center" /><h1>Confirming your email…</h1><Bone w="70%" className="sk-center" /></>}
        {state.status === 'done' && (
          <>
            <svg className="tick" viewBox="0 0 52 52" width="64" height="64" aria-hidden="true">
              <circle cx="26" cy="26" r="24" /><path d="M15 27l7 7 15-16" />
            </svg>
            <h1>Email confirmed</h1>
            <p>{state.message} Taking you to the resources…</p>
          </>
        )}
        {state.status === 'failed' && (
          <>
            <h1>We could not confirm your email</h1>
            <p>{state.message}</p>
            <p className="small">Sign in with your email and password, and choose <strong>Resend the verification email</strong> to get a new link.</p>
            <Link to="/login" className="btn btn-primary btn-block">Go to sign in</Link>
          </>
        )}
      </div>
    </AuthShell>
  )
}
