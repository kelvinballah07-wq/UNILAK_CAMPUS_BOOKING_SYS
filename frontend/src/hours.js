import { useEffect, useState } from 'react'
import api from './api'

// Opening hours of the library and laboratory desks, loaded once per visit.
// The server checks every booking too; these helpers just give instant feedback.

let cache = null
export function loadHours(force = false) {
  if (!cache || force) cache = api.get('/hours').then(({ data }) => data).catch(() => { cache = null; return null })
  return cache
}

export function useHours() {
  const [hours, setHours] = useState(null)
  useEffect(() => { let live = true; loadHours().then((h) => live && setHours(h)); return () => { live = false } }, [])
  return hours
}

export const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const AREA = { library: 'library', laboratory: 'laboratory' }

// Our weekdays start at Monday = 0; JavaScript's getDay() starts at Sunday = 0.
const ourDay = (date) => (date.getDay() + 6) % 7
const minutes = (hhmm) => { const [h, m] = hhmm.split(':').map(Number); return h * 60 + m }
const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

function closureOn(schedule, date) {
  const day = isoDate(date)
  return schedule.closures.find((c) => c.start_date <= day && day <= c.end_date)
}

/** Why a booking from start to end is outside opening hours, or '' when it fits. */
export function hoursProblem(schedule, area, start, end) {
  if (!schedule) return ''
  const place = AREA[area]
  for (const moment of [start, end]) {
    const c = closureOn(schedule, moment)
    if (c) return `The ${place} is closed on ${moment.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })} (${c.reason}). Choose another day.`
  }
  if (!schedule.set) return ''
  const s = schedule.weekly[ourDay(start)]
  if (s.closed) return `The ${place} is closed on ${DAY_NAMES[ourDay(start)]}s. Choose another day.`
  const sm = start.getHours() * 60 + start.getMinutes()
  if (sm < minutes(s.opens) || sm >= minutes(s.closes)) {
    return `The ${place} is open ${s.opens}–${s.closes} on ${DAY_NAMES[ourDay(start)]}s. Start inside opening hours.`
  }
  const e = schedule.weekly[ourDay(end)]
  const multi = start.toDateString() !== end.toDateString()
  if (e.closed) return `The ${place} is closed on ${DAY_NAMES[ourDay(end)]}s, so the item could not be returned then. Choose a different length.`
  const em = end.getHours() * 60 + end.getMinutes()
  if (em <= minutes(e.opens) || em > minutes(e.closes)) {
    return multi
      ? `Items must be returned while the ${place} is open (${e.opens}–${e.closes} on ${DAY_NAMES[ourDay(end)]}s). Change the start time or length.`
      : `The ${place} closes at ${e.closes} on ${DAY_NAMES[ourDay(end)]}s. Choose a shorter time.`
  }
  return ''
}

/** "Mon–Fri 08:00–18:00 · Sat 08:00–13:00 · closed Sun" style summary, grouping equal days. */
export function hoursSummary(schedule) {
  if (!schedule?.set) return ''
  const groups = []
  schedule.weekly.forEach((d, i) => {
    const key = d.closed ? 'closed' : `${d.opens}–${d.closes}`
    const last = groups[groups.length - 1]
    if (last && last.key === key && last.to === i - 1) last.to = i
    else groups.push({ key, from: i, to: i })
  })
  return groups.map((g) => {
    const days = g.from === g.to ? SHORT[g.from] : `${SHORT[g.from]}–${SHORT[g.to]}`
    return g.key === 'closed' ? `closed ${days}` : `${days} ${g.key}`
  }).join(', ')
}

/** FullCalendar settings: shaded opening hours, and the visible time range. */
export function calendarHours(schedule) {
  if (!schedule?.set) return { businessHours: false, slotMinTime: '07:00:00', slotMaxTime: '22:00:00' }
  const open = schedule.weekly.filter((d) => !d.closed)
  const businessHours = open.map((d) => ({
    daysOfWeek: [(d.weekday + 1) % 7], startTime: d.opens, endTime: d.closes,
  }))
  const min = open.length ? open.map((d) => d.opens).sort()[0] : '07:00'
  const max = open.length ? open.map((d) => d.closes).sort().slice(-1)[0] : '22:00'
  return { businessHours, slotMinTime: `${min}:00`, slotMaxTime: `${max}:00` }
}

/** Closed days drawn on the calendar as grey background blocks. */
export function closureEvents(schedule) {
  return (schedule?.closures || []).map((c) => {
    const end = new Date(`${c.end_date}T00:00:00`)
    end.setDate(end.getDate() + 1)
    return {
      // Timed (not all-day) so it shades the time grid, where the all-day row is hidden
      id: `closure-${c.id}`, start: `${c.start_date}T00:00:00`, end: `${isoDate(end)}T00:00:00`, allDay: false,
      display: 'background', classNames: ['closure-bg'], title: `Closed: ${c.reason}`,
    }
  })
}
