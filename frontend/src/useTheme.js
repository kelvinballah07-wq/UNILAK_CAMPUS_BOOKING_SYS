import { useEffect, useState } from 'react'
import { resolvedTheme } from './prefs'

/** The theme being shown ('light' or 'dark'); re-renders when it changes. */
export default function useTheme() {
  const [theme, setTheme] = useState(resolvedTheme)
  useEffect(() => {
    const update = (e) => setTheme(e.detail)
    window.addEventListener('themechange', update)
    return () => window.removeEventListener('themechange', update)
  }, [])
  return theme
}

/** Read a colour from the stylesheet, for libraries that need real values (charts). */
export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
