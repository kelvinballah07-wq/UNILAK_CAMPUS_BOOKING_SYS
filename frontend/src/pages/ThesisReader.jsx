import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import api, { errorMessage } from '../api'

/**
 * Reads a thesis page by page. Each page arrives from the server as a picture with the reader's
 * name, registration number and the time stamped into it, so there is no text to select and any
 * screenshot or photo shows who took it.
 *
 * For students, three more things make screenshots close to useless:
 *  - Reading window: only a band of a few lines is sharp; the rest of the page is blurred. The
 *    sharp copy of the page is never put on screen whole, so a screenshot holds a few lines at most.
 *  - Pause: on a laptop the page blurs completely when the reader switches window, presses
 *    Print Screen or starts a screenshot shortcut (Windows/Cmd key with Shift).
 *  - Agreement: before the first thesis, the student accepts the reading rules (checked by the server).
 */
const BAND = 0.13            // height of the sharp band, as a share of the page
const BLUR_SCALE = 0.09      // the blurred page is drawn at 9% size, then stretched

export default function ThesisReader() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [thesis, setThesis] = useState(null)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [drawn, setDrawn] = useState(false) // first page on screen yet?
  const [error, setError] = useState('')
  const [agreeing, setAgreeing] = useState(false)
  const [paused, setPaused] = useState(false)
  const canvasRef = useRef(null)
  const pageRef = useRef(null)
  const stageRef = useRef(null)
  const cache = useRef(new Map())          // page number -> ImageBitmap
  const current = useRef(null)             // { sharp, blurred } for the page on screen
  const band = useRef(0.12)                // centre of the sharp band, 0 (top) to 1 (bottom); null = none
  const frame = useRef(0)
  const pausedRef = useRef(false)

  const protect = !!thesis && !thesis.can_manage   // students get the reading window and pause
  const needsAgreement = !!thesis?.agreement_needed

  useEffect(() => {
    api.get(`/theses/${id}`).then(({ data }) => setThesis(data)).catch((err) => setError(errorMessage(err)))
    const bitmaps = cache.current
    return () => { bitmaps.forEach((b) => b.close?.()); bitmaps.clear() }
  }, [id])

  // ---------- drawing ----------

  const paint = useCallback(() => {
    frame.current = 0
    const canvas = canvasRef.current
    const cur = current.current
    if (!canvas || !cur) return
    const ctx = canvas.getContext('2d')
    const { width, height } = canvas
    if (!protect) { ctx.drawImage(cur.sharp, 0, 0); return }
    ctx.drawImage(cur.blurred, 0, 0, width, height)
    if (pausedRef.current || band.current === null) return
    const h = Math.round(height * BAND)
    const top = Math.max(0, Math.min(height - h, Math.round(band.current * height - h / 2)))
    ctx.drawImage(cur.sharp, 0, top, width, h, 0, top, width, h)
    // Thin guides so the reader can see the window
    ctx.fillStyle = 'rgba(37, 99, 235, 0.35)'
    ctx.fillRect(0, top, width, 2)
    ctx.fillRect(0, top + h - 2, width, 2)
  }, [protect])

  const repaint = useCallback(() => {
    if (!frame.current) frame.current = requestAnimationFrame(paint)
  }, [paint])

  const blurredCopy = (bitmap) => {
    // Shrink then stretch: works in every browser, and leaves no readable text
    const small = document.createElement('canvas')
    small.width = Math.max(1, Math.round(bitmap.width * BLUR_SCALE))
    small.height = Math.max(1, Math.round(bitmap.height * BLUR_SCALE))
    const s = small.getContext('2d')
    s.imageSmoothingQuality = 'high'
    s.drawImage(bitmap, 0, 0, small.width, small.height)
    s.fillStyle = 'rgba(255,255,255,0.35)'
    s.fillRect(0, 0, small.width, small.height)
    return small
  }

  const fetchPage = useCallback(async (n) => {
    if (cache.current.has(n)) return cache.current.get(n)
    const { data } = await api.get(`/theses/${id}/pages/${n}`, { responseType: 'blob' })
    const bitmap = await createImageBitmap(data)
    cache.current.set(n, bitmap)
    return bitmap
  }, [id])

  // Draw the current page, then quietly fetch the next one
  useEffect(() => {
    if (!thesis || needsAgreement) return
    let cancelled = false
    setLoading(true)
    fetchPage(page).then((bitmap) => {
      if (cancelled || !canvasRef.current) return
      const canvas = canvasRef.current
      canvas.width = bitmap.width
      canvas.height = bitmap.height
      current.current = { sharp: bitmap, blurred: protect ? blurredCopy(bitmap) : null }
      paint()
      setLoading(false)
      setDrawn(true)
      setError('')
      if (page < thesis.page_count) fetchPage(page + 1).catch(() => {})
    }).catch(async (err) => {
      if (cancelled) return
      setLoading(false)
      // The error body is a Blob because pages are requested as pictures
      let code = null
      try { code = JSON.parse(await err.response?.data?.text?.())?.code } catch { /* not JSON */ }
      if (code === 'agreement_required') setThesis((t) => ({ ...t, agreement_needed: true }))
      else setError(errorMessage(err))
    })
    return () => { cancelled = true }
  }, [thesis, needsAgreement, page, fetchPage, paint, protect])

  const go = useCallback((delta) => {
    setPage((p) => Math.min(Math.max(1, p + delta), thesis?.page_count || 1))
  }, [thesis])

  // ---------- reading window: follows the mouse; on phones, the middle of the screen ----------

  const moveBandTo = (clientY) => {
    const rect = pageRef.current?.getBoundingClientRect()
    if (!rect || !rect.height) return
    band.current = Math.min(1, Math.max(0, (clientY - rect.top) / rect.height))
    repaint()
  }
  const onPointerMove = (e) => { if (protect && e.pointerType === 'mouse') moveBandTo(e.clientY) }
  const onPointerLeave = (e) => { if (protect && e.pointerType === 'mouse') { band.current = null; repaint() } }
  const onPointerDown = (e) => {
    if (!protect) return
    if (pausedRef.current) { resume(); return }
    moveBandTo(e.clientY) // a tap on a phone moves the window there
  }

  // When the page is taller than the screen (phones), the window stays in the middle as you scroll
  useEffect(() => {
    const stage = stageRef.current
    if (!protect || !stage) return
    const onScroll = () => {
      const pageEl = pageRef.current
      if (!pageEl || pageEl.offsetHeight <= stage.clientHeight) return
      const middle = stage.getBoundingClientRect().top + stage.clientHeight * 0.45
      moveBandTo(middle)
    }
    stage.addEventListener('scroll', onScroll, { passive: true })
    return () => stage.removeEventListener('scroll', onScroll)
  }, [protect]) // eslint-disable-line react-hooks/exhaustive-deps

  // ---------- pause: blur everything when a screenshot may be coming ----------

  const pause = useCallback(() => {
    if (!protect || pausedRef.current) return
    pausedRef.current = true
    setPaused(true)
    paint()
  }, [protect, paint])

  const resume = useCallback(() => {
    pausedRef.current = false
    setPaused(false)
    repaint()
  }, [repaint])

  useEffect(() => {
    if (!protect) return
    let releaseTimer = 0
    const onBlur = () => pause()
    const onVisibility = () => { if (document.hidden) pause() }
    const onKeyDown = (e) => {
      // Windows key or Cmd, with or without Shift: the start of Win+Shift+S and Cmd+Shift+3/4/5
      if (e.key === 'Meta' || e.key === 'OS' || (e.shiftKey && (e.metaKey || e.key === 'Meta'))) {
        clearTimeout(releaseTimer)
        pause()
      }
    }
    const onKeyUp = (e) => {
      if (e.key === 'PrintScreen') {
        pause()
        // Print Screen copies the screen to the clipboard: replace it with a note
        navigator.clipboard?.writeText?.('Thesis pages cannot be copied.').catch(() => {})
      }
      if (e.key === 'Meta' || e.key === 'OS') {
        releaseTimer = setTimeout(() => { if (document.hasFocus()) resume() }, 1200)
      }
    }
    window.addEventListener('blur', onBlur)
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('keydown', onKeyDown, true)
    window.addEventListener('keyup', onKeyUp, true)
    return () => {
      clearTimeout(releaseTimer)
      window.removeEventListener('blur', onBlur)
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('keydown', onKeyDown, true)
      window.removeEventListener('keyup', onKeyUp, true)
    }
  }, [protect, pause, resume])

  // Keyboard: arrows turn pages and move the window; copy, save, print and select-all are blocked
  useEffect(() => {
    const onKey = (e) => {
      const k = e.key.toLowerCase()
      if ((e.ctrlKey || e.metaKey) && ['c', 's', 'p', 'a', 'x'].includes(k)) { e.preventDefault(); return }
      if (k === 'arrowright' || k === 'pagedown') go(1)
      if (k === 'arrowleft' || k === 'pageup') go(-1)
      if (protect && (k === 'arrowdown' || k === 'arrowup')) {
        e.preventDefault()
        band.current = Math.min(1, Math.max(0, (band.current ?? 0.12) + (k === 'arrowdown' ? 0.06 : -0.06)))
        repaint()
      }
    }
    const block = (e) => e.preventDefault()
    window.addEventListener('keydown', onKey)
    document.addEventListener('copy', block)
    document.body.classList.add('reading')
    return () => {
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('copy', block)
      document.body.classList.remove('reading')
    }
  }, [go, protect, repaint])

  // Start each new page with the window at the top
  useEffect(() => { band.current = 0.12; repaint() }, [page, repaint])

  // ---------- reading agreement ----------

  const accept = async () => {
    setAgreeing(true)
    try {
      await api.post('/theses/agreement')
      setThesis((t) => ({ ...t, agreement_needed: false }))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setAgreeing(false)
    }
  }

  return (
    <div className="reader" onContextMenu={(e) => e.preventDefault()} onDragStart={(e) => e.preventDefault()}>
      <header className="reader-bar">
        <Link to={`/theses/${id}`} className="reader-close" aria-label="Close the reader">×</Link>
        <h1>{thesis?.title || 'Thesis'}</h1>
      </header>
      <main className="reader-stage" ref={stageRef}>
        {error ? <p className="reader-error">{error}</p> : needsAgreement ? (
          <Agreement text={thesis.agreement_text} busy={agreeing} onAccept={accept} onCancel={() => navigate(`/theses/${id}`)} />
        ) : (
          <div ref={pageRef}
            className={`reader-page ${loading ? 'is-loading' : ''} ${drawn ? '' : 'is-first'} ${protect ? 'is-protected' : ''}`}
            onPointerMove={onPointerMove} onPointerLeave={onPointerLeave} onPointerDown={onPointerDown}>
            {!drawn && (
              <div className="reader-sheet" role="status" aria-label="Loading page">
                <span className="bone" style={{ width: '55%', height: 18 }} />
                {[92, 100, 96, 100, 70, 0, 100, 94, 100, 88, 60, 0, 100, 97, 100, 80].map((w, i) =>
                  w ? <span key={i} className="bone" style={{ width: `${w}%`, height: 9 }} /> : <span key={i} className="sheet-gap" />)}
              </div>
            )}
            <canvas ref={canvasRef} aria-label={`Page ${page} of ${thesis?.page_count || ''}`} />
            {loading && drawn && <span className="reader-shimmer" role="status" aria-label="Loading page" />}
            {paused && (
              <button type="button" className="reader-paused" onClick={resume}>
                <strong>Reading paused</strong>
                <span>Click or tap the page to continue.</span>
              </button>
            )}
          </div>
        )}
      </main>
      <footer className="reader-nav">
        <button type="button" className="btn btn-ghost" onClick={() => go(-1)} disabled={page <= 1}>Previous</button>
        <span>
          Page {page} of {thesis?.page_count || '…'}
          {protect && <span className="reader-hint"> · Move the mouse or tap to read a line</span>}
        </span>
        <button type="button" className="btn btn-primary" onClick={() => go(1)} disabled={!thesis || page >= thesis.page_count}>Next</button>
      </footer>
      <p className="reader-print-note">This thesis can only be read on screen.</p>
    </div>
  )
}

function Agreement({ text, busy, onAccept, onCancel }) {
  const [checked, setChecked] = useState(false)
  return (
    <div className="reader-agreement" role="dialog" aria-modal="true" aria-labelledby="agree-title">
      <h2 id="agree-title">Before you read</h2>
      <p>{text}</p>
      <label className="check">
        <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
        I have read and accept these rules.
      </label>
      <div className="reader-agreement-actions">
        <button type="button" className="btn btn-ghost" onClick={onCancel}>Go back</button>
        <button type="button" className="btn btn-primary" disabled={!checked || busy} onClick={onAccept}>
          {busy ? 'Saving…' : 'Accept and read'}
        </button>
      </div>
    </div>
  )
}
