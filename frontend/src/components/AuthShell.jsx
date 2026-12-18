// Shared frame for the sign-in, registration and password pages.
// The left panel is the page's one animated moment: a week of slots filling in.
const SLOTS = [
  0, 2, 0, 1, 0,
  2, 0, 0, 2, 1,
  0, 1, 2, 0, 0,
  2, 0, 0, 1, 2,
  0, 2, 1, 0, 0,
  1, 0, 2, 0, 2,
]
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']

export default function AuthShell({ children }) {
  return (
    <div className="auth-page">
      <aside className="auth-art" aria-hidden="true">
        <div className="auth-brand">
          <img src="/favicon.svg" alt="" width="36" height="36" />
          <span>Campus Booking</span>
        </div>
        <div className="week">
          {DAYS.map((d) => <span key={d} className="week-day">{d}</span>)}
          {SLOTS.map((kind, i) => (
            <span key={i} className={`slot slot-${kind}`} style={{ '--i': i }} />
          ))}
        </div>
        <p className="auth-tagline">Library rooms, lab equipment and computers, booked from your phone.</p>
        <p className="auth-foot">
          <span className="motto">Knowledge and Wisdom</span>
          University of Lay Adventists of Kigali
        </p>
      </aside>
      <main className="auth-main">{children}</main>
    </div>
  )
}
