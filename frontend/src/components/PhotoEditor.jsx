import { useEffect, useRef, useState } from 'react'
import { Bone, Modal } from './ui'

const VIEW = 240 // size of the crop circle on screen, in pixels
const OUTPUT = 320 // size of the saved photo, in pixels

function extension(file) {
  const match = /\.([a-z0-9]+)$/i.exec(file.name)
  return match ? '.' + match[1].toUpperCase() : ''
}

function isTiff(file) {
  return /image\/tiff/i.test(file.type) || /\.tiff?$/i.test(file.name)
}

/** Chrome, Edge and Firefox cannot open TIFF: decode its first page to a PNG. */
async function tiffToPng(file) {
  const UTIF = (await import('utif2')).default
  const buffer = await file.arrayBuffer()
  const pages = UTIF.decode(buffer)
  UTIF.decodeImage(buffer, pages[0])
  const rgba = UTIF.toRGBA8(pages[0])
  const canvas = document.createElement('canvas')
  canvas.width = pages[0].width
  canvas.height = pages[0].height
  canvas.getContext('2d').putImageData(
    new ImageData(new Uint8ClampedArray(rgba.buffer), pages[0].width, pages[0].height), 0, 0)
  return new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject()), 'image/png'))
}

function isHeic(file) {
  return /image\/hei[cf]/i.test(file.type) || /\.hei[cf]$/i.test(file.name)
}

/**
 * Lets the user position and zoom a photo inside a circle, then returns a
 * square JPEG. Photos are shrunk in the browser, so uploads stay small.
 */
export default function PhotoEditor({ file, onCancel, onSave, busy }) {
  const [img, setImg] = useState(null)
  const [error, setError] = useState('')
  const [zoom, setZoom] = useState(1)
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const drag = useRef(null)

  const [preparing, setPreparing] = useState(false)

  useEffect(() => {
    let cancelled = false
    let url = null
    const open = (blob) => {
      url = URL.createObjectURL(blob)
      const image = new Image()
      image.onload = () => {
        if (cancelled) return
        // Some SVG files have no size of their own; give them one so they can be drawn.
        if (!image.naturalWidth || !image.naturalHeight) { image.width = 512; image.height = 512 }
        setImg(image)
      }
      image.onerror = () => !cancelled && setError(
        `This browser cannot open ${extension(file) || 'this'} files. Save the picture as a JPEG or PNG and try again.`)
      image.src = url
    }
    if (isHeic(file)) {
      // iPhone photos: only Safari opens HEIC, so convert it to JPEG in the browser first.
      setPreparing(true)
      import('heic2any')
        .then(({ default: heic2any }) => heic2any({ blob: file, toType: 'image/jpeg', quality: 0.92 }))
        .then((out) => !cancelled && open(Array.isArray(out) ? out[0] : out))
        .catch(() => !cancelled && open(file)) // Safari can open it directly
        .finally(() => !cancelled && setPreparing(false))
    } else if (isTiff(file)) {
      setPreparing(true)
      tiffToPng(file)
        .then((png) => !cancelled && open(png))
        .catch(() => !cancelled && open(file)) // Safari can open it directly
        .finally(() => !cancelled && setPreparing(false))
    } else {
      open(file)
    }
    return () => { cancelled = true; if (url) URL.revokeObjectURL(url) }
  }, [file])

  // Scale at zoom 1: the photo just covers the circle.
  const natW = img ? (img.naturalWidth || img.width) : 0
  const natH = img ? (img.naturalHeight || img.height) : 0
  const base = img ? VIEW / Math.min(natW, natH) : 1
  const scale = base * zoom
  const w = natW * scale
  const h = natH * scale

  // Keep the circle covered: the photo may not be dragged past its edges.
  const clamp = (o, z = zoom) => {
    if (!img) return o
    const s = base * z
    const maxX = Math.max(0, (natW * s - VIEW) / 2)
    const maxY = Math.max(0, (natH * s - VIEW) / 2)
    return { x: Math.min(maxX, Math.max(-maxX, o.x)), y: Math.min(maxY, Math.max(-maxY, o.y)) }
  }

  const onPointerDown = (e) => {
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { x: e.clientX - offset.x, y: e.clientY - offset.y }
  }
  const onPointerMove = (e) => {
    if (!drag.current) return
    setOffset(clamp({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y }))
  }
  const onPointerUp = () => { drag.current = null }
  const onKeyDown = (e) => {
    const step = e.shiftKey ? 20 : 6
    const moves = { ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }
    if (!moves[e.key]) return
    e.preventDefault()
    setOffset(clamp({ x: offset.x + moves[e.key][0], y: offset.y + moves[e.key][1] }))
  }
  const changeZoom = (z) => { setZoom(z); setOffset((o) => clamp(o, z)) }

  const save = () => {
    const canvas = document.createElement('canvas')
    canvas.width = OUTPUT
    canvas.height = OUTPUT
    const ctx = canvas.getContext('2d')
    ctx.fillStyle = '#ffffff' // transparent PNGs get a white background
    ctx.fillRect(0, 0, OUTPUT, OUTPUT)
    // Which part of the original photo is inside the circle
    const size = VIEW / scale
    const sx = natW / 2 - (VIEW / 2 + offset.x) / scale
    const sy = natH / 2 - (VIEW / 2 + offset.y) / scale
    ctx.imageSmoothingQuality = 'high'
    // Draw the whole picture scaled, then keep the part inside the circle (works for SVG too).
    ctx.drawImage(img, -sx * (OUTPUT / size), -sy * (OUTPUT / size), natW * (OUTPUT / size), natH * (OUTPUT / size))
    canvas.toBlob((blob) => (blob ? onSave(blob) : setError('This picture could not be saved. Try another file.')), 'image/jpeg', 0.88)
  }

  return (
    <Modal title="Position your photo" onClose={onCancel} className="photo-modal">
      {error ? <p className="text-bad">{error}</p> : preparing ? (
        <div className="preparing" role="status" aria-label="Preparing your photo"><Bone w={VIEW} h={VIEW} round className="sk-center" /><Bone w="60%" h={8} className="sk-center" /><p className="muted small center">Preparing your photo…</p></div>
      ) : (
        <>
          <p className="muted small">Drag the photo to move it. Use the slider to zoom.</p>
          <div className="crop" style={{ width: VIEW, height: VIEW }} tabIndex={0}
            role="application" aria-label="Photo position. Use the arrow keys to move it."
            onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp} onKeyDown={onKeyDown}>
            {img && (
              <img src={img.src} alt="" draggable="false"
                style={{ width: w, height: h, transform: `translate(calc(-50% + ${offset.x}px), calc(-50% + ${offset.y}px))` }} />
            )}
          </div>
          <label className="zoom">
            <span>Zoom</span>
            <input type="range" min="1" max="3" step="0.01" value={zoom} disabled={!img}
              onChange={(e) => changeZoom(Number(e.target.value))} />
          </label>
        </>
      )}
      <div className="modal-actions">
        <button className="btn btn-ghost" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" onClick={save} disabled={!img || busy || !!error}>
          {busy ? 'Saving…' : 'Save photo'}
        </button>
      </div>
    </Modal>
  )
}
