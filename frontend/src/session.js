/**
 * Where the sign-in token lives.
 * "Remember me" ticked: localStorage, so it survives closing the browser (token lasts 30 days).
 * Not ticked: sessionStorage, so it is forgotten when the browser is closed.
 */
const KEY = 'token'

export function getToken() {
  try { return sessionStorage.getItem(KEY) || localStorage.getItem(KEY) } catch { return null }
}

export function saveToken(token, remember) {
  try {
    clearToken()
    ;(remember ? localStorage : sessionStorage).setItem(KEY, token)
    localStorage.setItem('rememberMe', remember ? '1' : '0')
  } catch { /* storage blocked: the user stays signed in until the page reloads */ }
}

export function clearToken() {
  try { sessionStorage.removeItem(KEY); localStorage.removeItem(KEY) } catch { /* ignore */ }
}

/** Whether the box was ticked last time, so the sign-in page remembers the choice. */
export function rememberChoice() {
  try { return localStorage.getItem('rememberMe') !== '0' } catch { return true }
}
