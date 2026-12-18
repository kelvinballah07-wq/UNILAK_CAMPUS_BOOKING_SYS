import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import api from './api'
import { clearToken, getToken, saveToken } from './session'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(!!getToken())

  const refresh = useCallback(async () => {
    if (!getToken()) return setLoading(false)
    try {
      const { data } = await api.get('/auth/me')
      setUser(data)
    } catch {
      clearToken()
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const signIn = useCallback((token, userData, remember = false) => {
    saveToken(token, remember)
    setUser(userData)
  }, [])

  const logout = () => {
    clearToken()
    setUser(null)
  }

  const isStaff = user?.role === 'staff' || user?.role === 'admin'

  return (
    <AuthContext.Provider value={{ user, loading, signIn, logout, refresh, isStaff }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
