import { useEffect, useId, useState } from 'react'
import { STATUS_LABELS } from '../format'

export function StatusBadge({ status, overdue }) {
  if (overdue) return <span className="badge badge-overdue">Overdue</span>
  return <span className={`badge badge-${status}`}>{STATUS_LABELS[status] || status}</span>
}

export function ScoreBadge({ score }) {
  const level = score >= 80 ? 'good' : score >= 50 ? 'warn' : 'bad'
  return <span className={`score score-${level}`} title="Reliability score">{score}</span>
}

export function Modal({ title, onClose, children, wide, className = '' }) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className={`modal ${wide ? 'modal-wide' : ''} ${className}`} role="dialog" aria-modal="true" aria-label={title}
        onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">×</button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function Alert({ kind = 'error', children, onClose }) {
  const empty = !children || (Array.isArray(children) && children.every((c) => !c))
  if (empty) return null
  return (
    <div className={`alert alert-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      <span>{children}</span>
      {onClose && <button className="icon-btn" onClick={onClose} aria-label="Dismiss">×</button>}
    </div>
  )
}

export function Empty({ children }) {
  return <p className="empty">{children}</p>
}

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </div>
  )
}

/** Grey placeholder blocks shown while a page loads. */
export function Skeleton({ rows = 3, card }) {
  return (
    <div className={card ? 'skeleton-grid' : 'skeleton-list'} aria-label="Loading" role="status">
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton" />)}
    </div>
  )
}

export function PasswordField({ label, value, onChange, autoComplete, aside }) {
  const [shown, setShown] = useState(false)
  const id = useId()
  return (
    <div className="field">
      <div className="field-top">
        <label htmlFor={id}>{label}</label>
        {aside}
      </div>
      <div className="password-wrap">
        <input id={id} type={shown ? 'text' : 'password'} required value={value} onChange={onChange}
          autoComplete={autoComplete} />
        <button type="button" className="reveal" onClick={() => setShown(!shown)}
          aria-label={shown ? 'Hide password' : 'Show password'} aria-pressed={shown}>
          {shown ? 'Hide' : 'Show'}
        </button>
      </div>
    </div>
  )
}

export function passwordScore(pw) {
  if (!pw) return 0
  let score = 0
  if (pw.length >= 8) score++
  if (pw.length >= 12) score++
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++
  if (/\d/.test(pw) && /[a-zA-Z]/.test(pw)) score++
  if (/[^a-zA-Z0-9]/.test(pw)) score++
  return Math.min(4, score)
}

export function PasswordStrength({ password }) {
  if (!password) return <p className="hint strength-hint">At least 8 characters, with letters and numbers.</p>
  const score = passwordScore(password)
  const ok = password.length >= 8 && /\d/.test(password) && /[a-zA-Z]/.test(password)
  const label = !ok ? 'Too weak' : ['Too weak', 'Weak', 'Fair', 'Good', 'Strong'][score]
  return (
    <div className="strength" data-level={ok ? score : 0}>
      <div className="strength-bar"><span /><span /><span /><span /></div>
      <span className="hint">{label}{!ok && ': use at least 8 characters with letters and numbers'}</span>
    </div>
  )
}

function initials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('') || '?'
}

/** Address of a profile photo; works when the API is on another host (VITE_API_URL). */
export function photoSrc(url) {
  return url ? (import.meta.env.VITE_API_URL || '') + url : null
}

/** A user's profile photo, or their initials when they have not added one. */
export function Avatar({ user, size = 32, className = '' }) {
  const [broken, setBroken] = useState(false)
  const src = photoSrc(user?.photo_url)
  useEffect(() => setBroken(false), [src])
  const style = { width: size, height: size, fontSize: Math.max(11, Math.round(size * 0.36)) }
  if (src && !broken) {
    return <img className={`avatar avatar-img ${className}`} src={src} alt="" style={style}
      onError={() => setBroken(true)} />
  }
  return <span className={`avatar ${className}`} style={style} aria-hidden="true">{initials(user?.full_name)}</span>
}

/** A personal message from a staff member, shown as a speech bubble with their photo. */
export function FeedbackMessage({ sender, text, compact }) {
  if (!text) return null
  return (
    <figure className={`feedback ${compact ? 'feedback-compact' : ''}`}>
      <Avatar user={sender || { full_name: 'Staff' }} size={compact ? 26 : 32} />
      <div className="feedback-bubble">
        <figcaption>{sender?.full_name || 'Staff'} wrote:</figcaption>
        <blockquote>{text}</blockquote>
      </div>
    </figure>
  )
}
