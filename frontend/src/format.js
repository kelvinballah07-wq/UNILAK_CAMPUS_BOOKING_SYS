const dateTime = new Intl.DateTimeFormat(undefined, {
  weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
})
const time = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' })
const date = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

export const fmtDateTime = (iso) => (iso ? dateTime.format(new Date(iso)) : '—')
export const fmtTime = (iso) => (iso ? time.format(new Date(iso)) : '—')
export const fmtDate = (iso) => (iso ? date.format(new Date(iso)) : '—')
const sameDay = (a, b) => new Date(a).toDateString() === new Date(b).toDateString()

/** "Mon 21 Dec, 10:00 – 12:00", or with both dates when a loan runs over several days. */
export const fmtSlot = (start, end) => (sameDay(start, end)
  ? `${fmtDateTime(start)} – ${fmtTime(end)}`
  : `${fmtDateTime(start)} – ${fmtDateTime(end)}`)

/** 1 -> "1 hour", 24 -> "1 day", 36 -> "1 day 12 hours", 72 -> "3 days" (same as the server). */
export function fmtDuration(hours) {
  const h = Math.round(hours)
  const days = Math.floor(h / 24)
  const rest = h % 24
  const parts = []
  if (days) parts.push(`${days} day${days === 1 ? '' : 's'}`)
  if (rest || !days) parts.push(`${rest} hour${rest === 1 ? '' : 's'}`)
  return parts.join(' ')
}

/** Length of a booking, e.g. "2 hours" or "3 days". */
export const bookingLength = (start, end) => fmtDuration((new Date(end) - new Date(start)) / 3600000)

export const STATUS_LABELS = {
  pending: 'Waiting for approval',
  approved: 'Approved',
  rejected: 'Rejected',
  cancelled: 'Cancelled',
  checked_out: 'Checked out',
  completed: 'Completed',
  no_show: 'No-show',
  available: 'Available',
  flagged: 'Flagged for maintenance',
  retired: 'Retired',
  booked: 'Booked',
}

export const AREA_LABELS = { library: 'Library', laboratory: 'Laboratory' }
export const TYPE_LABELS = { room: 'Room', computer: 'Computer', equipment: 'Equipment', book: 'Book' }

export function minutesText(min) {
  if (min < 60) return `${min} min`
  const h = Math.floor(min / 60)
  const m = min % 60
  if (h < 24) return m ? `${h} h ${m} min` : `${h} h`
  const d = Math.floor(h / 24)
  return `${d} d ${h % 24} h`
}

/** "Library staff", "Laboratory staff", or the role for everyone else. */
export function roleLabel(user) {
  if (user.role === 'staff' && user.department) return `${AREA_LABELS[user.department]} staff`
  if (user.role === 'staff') return 'Staff (library and laboratory)'
  return user.role === 'admin' ? 'Administrator' : 'Student'
}

/** For staff pages: which area's bookings this person handles. */
export function scopeNote(user) {
  if (user.role === 'staff' && user.department) return `${AREA_LABELS[user.department]} only`
  return 'Library and laboratory'
}
