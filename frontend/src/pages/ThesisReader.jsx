import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'

/**
 * Reads a thesis page by page. Each page arrives from the server as a watermarked picture and is
 * drawn on a canvas: there is no text to highlight or copy, no image to save, and printing,
 * right-click and the copy/save shortcuts are blocked. The reader's name is laid over the page,
 * so a photo of the screen shows who took it.
 */
export default function ThesisReader() {
  const { id } = useParams()
  const { user } = useAuth()
  const [thesis, setThesis] = useState(null)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [drawn, setDrawn] = useState(false) // first page on screen yet?
  const [error, setError] = useState('')
  const canvasRef = useRef(null)
  const cache = useRef(new Map()) // page number -> ImageBitmap

  useEffect(() => {
    api.get(`/theses/${id}`).then(({ data }) => setThesis(data)).catch((err) => setError(errorMessage(err)))
    const bitmaps = cache.current
    return () => { bitmaps.forEach((b) => b.close?.()); bitmaps.clear() }
  }, [id])

  const fetchPage = useCallback(async (n) => {
    if (cache.current.has(n)) return cache.current.get(n)
    const { data } = await api.get(`/theses/${id}/pages/${n}`, { responseType: 'blob' })
    const bitmap = await createImageBitmap(data)
    cache.current.set(n, bitmap)
    return bitmap
  }, [id])

  // Draw the current page, then quietly fetch the next one
  useEffect(() => {
    if (!thesis) return
    let cancelled = false
    setLoading(true)
    fetchPage(page).then((bitmap) => {
      if (cancelled || !canvasRef.current) return
      const canvas = canvasRef.current
      canvas.width = bitmap.width
      canvas.height = bitmap.height
      canvas.getContext('2d').drawImage(bitmap, 0, 0)
      setLoading(false)
      setDrawn(true)
      setError('')
      if (page < thesis.page_count) fetchPage(page + 1).catch(() => {})
    }).catch((err) => { if (!cancelled) { setLoading(false); setError(errorMessage(err)) } })
    return () => { cancelled = true }
  }, [thesis, page, fetchPage])

  const go = useCallback((delta) => {
    setPage((p) => Math.min(Math.max(1, p + delta), thesis?.page_count || 1))
  }, [thesis])

  // Keyboard: arrows turn pages; copy, save, print and select-all are blocked
  useEffect(() => {
    const onKey = (e) => {
      const k = e.key.toLowerCase()
      if ((e.ctrlKey || e.metaKey) && ['c', 's', 'p', 'a', 'x'].includes(k)) { e.preventDefault(); return }
      if (k === 'arrowright' || k === 'pagedown') go(1)
      if (k === 'arrowleft' || k === 'pageup') go(-1)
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
  }, [go])

  const mark = `${user?.full_name || ''}${user?.reg_number ? ` · ${user.reg_number}` : ''}`

  return (
    <div className="reader" onContextMenu={(e) => e.preventDefault()} onDragStart={(e) => e.preventDefault()}>
      <header className="reader-bar">
        <Link to={`/theses/${id}`} className="reader-close" aria-label="Close the reader">×</Link>
        <h1>{thesis?.title || 'Thesis'}</h1>
      </header>
      <main className="reader-stage">
        {error ? <p className="reader-error">{error}</p> : (
          <div className={`reader-page ${loading ? 'is-loading' : ''} ${drawn ? '' : 'is-first'}`}>
            {!drawn && (
              <div className="reader-sheet" role="status" aria-label="Loading page">
                <span className="bone" style={{ width: '55%', height: 18 }} />
                {[92, 100, 96, 100, 70, 0, 100, 94, 100, 88, 60, 0, 100, 97, 100, 80].map((w, i) =>
                  w ? <span key={i} className="bone" style={{ width: `${w}%`, height: 9 }} /> : <span key={i} className="sheet-gap" />)}
              </div>
            )}
            <canvas ref={canvasRef} aria-label={`Page ${page} of ${thesis?.page_count || ''}`} />
            <div className="reader-mark" aria-hidden="true">
              {Array.from({ length: 6 }, (_, i) => <span key={i}>{mark}</span>)}
            </div>
            {loading && drawn && <span className="reader-shimmer" role="status" aria-label="Loading page" />}
          </div>
        )}
      </main>
      <footer className="reader-nav">
        <button type="button" className="btn btn-ghost" onClick={() => go(-1)} disabled={page <= 1}>Previous</button>
        <span>Page {page} of {thesis?.page_count || '…'}</span>
        <button type="button" className="btn btn-primary" onClick={() => go(1)} disabled={!thesis || page >= thesis.page_count}>Next</button>
      </footer>
      <p className="reader-print-note">This thesis can only be read on screen.</p>
    </div>
  )
}
