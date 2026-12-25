import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import api, { errorMessage } from '../api'
import useCountUp from '../useCountUp'
import useTheme, { cssVar } from '../useTheme'
import { Alert, Avatar, Empty, Modal, PageHeader, StatusBadge, Skeleton } from '../components/ui'
import { AREA_LABELS, bookingLength, fmtSlot, scopeNote, STATUS_LABELS } from '../format'
import { useAuth } from '../auth'

// One series per chart, so one hue; text stays in text colours.

function Stat({ label, value, note, suffix = '', onClick }) {
  const shown = useCountUp(value)
  const body = (
    <>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{shown}{value === '—' ? '' : suffix}</span>
      {note && <span className="stat-note">{note}</span>}
    </>
  )
  // A tile with onClick opens the list behind it, like clicking a bar.
  return onClick
    ? <button type="button" className="stat stat-link" onClick={onClick}>{body}</button>
    : <div className="stat">{body}</div>
}

function ChartTooltip({ active, payload, label, unit, labelFormat, hint }) {
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tip">
      <div className="muted small">{labelFormat ? labelFormat(label) : label}</div>
      <strong>{payload[0].value}{unit}</strong>
      {hint && payload[0].value > 0 && <div className="muted small">Click to see who</div>}
    </div>
  )
}

const hourLabel = (h) => `${String(h).padStart(2, '0')}:00`
const hourRange = (h) => `${hourLabel(h)}–${String(h).padStart(2, '0')}:59`

/** Index of the bar under the pointer, from a recharts chart click. */
const clickedIndex = (state) => {
  const i = Number(state?.activeTooltipIndex ?? state?.activeIndex)
  return Number.isInteger(i) && i >= 0 ? i : null
}

/**
 * Pop-up listing the bookings behind one bar: who booked, what they booked, and when.
 * `filter` is sent to /analytics/bookings, e.g. { hour: 6 } or { resource_id: 3 }.
 */
const UPCOMING_FILTER = { upcoming: 1 } // stable object, so the pop-up loads once

function BarDetails({ title, subtitle, filter, days, onClose, empty }) {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.get('/analytics/bookings', { params: { days, tz_offset: new Date().getTimezoneOffset(), ...filter } })
      .then(({ data }) => setRows(data.items))
      .catch((err) => setError(errorMessage(err)))
  }, [days, filter])

  const students = rows ? new Set(rows.map((r) => r.user?.id)).size : 0
  const perItem = rows ? Object.entries(rows.reduce((acc, r) => ({ ...acc, [r.resource_name]: (acc[r.resource_name] || 0) + 1 }), {}))
    .sort((a, b) => b[1] - a[1]) : []

  return (
    <Modal title={title} onClose={onClose} wide className="bar-details">
      <p className="muted">{subtitle}</p>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {rows === null && !error ? <Skeleton rows={5} variant="table" cols={4} /> : rows && rows.length === 0 ? (
        <Empty>{empty || `No bookings here in the last ${days} days.`}</Empty>
      ) : rows && (
        <>
          <div className="bar-summary">
            <span><strong>{rows.length}</strong> booking{rows.length === 1 ? '' : 's'}</span>
            <span><strong>{students}</strong> student{students === 1 ? '' : 's'}</span>
            <span className="bar-items">
              {perItem.map(([name, n]) => <span key={name} className="length-tag">{name} × {n}</span>)}
            </span>
          </div>
          <div className="table-wrap"><table>
            <thead><tr><th>Student</th><th>Equipment / resource</th><th>When</th><th>Length</th><th>Status</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>
                    <div className="person">
                      <Avatar user={r.user} size={32} />
                      <div><strong>{r.user?.full_name}</strong><div className="muted small">{r.user?.reg_number || 'no reg. number'}</div></div>
                    </div>
                  </td>
                  <td>{r.resource_name}<div className="muted small">{AREA_LABELS[r.resource_area]}</div></td>
                  <td>{fmtSlot(r.start_time, r.end_time)}</td>
                  <td>{bookingLength(r.start_time, r.end_time)}</td>
                  <td><StatusBadge status={r.status} /></td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </>
      )}
      <div className="modal-actions"><button className="btn btn-primary" onClick={onClose}>Close</button></div>
    </Modal>
  )
}

