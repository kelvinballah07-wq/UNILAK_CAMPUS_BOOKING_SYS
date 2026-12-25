import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import api from '../api'
import { useAuth } from '../auth'
import { roleLabel } from '../format'
import NotificationBell from './NotificationBell'
import { Avatar, Modal, ScoreBadge } from './ui'

function UserMenu({ user, unread, onLogout }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const location = useLocation()

  useEffect(() => setOpen(false), [location.pathname])
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false) }
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc) }
  }, [open])

  return (
    <div className="user-menu" ref={ref}>
      <button className="avatar-btn" onClick={() => setOpen(!open)} aria-haspopup="menu" aria-expanded={open}
        aria-label="Account menu">
        <Avatar user={user} size={32} />
        <span className="avatar-name">{user.full_name.split(' ')[0]}</span>
        <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" /></svg>
      </button>
      <div className={`menu ${open ? 'open' : ''}`} role="menu">
        <div className="menu-head">
          <Avatar user={user} size={44} />
          <div className="menu-head-text">
            <strong>{user.full_name}</strong>
            <span className="muted small">{user.email}</span>
            <span className="small">
              <span>{roleLabel(user)}</span>
              {user.role === 'student' && <>, reliability score <ScoreBadge score={user.reliability_score} /></>}
            </span>
          </div>
        </div>
        {user.role === 'student' && <Link role="menuitem" to="/my-bookings">My bookings</Link>}
        <Link role="menuitem" to="/notifications">Notifications{unread > 0 && <span className="count">{unread}</span>}</Link>
        <Link role="menuitem" to="/settings">Settings</Link>
        <button role="menuitem" className="menu-logout" onClick={() => { setOpen(false); onLogout() }}>Log out</button>
      </div>
    </div>
  )
}

/**
 * On phones, tables stack into cards and lose their header row. This copies each column's
 * heading onto its cells (data-label), so every value is shown with its name.
 */
function useTableLabels() {
  useEffect(() => {
    const label = () => {
      document.querySelectorAll('.table-wrap table').forEach((table) => {
        const heads = [...table.querySelectorAll('thead th')].map((th) => th.textContent.trim())
        if (!heads.length) return
        table.querySelectorAll('tbody tr').forEach((tr) => {
          [...tr.children].forEach((td, i) => {
            const text = heads[i] || ''
            if (td.getAttribute('data-label') !== text) td.setAttribute('data-label', text)
          })
        })
      })
    }
    label()
    let queued = false
    const observer = new MutationObserver(() => {
      if (queued) return
      queued = true
      requestAnimationFrame(() => { queued = false; label() })
    })
    observer.observe(document.getElementById('main') || document.body, { childList: true, subtree: true })
    return () => observer.disconnect()
  }, [])
}

