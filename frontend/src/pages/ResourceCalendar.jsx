import FullCalendar from '@fullcalendar/react'
import dayGridPlugin from '@fullcalendar/daygrid'
import interactionPlugin from '@fullcalendar/interaction'
import timeGridPlugin from '@fullcalendar/timegrid'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import BookingForm, { draftFrom } from '../components/BookingForm'
import { calendarHours, closureEvents, hoursProblem, hoursSummary, useHours } from '../hours'
import { Alert, Modal, PageHeader, StatusBadge, Skeleton } from '../components/ui'
import { AREA_LABELS, bookingLength, fmtDuration, fmtSlot, TYPE_LABELS } from '../format'

// Colours come from the stylesheet, so they follow the light or dark theme.
const COLORS = {
  mine: { backgroundColor: 'var(--ev-mine-bg)', borderColor: 'var(--ev-mine-bg)', textColor: 'var(--ev-mine-ink)' },
  minePending: { backgroundColor: 'var(--ev-pending-bg)', borderColor: 'var(--ev-pending-border)', textColor: 'var(--ev-pending-ink)' },
  other: { backgroundColor: 'var(--ev-other-bg)', borderColor: 'var(--ev-other-border)', textColor: 'var(--ev-other-ink)' },
  otherPending: { backgroundColor: 'var(--ev-otherp-bg)', borderColor: 'var(--ev-otherp-border)', textColor: 'var(--ev-otherp-ink)' },
}

