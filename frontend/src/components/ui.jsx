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

/** One shimmering bar. `w` is its width (e.g. '60%'), `h` its height in px. */
export function Bone({ w = '100%', h = 12, round, className = '' }) {
  return <span className={`bone ${round ? 'bone-round' : ''} ${className}`} style={{ width: w, height: h }} aria-hidden="true" />
}

const range = (n) => Array.from({ length: n }, (_, i) => i)
// Slightly different widths per row so the placeholder looks like real text
const widths = ['62%', '48%', '70%', '55%', '66%', '44%', '58%', '73%']

/**
 * Grey placeholders shaped like the content that is loading, shown instead of a spinner.
 * variant: 'list' (default), 'card', 'table', 'stats', 'calendar', 'detail' or 'form'.
 * The old `card` prop still works and means variant="card".
 */
export function Skeleton({ rows = 3, card, variant, cols = 5 }) {
  const kind = variant || (card ? 'card' : 'list')
  let body
  if (kind === 'card') {
    body = (
      <div className="skeleton-grid">
        {range(rows).map((i) => (
          <div key={i} className="sk-card">
            <Bone h={96} className="sk-cover" />
            <Bone w={widths[i % 8]} h={16} />
            <Bone w="38%" />
            <Bone w="85%" />
          </div>
        ))}
      </div>
    )
  } else if (kind === 'table') {
    body = (
      <div className="sk-table">
        <div className="sk-tr sk-th">{range(cols).map((c) => <Bone key={c} w="55%" h={10} />)}</div>
        {range(rows).map((i) => (
          <div key={i} className="sk-tr">
            {range(cols).map((c) => <Bone key={c} w={c === 0 ? widths[i % 8] : widths[(i + c) % 8]} h={c === 0 ? 14 : 12} />)}
          </div>
        ))}
      </div>
    )
  } else if (kind === 'stats') {
    body = (
      <>
        <div className="sk-stats">
          {range(4).map((i) => <div key={i} className="sk-tile"><Bone w="45%" h={10} /><Bone w="35%" h={28} /></div>)}
        </div>
        <div className="sk-panel"><Bone w="30%" h={16} /><Bone h={220} className="sk-chart" /></div>
      </>
    )
  } else if (kind === 'calendar') {
    body = (
      <div className="sk-panel">
        <div className="sk-cal-top"><Bone w="40%" h={22} /><Bone w={150} h={34} /></div>
        <div className="sk-cal-grid">{range(35).map((i) => <span key={i} className="bone sk-cal-cell" />)}</div>
      </div>
    )
  } else if (kind === 'detail') {
    body = (
      <div className="sk-detail">
        <Bone w="70%" h={28} />
        <Bone w="40%" />
        <div className="sk-gap" />
        {range(rows).map((i) => <Bone key={i} w={i === rows - 1 ? '55%' : '100%'} />)}
        <div className="sk-gap" />
        <Bone w={140} h={38} />
      </div>
    )
  } else if (kind === 'form') {
    body = (
      <div className="sk-detail">
        {range(rows).map((i) => <div key={i} className="sk-field"><Bone w="30%" h={10} /><Bone h={40} /></div>)}
        <Bone h={42} />
      </div>
    )
  } else {
    body = (
      <div className="skeleton-list">
        {range(rows).map((i) => (
          <div key={i} className="sk-row">
            <Bone w={36} h={36} round />
            <div className="sk-lines"><Bone w={widths[i % 8]} h={14} /><Bone w="32%" h={10} /></div>
            <Bone w={72} h={30} className="sk-action" />
          </div>
        ))}
      </div>
    )
  }
  return <div className="skeleton-wrap" role="status" aria-label="Loading">{body}</div>
}

/** Whole-screen placeholder while the app checks who is signed in. */
export function AppSkeleton() {
  return (
    <div className="app-skeleton" role="status" aria-label="Loading">
      <div className="sk-topbar">
        <Bone w={36} h={36} />
        <Bone w={140} h={16} />
        <div className="sk-topbar-links">{range(4).map((i) => <Bone key={i} w={80} h={12} />)}</div>
        <Bone w={34} h={34} round />
      </div>
      <div className="sk-page">
        <Bone w="32%" h={30} />
        <Bone w="52%" />
        <div className="sk-gap" />
        <Skeleton rows={6} card />
      </div>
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
