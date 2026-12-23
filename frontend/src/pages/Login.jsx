import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../AuthContext'

const s = {
  page: {
    minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
    background: '#f7fafc', fontFamily: "'Inter', -apple-system, sans-serif",
  },
  card: {
    width: '360px', background: '#fff', borderRadius: '6px',
    boxShadow: '0 1px 3px rgba(0,0,0,0.08), 0 8px 30px rgba(0,0,0,0.05)',
    padding: '40px 36px',
  },
  logoWrap: { textAlign: 'center', marginBottom: '32px' },
  logoMark: { width: '36px', height: '36px', marginBottom: '12px' },
  logoText: { fontSize: '15px', fontWeight: '800', letterSpacing: '5px', color: '#1a365d' },
  logoSub: { fontSize: '10px', color: '#a0aec0', letterSpacing: '1px', marginTop: '4px' },
  label: { display: 'block', fontSize: '10px', fontWeight: '600', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', marginBottom: '6px' },
  input: {
    width: '100%', padding: '10px 12px', border: '1px solid #e2e8f0', borderRadius: '4px',
    fontSize: '13px', outline: 'none', marginBottom: '16px', boxSizing: 'border-box',
    transition: 'border-color 0.15s',
  },
  btn: {
    width: '100%', padding: '10px', background: '#1a365d', color: '#fff', border: 'none',
    borderRadius: '4px', fontSize: '11px', fontWeight: '700', letterSpacing: '2px',
    textTransform: 'uppercase', cursor: 'pointer', transition: 'background 0.15s',
  },
  error: {
    background: '#fff5f5', color: '#c53030', padding: '8px 12px', borderRadius: '4px',
    fontSize: '12px', marginBottom: '16px', border: '1px solid #fed7d7',
  },
}

export default function LoginPage() {
  const { login, user } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (user) { navigate('/', { replace: true }); return null }

  const handleSubmit = async e => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await login(username, password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err.message)
    }
    setLoading(false)
  }

  return (
    <div style={s.page}>
      <div style={s.card}>
        <div style={s.logoWrap}>
          <svg style={s.logoMark} viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">
            <rect width="32" height="32" rx="4" fill="#1a365d"/>
            <path d="M6 22 L16 8 L26 22" fill="none" stroke="#63b3ed" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/>
            <circle cx="16" cy="15" r="3" fill="none" stroke="#e2e8f0" strokeWidth="1.5"/>
            <circle cx="16" cy="15" r="1" fill="#63b3ed"/>
          </svg>
          <div style={s.logoText}>VANTAGE</div>
          <div style={s.logoSub}>Intelligence Platform</div>
        </div>

        <form onSubmit={handleSubmit}>
          {error && <div style={s.error}>{error}</div>}
          <label style={s.label}>Username</label>
          <input
            style={s.input}
            value={username}
            onChange={e => setUsername(e.target.value)}
            autoFocus
            autoComplete="username"
          />
          <label style={s.label}>Password</label>
          <input
            style={s.input}
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            autoComplete="current-password"
          />
          <button style={{ ...s.btn, opacity: loading ? 0.7 : 1 }} disabled={loading}>
            {loading ? 'SIGNING IN...' : 'SIGN IN'}
          </button>
        </form>
      </div>
    </div>
  )
}
