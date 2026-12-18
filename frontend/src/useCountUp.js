import { useEffect, useState } from 'react'

/** Animate a number from 0 to its value; shows the value at once when motion is reduced. */
export default function useCountUp(value, duration = 700) {
  const [shown, setShown] = useState(value)
  useEffect(() => {
    const reduced = document.documentElement.dataset.motion === 'reduced'
      || window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (typeof value !== 'number' || reduced) { setShown(value); return undefined }
    let frame
    const start = performance.now()
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration)
      const eased = 1 - Math.pow(1 - t, 3)
      setShown(Number.isInteger(value) ? Math.round(value * eased) : Math.round(value * eased * 10) / 10)
      if (t < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [value, duration])
  return shown
}