export default function Analytics() {
  useTheme() // re-render the charts when the theme changes
  // Chart colours are read from the stylesheet, so they change with the theme.
  const SERIES = cssVar('--blue')
  const GRID = cssVar('--chart-grid')
  const CURSOR = cssVar('--chart-cursor')
  const AXIS = { fontSize: 12, fill: cssVar('--muted') }
  const [days, setDays] = useState(30)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [checks, setChecks] = useState('')
  const [details, setDetails] = useState(null) // { title, subtitle, filter } for the clicked bar
  const { user } = useAuth()

  useEffect(() => {
    api.get('/analytics/summary', { params: { days, tz_offset: new Date().getTimezoneOffset() } })
      .then(({ data: d }) => setData(d))
      .catch((err) => setError(errorMessage(err)))
  }, [days])

  // Downloads: the CSV comes from the server with the same area and period as the page
  const download = async (kind) => {
    try {
      const res = await api.get('/analytics/report.csv', {
        params: { kind, days, tz_offset: new Date().getTimezoneOffset() }, responseType: 'blob' })
      const name = /filename="([^"]+)"/.exec(res.headers['content-disposition'] || '')?.[1] || `${kind}.csv`
      const url = URL.createObjectURL(res.data)
      const a = Object.assign(document.createElement('a'), { href: url, download: name })
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) { setError(errorMessage(err)) }
  }
  const printReport = () => {
    // Open the resource table so it is on paper too, then let the browser print or save as PDF
    document.querySelectorAll('.table-toggle').forEach((d) => { d.open = true })
    // Paper is white: print in the light theme, then put the person's theme back
    const root = document.documentElement
    const theme = root.dataset.theme
    root.dataset.theme = 'light'
    window.dispatchEvent(new CustomEvent('themechange', { detail: 'light' }))
    const restore = () => {
      root.dataset.theme = theme
      window.dispatchEvent(new CustomEvent('themechange', { detail: theme }))
      window.removeEventListener('afterprint', restore)
    }
    window.addEventListener('afterprint', restore)
    setTimeout(() => window.print(), 250)
  }

  const runChecks = async () => {
    try {
      const { data: s } = await api.post('/admin/run-checks')
      setChecks(`Checks done: ${s.no_shows} no-shows, ${s.overdue_alerts} overdue alerts, ${s.flagged} items flagged, ${s.suspensions_ended} suspensions ended.`)
    } catch (err) { setError(errorMessage(err)) }
  }

  if (!data) return error ? <Alert>{error}</Alert> : <Skeleton variant="stats" />
  const t = data.totals
  const hours = data.by_hour.filter((h) => h.hour >= 6 && h.hour <= 22)
  const statuses = Object.entries(data.by_status)
    .map(([status, count]) => ({ key: status, status: STATUS_LABELS[status] || status, count }))
    .sort((a, b) => b.count - a.count)
  const topUse = data.utilization.slice(0, 8).map((u) => ({ ...u, label: u.name }))

  return (
    <>
      <PageHeader title="Analytics" subtitle={`${scopeNote(user)}, last ${days} days. Click a bar to see the students and equipment behind it.`}>
        <div className="segmented" role="group" aria-label="Period">
          {[7, 30, 90].map((d) => (
            <button key={d} className={days === d ? 'active' : ''} onClick={() => setDays(d)}>{d} days</button>
          ))}
        </div>
        <details className="export-menu">
          <summary className="btn btn-ghost">Export report</summary>
          <div className="export-list" role="menu">
            <button role="menuitem" onClick={(e) => { e.currentTarget.closest('details').open = false; download('bookings') }}>
              Bookings <span className="muted small">CSV for Excel, one row per booking</span></button>
            <button role="menuitem" onClick={(e) => { e.currentTarget.closest('details').open = false; download('resources') }}>
              Resource summary <span className="muted small">CSV, one row per resource</span></button>
            <button role="menuitem" onClick={(e) => { e.currentTarget.closest('details').open = false; printReport() }}>
              Print or save as PDF <span className="muted small">This page as a report</span></button>
          </div>
        </details>
        <button className="btn btn-ghost" onClick={runChecks}>Run checks now</button>
      </PageHeader>
      <div className="print-only report-head">
        <strong>UNILAK Campus Booking: usage report</strong>
        <span>{scopeNote(user)}, last {days} days ({new Date(Date.now() - days * 86400000).toLocaleDateString()} to {new Date().toLocaleDateString()}).
          Printed {new Date().toLocaleString()} by {user.full_name}.</span>
      </div>
      <Alert kind="success" onClose={() => setChecks('')}>{checks}</Alert>
      <Alert onClose={() => setError('')}>{error}</Alert>

      <div className="stats stagger">
        <Stat label="Bookings" value={t.bookings} note={Object.entries(data.by_area).map(([a, c]) => `${AREA_LABELS[a]} ${c}`).join(', ') || 'none yet'} />
        <Stat label="On-time returns" value={t.on_time_rate_pct == null ? '—' : t.on_time_rate_pct} suffix="%"
          note={`${t.late_returns} late of ${t.returns} returns${t.late_returns ? `, avg ${t.avg_minutes_late} min late` : ''}`} />
        <Stat label="No-shows" value={t.no_shows} note="equipment not collected" />
        <Stat label="Items out now" value={t.items_out_now} />
        <Stat label="Flagged for maintenance" value={t.flagged_now} note={`${t.downtime_hours} h downtime in period`} />
        <Stat label="Suspended students" value={t.suspended_students} note={`${t.low_score_students} with score below 70`} />
        <Stat label="Damaged returns" value={t.damaged_returns} note="damaged or missing parts at return" />
        <Stat label="Waiting-list requests" value={t.waitlist_requests} note="students who wanted a taken time" />
        <Stat label="Upcoming bookings" value={t.upcoming ?? 0}
          note={`next ${t.upcoming_days ?? 7} days${t.upcoming_pending ? `, ${t.upcoming_pending} waiting for approval` : ''}`}
          onClick={() => setDetails({
            title: 'Upcoming bookings',
            subtitle: `Approved or waiting for approval, starting in the next ${t.upcoming_days ?? 7} days.`,
            filter: UPCOMING_FILTER,
            empty: `Nothing booked for the next ${t.upcoming_days ?? 7} days.`,
          })} />
      </div>

      <div className="chart-grid">
        <section className="panel">
          <h2>When bookings start</h2>
          <p className="muted small">Bookings by hour of day, your local time. Click a bar to see who booked what.</p>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={hours} margin={{ top: 8, right: 8, left: -16, bottom: 0 }} barCategoryGap={2} className="clickable-chart"
              onClick={(state) => {
                const i = clickedIndex(state)
                if (i === null || !hours[i]) return
                const h = hours[i].hour
                setDetails({ title: `Bookings starting ${hourRange(h)}`, filter: { hour: h },
                  subtitle: `Bookings that started between ${hourRange(h)} (your local time) in the last ${days} days.` })
              }}>
              <CartesianGrid vertical={false} stroke={GRID} />
              <XAxis dataKey="hour" tickFormatter={hourLabel} tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} interval={1} />
              <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fill: CURSOR }} content={<ChartTooltip unit=" bookings" labelFormat={hourLabel} hint />} />
              <Bar dataKey="bookings" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={28} />
            </BarChart>
          </ResponsiveContainer>
        </section>

        <section className="panel">
          <h2>Bookings by status</h2>
          <p className="muted small">Includes rejected, cancelled and no-show bookings.</p>
          {statuses.length === 0 ? <p className="muted">No bookings in this period.</p> : (
            <ResponsiveContainer width="100%" height={Math.max(120, statuses.length * 34 + 20)}>
              <BarChart data={statuses} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 0 }} barCategoryGap={4} className="clickable-chart"
                onClick={(state) => {
                  const i = clickedIndex(state)
                  if (i === null || !statuses[i]) return
                  setDetails({ title: statuses[i].status, filter: { status: statuses[i].key },
                    subtitle: `Bookings with this status that started in the last ${days} days.` })
                }}>
                <CartesianGrid horizontal={false} stroke={GRID} />
                <XAxis type="number" allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
                <YAxis type="category" dataKey="status" tick={AXIS} tickLine={false} axisLine={false} width={150} />
                <Tooltip cursor={{ fill: CURSOR }} content={<ChartTooltip unit=" bookings" hint />} />
                <Bar dataKey="count" fill={SERIES} radius={[0, 4, 4, 0]} maxBarSize={22} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </section>
      </div>

      <section className="panel">
        <h2>Most used resources</h2>
        <p className="muted small">Utilization = booked hours ÷ the desk's opening hours in the period
          ({Object.entries(data.open_hours_in_period || {}).filter(([a]) => !data.area || a === data.area)
            .map(([a, h]) => `${AREA_LABELS[a]} ${h} h`).join(', ')}). Click a bar to see who booked it.</p>
        <ResponsiveContainer width="100%" height={Math.max(140, topUse.length * 34 + 20)}>
          <BarChart data={topUse} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 0 }} barCategoryGap={4} className="clickable-chart"
            onClick={(state) => {
              const i = clickedIndex(state)
              if (i === null || !topUse[i]) return
              setDetails({ title: topUse[i].name, filter: { resource_id: topUse[i].resource_id },
                subtitle: `Everyone who booked ${topUse[i].name} in the last ${days} days.` })
            }}>
            <CartesianGrid horizontal={false} stroke={GRID} />
            <XAxis type="number" unit="%" tick={AXIS} tickLine={false} axisLine={false} domain={[0, (max) => Math.max(10, Math.ceil(max / 10) * 10)]} />
            <YAxis type="category" dataKey="label" tick={AXIS} tickLine={false} axisLine={false} width={170} />
            <Tooltip cursor={{ fill: CURSOR }} content={<ChartTooltip unit="% utilization" hint />} />
            <Bar dataKey="utilization_pct" fill={SERIES} radius={[0, 4, 4, 0]} maxBarSize={22} />
          </BarChart>
        </ResponsiveContainer>

        <details className="table-toggle">
          <summary>Show all resources as a table</summary>
          <div className="table-wrap"><table>
            <thead><tr><th>Resource</th><th>Area</th><th>Status</th><th className="num">Bookings</th><th className="num">Booked h</th><th className="num">Actually used h</th><th className="num">Utilization</th><th className="num">No-shows</th><th className="num">Late</th><th className="num">Damaged</th><th className="num">Waiting list</th></tr></thead>
            <tbody>
              {data.utilization.map((u) => (
                <tr key={u.resource_id}>
                  <td><button type="button" className="table-link" onClick={() => setDetails({ title: u.name, filter: { resource_id: u.resource_id },
                    subtitle: `Everyone who booked ${u.name} in the last ${days} days.` })}>{u.name}</button></td><td>{AREA_LABELS[u.area]}</td><td><StatusBadge status={u.status} /></td>
                  <td className="num">{u.bookings}</td>
                  <td className="num">{u.booked_hours}</td>
                  <td className="num">{u.used_hours ?? '—'}</td>
                  <td className="num">{u.utilization_pct}%</td>
                  <td className="num">{u.no_shows}</td>
                  <td className="num">{u.late_returns}</td>
                  <td className="num">{u.damaged_returns}</td>
                  <td className="num">{u.waitlist_requests}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </details>
      </section>
      {details && <BarDetails {...details} days={days} onClose={() => setDetails(null)} />}
    </>
  )
}