export default function Layout() {
  const { user, logout, isStaff } = useAuth()
  useTableLabels()
  const [unread, setUnread] = useState(0)
  const [navOpen, setNavOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    let alive = true
    const load = () => api.get('/notifications')
      .then(({ data }) => alive && setUnread(data.unread)).catch(() => {})
    load()
    const timer = setInterval(load, 60000)
    return () => { alive = false; clearInterval(timer) }
  }, [location.pathname])

  useEffect(() => setNavOpen(false), [location.pathname])

  // Phone menu: Escape closes it, and the page behind does not scroll while it is open
  useEffect(() => {
    if (!navOpen) return undefined
    const esc = (e) => e.key === 'Escape' && setNavOpen(false)
    document.addEventListener('keydown', esc)
    document.body.classList.add('nav-locked')
    return () => { document.removeEventListener('keydown', esc); document.body.classList.remove('nav-locked') }
  }, [navOpen])

  const [confirmLogout, setConfirmLogout] = useState(false)
  const navRef = useRef(null)
  const [indicator, setIndicator] = useState({ left: 0, width: 0, visible: false })

  // Slide the underline to the active page's link.
  useLayoutEffect(() => {
    const place = () => {
      const active = navRef.current?.querySelector('a.active')
      if (!active) return setIndicator((i) => ({ ...i, visible: false }))
      setIndicator({ left: active.offsetLeft, width: active.offsetWidth, visible: true })
    }
    place()
    window.addEventListener('resize', place)
    document.fonts?.ready.then(place)
    return () => window.removeEventListener('resize', place)
  }, [location.pathname])
  const links = [{ to: '/resources', label: 'Resources' }, { to: '/theses', label: 'Thesis library' }]
  if (!isStaff) links.push({ to: '/my-bookings', label: 'My bookings' }, { to: '/announcements', label: 'Announcements' })
  if (isStaff) {
    links.push(
      { to: '/approvals', label: 'Approvals' },
      { to: '/desk', label: 'Service desk' },
      { to: '/manage', label: 'Manage resources' },
      { to: '/analytics', label: 'Analytics' },
      { to: '/announcements', label: 'Announcements' },
      { to: '/users', label: 'Users' },
    )
  }

  // Compact header (menu button) on phones, and on any screen where the links do not fit in one row
  const [compact, setCompact] = useState(() => window.innerWidth <= 900)
  const collapsedAt = useRef(0)
  useLayoutEffect(() => {
    const check = () => {
      const width = window.innerWidth
      if (width <= 900) { setCompact(true); return }
      if (compact) {
        if (width > collapsedAt.current) setCompact(false) // try the full row again; re-checked below
        return
      }
      const nav = navRef.current
      if (nav && nav.scrollWidth > nav.clientWidth + 1) {
        collapsedAt.current = width
        setCompact(true)
      }
    }
    check()
    document.fonts?.ready.then(check)
    window.addEventListener('resize', check)
    // Also re-check when the links themselves change size (web fonts, translated labels)
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(check) : null
    if (ro && navRef.current) {
      ro.observe(navRef.current)
      navRef.current.querySelectorAll('a').forEach((a) => ro.observe(a))
    }
    return () => { window.removeEventListener('resize', check); ro?.disconnect() }
  }, [compact, links.length])
  useEffect(() => { if (!compact) setNavOpen(false) }, [compact])

  return (
    <div className="app">
      <a href="#main" className="skip-link">Skip to content</a>
      <header className={`topbar ${compact ? 'compact' : ''}`}>
        <Link to="/resources" className="brand">
          {/* University logo: frontend/public/unilak-logo.png (falls back to the app icon) */}
          <img src="/unilak-logo.png" alt="UNILAK logo" style={{ height: 36, width: "auto" }}
            onError={(e) => { e.currentTarget.onerror = null; e.currentTarget.src = '/favicon.svg' }} />
          <span className="brand-text">
            <span className="brand-name">Campus Booking</span>
            <span className="brand-sub">UNILAK library and laboratories</span>
          </span>
        </Link>
        <button className="menu-btn" onClick={() => setNavOpen(!navOpen)}
          aria-expanded={navOpen} aria-controls="main-nav" aria-label={navOpen ? 'Close menu' : 'Open menu'}>
          <span /><span /><span />
        </button>
        <nav id="main-nav" className={navOpen ? 'open' : ''} aria-label="Pages" ref={navRef}>
          {links.map((l) => <NavLink key={l.to} to={l.to}>{l.label}</NavLink>)}
          <span className="nav-indicator" aria-hidden="true"
            style={{ transform: `translateX(${indicator.left}px)`, width: indicator.width, opacity: indicator.visible ? 1 : 0 }} />
        </nav>
        {navOpen && <button type="button" className="nav-backdrop" aria-label="Close menu" tabIndex={-1} onClick={() => setNavOpen(false)} />}
        <div className="topbar-right">
          <NotificationBell unread={unread} onRead={() => setUnread(0)} />
          <UserMenu user={user} unread={unread} onLogout={() => setConfirmLogout(true)} />
        </div>
      </header>
      {user.is_suspended && (
        <div className="banner">
          Your booking rights are suspended until {new Date(user.suspended_until).toLocaleString()} because
          your reliability score fell below 50.
        </div>
      )}
      {confirmLogout && (
        <Modal title="Log out?" onClose={() => setConfirmLogout(false)}>
          <p>You will need your email and password to sign in again.</p>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setConfirmLogout(false)} autoFocus>Stay signed in</button>
            <button className="btn btn-danger" onClick={() => { setConfirmLogout(false); logout(); navigate('/login') }}>Log out</button>
          </div>
        </Modal>
      )}
      <main className="content" id="main">
        <div className="page" key={location.pathname}><Outlet /></div>
      </main>
    </div>
  )
}
