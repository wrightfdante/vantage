import React, { createContext, useContext, useState, useEffect } from 'react'

const AuthContext = createContext(null)

const _nativeFetch = window.fetch.bind(window)
window.fetch = (url, opts = {}) => {
  if (typeof url === 'string' && url.startsWith('/api/') && !url.startsWith('/api/auth/login')) {
    const t = localStorage.getItem('vantage_token')
    if (t) {
      opts = { ...opts, headers: { ...opts.headers, Authorization: `Bearer ${t}` } }
    }
  }
  return _nativeFetch(url, opts).then(response => {
    if (response.status === 401 && typeof url === 'string' && url.startsWith('/api/') && !url.startsWith('/api/auth/')) {
      localStorage.removeItem('vantage_token')
      window.location.href = '/login'
    }
    return response
  })
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [token, setToken] = useState(localStorage.getItem('vantage_token'))
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (token) {
      fetch('/api/auth/me')
        .then(r => { if (!r.ok) throw new Error(); return r.json() })
        .then(u => { setUser(u); setLoading(false) })
        .catch(() => { setToken(null); setUser(null); localStorage.removeItem('vantage_token'); setLoading(false) })
    } else {
      setLoading(false)
    }
  }, [token])

  const login = async (username, password) => {
    const form = new URLSearchParams()
    form.append('username', username)
    form.append('password', password)
    const r = await fetch('/api/auth/login', { method: 'POST', body: form })
    if (!r.ok) {
      const err = await r.json().catch(() => ({}))
      throw new Error(err.detail || 'Login failed')
    }
    const data = await r.json()
    localStorage.setItem('vantage_token', data.access_token)
    setToken(data.access_token)
    setUser(data.user)
    return data.user
  }

  const logout = () => {
    localStorage.removeItem('vantage_token')
    setToken(null)
    setUser(null)
    window.location.href = '/login'
  }

  return (
    <AuthContext.Provider value={{ user, token, loading, login, logout, isAdmin: user?.role === 'admin' }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