export default function ResourceCalendar() {
  const { id } = useParams()
  const { user, isStaff, refresh } = useAuth()
  const [resource, setResource] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [draft, setDraft] = useState(null)   // initial values for the booking form
  const [busy, setBusy] = useState(false)
  const [selected, setSelected] = useState(null)
  const [slip, setSlip] = useState(null)
  const calendarRef = useRef(null)
  const hours = useHours()

  useEffect(() => {
    api.get(`/resources/${id}`).then(({ data }) => setResource(data))
      .catch((err) => setError(errorMessage(err)))
  }, [id])

  const loadEvents = useCallback((info, success, failure) => {
    api.get(`/resources/${id}/bookings`, { params: { start: info.startStr, end: info.endStr } })
      .then(({ data }) => success(data.map((b) => {
        // A returned item: shown faded, only up to the time it came back, and never blocks
        if (b.status === 'done' || b.status === 'completed') {
          return { id: String(b.id), title: b.mine ? 'You returned it' : isStaff && b.user ? `${b.user.full_name} (returned)` : 'Returned',
            start: b.start_time, end: b.end_time, ...COLORS.other, classNames: ['ev-done'], extendedProps: b }
        }
        const pending = b.status === 'pending'
        const style = b.mine ? (pending ? COLORS.minePending : COLORS.mine)
          : pending ? COLORS.otherPending : COLORS.other
        let title = b.mine ? 'Your booking' : pending ? 'Requested' : 'Booked'
        if (isStaff && b.user && !b.mine) title = b.user.full_name
        if (pending) title += ' (pending)'
        return { id: String(b.id), title, start: b.start_time, end: b.end_time, ...style,
          extendedProps: b }
      }).filter(Boolean)))
      .catch(failure)
  }, [id, isStaff])

  const refetch = () => calendarRef.current?.getApi().refetchEvents()

  // Bookings plus the desk's closed days (grey). Kept stable so the calendar does not reload.
  const area = resource?.area
  const eventSources = useMemo(() => [loadEvents, closureEvents(hours?.[area])], [loadEvents, hours, area])

  const book = async ({ start, end, purpose }) => {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/bookings', {
        resource_id: Number(id),
        start_time: start.toISOString(),
        end_time: end.toISOString(),
        purpose,
      })
      setSlip(data)
      setDraft(null)
    } catch (err) {
      setError(errorMessage(err))
      setDraft(null)
    } finally {
      setBusy(false)
      refetch()
      refresh()
    }
  }

  if (!resource) return error ? <Alert>{error}</Alert> : <Skeleton variant="calendar" />
  const schedule = hours?.[resource.area]
  const cal = calendarHours(schedule)
  const bookable = !isStaff && resource.status === 'available' && !user.is_suspended

  return (
    <>
      <p className="crumb"><Link to="/resources">← All resources</Link></p>
      <PageHeader
        title={resource.name}
        subtitle={`${AREA_LABELS[resource.area]} ${TYPE_LABELS[resource.resource_type].toLowerCase()}${resource.location ? `, ${resource.location}` : ''}`}>
        {resource.status !== 'available' && <StatusBadge status={resource.status} />}
      </PageHeader>
      {resource.description && <p className="muted">{resource.description}</p>}
      <div className="info-row">
        <span>Up to <strong>{fmtDuration(resource.max_hours)}</strong> per booking{resource.is_equipment && resource.max_hours >= 24 ? ', in hours or days' : ''}</span>
        <span>{resource.requires_approval ? 'Bookings need staff approval' : 'Bookings are confirmed instantly'}</span>
        {schedule?.set && <span>{resource.area === 'laboratory' ? 'Laboratory' : 'Library'} desk open {hoursSummary(schedule)}</span>}
        {resource.is_equipment && <span>Collected at the desk from 15 min before the start; not collected within 30 min counts as a no-show</span>}
      </div>
      <Alert kind="success" onClose={() => setNotice('')}>{notice}</Alert>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {isStaff && (
        <Alert kind="info">Staff view: you can see every booking here. Students book; you approve requests on the Approvals page.</Alert>
      )}
      {!bookable && !isStaff && (
        <Alert kind="warn">
          {user.is_suspended ? 'Your booking rights are suspended.'
            : 'This resource cannot be booked right now.'}
        </Alert>
      )}
      <div className="legend">
        {!isStaff && <span><i style={{ background: COLORS.mine.backgroundColor }} />Your booking</span>}
        {!isStaff && <span><i style={{ background: COLORS.minePending.backgroundColor, borderColor: COLORS.minePending.borderColor }} />Your request (pending)</span>}
        <span><i style={{ background: COLORS.other.backgroundColor }} />{isStaff ? 'Booked' : 'Taken'}</span>
        {isStaff && <span><i style={{ background: COLORS.otherPending.backgroundColor, borderColor: COLORS.otherPending.borderColor }} />Waiting for approval</span>}
        {bookable && <span className="muted">Click a free time on the calendar, or use the button.</span>}
      </div>

      <div className="calendar-wrap">
        <FullCalendar
          ref={calendarRef}
          plugins={[timeGridPlugin, dayGridPlugin, interactionPlugin]}
          initialView={window.innerWidth < 700 ? 'timeGridDay' : 'timeGridWeek'}
          headerToolbar={{ left: 'prev,next today', center: 'title', right: 'timeGridDay,timeGridWeek,dayGridMonth' }}
          buttonText={{ today: 'Today', day: 'Day', week: 'Week', month: 'Month' }}
          slotMinTime={cal.slotMinTime}
          slotMaxTime={cal.slotMaxTime}
          businessHours={cal.businessHours}
          allDaySlot={false}
          nowIndicator
          height="auto"
          firstDay={1}
          selectable={bookable}
          selectMirror
          // Only returned bookings can be selected over; everything else holds its time
          selectOverlap={(event) => ['done', 'completed'].includes(event.extendedProps?.status)}
          selectAllow={(info) => (info.allDay
            ? info.end > new Date() // a day in month view; the form sets the time and length
            : info.start >= new Date() && (info.end - info.start) <= resource.max_hours * 3600000
              && !hoursProblem(schedule, resource.area, info.start, info.end))}
          select={(info) => {
            setDraft(draftFrom(resource, info.start, info.end, info.allDay))
            calendarRef.current.getApi().unselect()
          }}
          eventSources={eventSources}
          eventClick={(info) => {
            const b = info.event.extendedProps
            if (b.mine || isStaff) setSelected(b)
          }}
        />
      </div>
      
      <br>
      <div>
      {bookable && (
          <button className="btn btn-primary btn-small legend-action" onClick={() => setDraft(draftFrom(resource))}>
            Book {resource.is_equipment ? 'this item' : 'a time'}
          </button>
        )}
      </div>
      </br>

      {draft && (
        <BookingForm resource={resource} initial={draft} busy={busy} schedule={schedule}
          onCancel={() => setDraft(null)} onSubmit={book} />
      )}

      {slip && (
        <Modal title={slip.status === 'pending' ? 'Request sent' : 'Booking confirmed'} onClose={() => setSlip(null)} className="slip-modal">
          <div className="slip">
            <span className={`stamp ${slip.status === 'pending' ? 'stamp-pending' : ''}`} aria-hidden="true">
              {slip.status === 'pending' ? 'Requested' : 'Booked'}
            </span>
            <dl>
              <div><dt>Resource</dt><dd>{slip.resource_name}</dd></div>
              <div><dt>When</dt><dd>{fmtSlot(slip.start_time, slip.end_time)}</dd></div>
              <div><dt>For</dt><dd>{bookingLength(slip.start_time, slip.end_time)}</dd></div>
              {slip.purpose && <div><dt>Purpose</dt><dd>{slip.purpose}</dd></div>}
              <div><dt>Booking no.</dt><dd>#{String(slip.id).padStart(5, '0')}</dd></div>
            </dl>
            <p className="small">
              {slip.status === 'pending'
                ? 'Staff will approve or reject this request. You will get a notification either way.'
                : resource.is_equipment
                  ? 'Collect the item at the desk from 15 minutes before your start time. Staff will scan its QR code.'
                  : 'The slot is yours. Cancel it from My bookings if your plans change.'}
            </p>
          </div>
          <div className="modal-actions">
            <Link to="/my-bookings" className="btn btn-ghost">My bookings</Link>
            <button className="btn btn-primary" onClick={() => setSlip(null)}>Done</button>
          </div>
        </Modal>
      )}

      {selected && (
        <Modal title="Booking details" onClose={() => setSelected(null)}>
          <p>{fmtSlot(selected.start_time, selected.end_time)} <span className="muted">({bookingLength(selected.start_time, selected.end_time)})</span></p>
          <p><StatusBadge status={selected.status} overdue={selected.is_overdue} /></p>
          {selected.user && !selected.mine && <p>Booked by {selected.user.full_name} ({selected.user.reg_number || 'no reg. number'})</p>}
          {selected.purpose && <p className="muted">Purpose: {selected.purpose}</p>}
          <div className="modal-actions">
            {['pending', 'approved'].includes(selected.status) && (
              <button className="btn btn-danger" onClick={async () => {
                try {
                  await api.post(`/bookings/${selected.id}/cancel`)
                  setNotice('Booking cancelled.')
                } catch (err) { setError(errorMessage(err)) }
                setSelected(null)
                refetch()
              }}>Cancel booking</button>
            )}
            <button className="btn btn-ghost" onClick={() => setSelected(null)}>Close</button>
          </div>
        </Modal>
      )}
    </>
  )
}
