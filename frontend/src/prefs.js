// Personal display preferences, kept in this browser.
const MOTION_KEY = 'reduceMotion'
const THEME_KEY = 'theme' // 'system' (default), 'light' or 'dark'
const darkQuery = window.matchMedia('(prefers-color-scheme: dark)')

export const THEMES = [
  { id: 'system', label: 'Device default', hint: 'Follows your computer or phone' },
  { id: 'light', label: 'Light', hint: 'White pages, dark text' },
  { id: 'dark', label: 'Dark', hint: 'Dark pages, easier at night' },
]

export function getReduceMotion() {
  return localStorage.getItem(MOTION_KEY) === '1'
}

export function getTheme() {
  const saved = localStorage.getItem(THEME_KEY)
  return saved === 'light' || saved === 'dark' ? saved : 'system'
}

/** The theme actually shown: 'light' or 'dark'. */
export function resolvedTheme() {
  const theme = getTheme()
  if (theme !== 'system') return theme
  return darkQuery.matches ? 'dark' : 'light'
}

export function applyPrefs() {
  const root = document.documentElement
  root.dataset.motion = getReduceMotion() ? 'reduced' : 'full'
  const shown = resolvedTheme()
  if (root.dataset.theme !== shown) {
    root.dataset.theme = shown
    window.dispatchEvent(new CustomEvent('themechange', { detail: shown }))
  }
}

export function setReduceMotion(on) {
  localStorage.setItem(MOTION_KEY, on ? '1' : '0')
  applyPrefs()
}

export function setTheme(theme) {
  localStorage.setItem(THEME_KEY, theme)
  const root = document.documentElement
  // Fade colours across the change, then remove the transition so it never slows normal use.
  if (root.dataset.motion !== 'reduced' && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    root.classList.add('theme-fade')
    window.setTimeout(() => root.classList.remove('theme-fade'), 450)
  }
  applyPrefs()
}

// When set to "Device default", follow the device if it switches (for example at sunset).
darkQuery.addEventListener?.('change', () => { if (getTheme() === 'system') applyPrefs() })
