import React, { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../AuthContext'

const s = {
  page: { minHeight: '100vh', background: '#f7fafc', fontFamily: "'Inter', -apple-system, sans-serif", fontSize: '13px', color: '#4a5568' },
  topBar: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    height: '40px', padding: '0 20px', background: '#1a365d', borderBottom: '1px solid #2a4a7f',
  },
  brand: { display: 'flex', alignItems: 'center', gap: '10px' },
  brandName: { fontWeight: '800', color: '#fff', letterSpacing: '4px', fontSize: '13px', cursor: 'pointer' },
  topRight: { display: 'flex', alignItems: 'center', gap: '12px' },
  topBtn: {
    background: 'none', border: 'none', color: 'rgba(255,255,255,0.75)', cursor: 'pointer',
    fontSize: '10px', padding: '6px 12px', letterSpacing: '1.5px', fontWeight: '600',
    textTransform: 'uppercase', borderRadius: '2px',
  },
  container: { maxWidth: '900px', margin: '0 auto', padding: '24px 20px' },
  heading: { fontSize: '16px', fontWeight: '700', color: '#1a202c', marginBottom: '4px' },
  subhead: { fontSize: '11px', color: '#a0aec0', marginBottom: '24px' },
  tabs: { display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0', marginBottom: '24px' },
  tab: {
    padding: '8px 20px', fontSize: '10px', fontWeight: '600', letterSpacing: '1.5px',
    textTransform: 'uppercase', cursor: 'pointer', border: 'none', background: 'none',
    color: '#a0aec0', borderBottom: '2px solid transparent', transition: 'all 0.15s',
  },
  tabActive: { color: '#1a365d', borderBottomColor: '#1a365d' },
  section: { background: '#fff', borderRadius: '6px', border: '1px solid #e2e8f0', marginBottom: '20px' },
  sectionHead: { padding: '14px 20px', borderBottom: '1px solid #e2e8f0', fontSize: '12px', fontWeight: '700', color: '#1a202c', textTransform: 'uppercase', letterSpacing: '1px' },
  row: { display: 'flex', alignItems: 'center', padding: '12px 20px', borderBottom: '1px solid #f7fafc', gap: '16px' },
  rowLabel: { width: '180px', fontSize: '12px', fontWeight: '600', color: '#4a5568', flexShrink: 0 },
  rowInput: {
    flex: 1, padding: '7px 10px', border: '1px solid #e2e8f0', borderRadius: '3px',
    fontSize: '12px', outline: 'none', fontFamily: "'JetBrains Mono', monospace",
  },
  rowBadge: {
    fontSize: '9px', padding: '2px 6px', borderRadius: '2px', fontWeight: '600', letterSpacing: '0.5px',
  },
  saveBar: {
    display: 'flex', justifyContent: 'flex-end', padding: '16px 0', gap: '8px',
  },
  btn: {
    padding: '8px 20px', borderRadius: '4px', border: 'none', fontSize: '11px',
    fontWeight: '700', letterSpacing: '1px', textTransform: 'uppercase', cursor: 'pointer',
  },
  btnPrimary: { background: '#1a365d', color: '#fff' },
  btnDanger: { background: '#c53030', color: '#fff' },
  btnGhost: { background: '#f7fafc', color: '#4a5568', border: '1px solid #e2e8f0' },
  toast: {
    position: 'fixed', bottom: '20px', right: '20px', background: '#276749', color: '#fff',
    padding: '10px 20px', borderRadius: '4px', fontSize: '12px', fontWeight: '600',
    boxShadow: '0 4px 12px rgba(0,0,0,0.15)', zIndex: 1000,
  },
  userRow: {
    display: 'flex', alignItems: 'center', padding: '10px 20px',
    borderBottom: '1px solid #f7fafc', gap: '12px',
  },
  avatar: {
    width: '32px', height: '32px', borderRadius: '50%', background: '#e2e8f0',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    fontSize: '12px', fontWeight: '700', color: '#4a5568', flexShrink: 0,
  },
  modal: {
    position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)', display: 'flex',
    alignItems: 'center', justifyContent: 'center', zIndex: 1000,
  },
  modalCard: {
    background: '#fff', borderRadius: '6px', padding: '28px', width: '400px',
    boxShadow: '0 20px 60px rgba(0,0,0,0.15)',
  },
  modalTitle: { fontSize: '14px', fontWeight: '700', color: '#1a202c', marginBottom: '16px' },
  modalLabel: { display: 'block', fontSize: '10px', fontWeight: '600', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', marginBottom: '6px', marginTop: '12px' },
  modalInput: {
    width: '100%', padding: '8px 10px', border: '1px solid #e2e8f0', borderRadius: '3px',
    fontSize: '12px', outline: 'none', boxSizing: 'border-box',
  },
  modalSelect: {
    width: '100%', padding: '8px 10px', border: '1px solid #e2e8f0', borderRadius: '3px',
    fontSize: '12px', outline: 'none', boxSizing: 'border-box', background: '#fff',
  },
}

export default function SettingsPage() {
  const navigate = useNavigate()
  const { user, authFetch, isAdmin, logout } = useAuth()
  const [tab, setTab] = useState('api_keys')
  const [settings, setSettings] = useState(null)
  const [dirty, setDirty] = useState({})
  const [users, setUsers] = useState([])
  const [toast, setToast] = useState('')
  const [showAddUser, setShowAddUser] = useState(false)
  const [newUser, setNewUser] = useState({ username: '', email: '', password: '', role: 'user' })
  const [pwForm, setPwForm] = useState({ current: '', new_pw: '', confirm: '' })
  const [status, setStatus] = useState(null)

  useEffect(() => {
    authFetch('/api/settings').then(r => r.json()).then(setSettings)
    authFetch('/api/settings/status').then(r => r.json()).then(setStatus)
    if (isAdmin) authFetch('/api/auth/users').then(r => r.json()).then(setUsers)
  }, [])

  const showToast = msg => { setToast(msg); setTimeout(() => setToast(''), 3000) }

  const handleChange = (key, value) => {
    setDirty(d => ({ ...d, [key]: value }))
  }

  const getValue = key => {
    if (key in dirty) return dirty[key]
    if (!settings) return ''
    for (const cat of Object.values(settings)) {
      if (key in cat) return cat[key].value || ''
    }
    return ''
  }

  const saveSettings = async () => {
    const items = Object.entries(dirty).map(([key, value]) => ({ key, value }))
    if (!items.length) return
    const r = await authFetch('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ settings: items }),
    })
    if (r.ok) {
      setDirty({})
      const fresh = await authFetch('/api/settings').then(r => r.json())
      setSettings(fresh)
      showToast('Settings saved')
    }
  }

  const addUser = async () => {
    const r = await authFetch('/api/auth/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(newUser),
    })
    if (r.ok) {
      const u = await r.json()
      setUsers(prev => [...prev, u])
      setShowAddUser(false)
      setNewUser({ username: '', email: '', password: '', role: 'user' })
      showToast('User created')
    } else {
      const err = await r.json().catch(() => ({}))
      showToast(err.detail || 'Failed')
    }
  }

  const toggleActive = async (uid, active) => {
    await authFetch(`/api/auth/users/${uid}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_active: !active }),
    })
    setUsers(prev => prev.map(u => u.id === uid ? { ...u, is_active: !active } : u))
  }

  const deleteUser = async uid => {
    if (!confirm('Delete this user?')) return
    const r = await authFetch(`/api/auth/users/${uid}`, { method: 'DELETE' })
    if (r.ok) setUsers(prev => prev.filter(u => u.id !== uid))
  }

  const resetPw = async uid => {
    const r = await authFetch(`/api/auth/users/${uid}/reset-password`, { method: 'POST' })
    if (r.ok) {
      const data = await r.json()
      showToast(`Password reset to: ${data.temporary_password}`)
    }
  }

  const changePw = async () => {
    if (pwForm.new_pw !== pwForm.confirm) { showToast('Passwords do not match'); return }
    const r = await authFetch('/api/auth/me/password', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: pwForm.current, new_password: pwForm.new_pw }),
    })
    if (r.ok) {
      setPwForm({ current: '', new_pw: '', confirm: '' })
      showToast('Password changed')
    } else {
      const err = await r.json().catch(() => ({}))
      showToast(err.detail || 'Failed')
    }
  }

  const tabs = isAdmin
    ? ['api_keys', 'scheduling', 'ml', 'users', 'profile', 'system']
    : ['profile']

  const tabLabels = { api_keys: 'API Keys', scheduling: 'Scheduling', ml: 'ML / NLP', users: 'Users', profile: 'Profile', system: 'System' }

  const renderSettings = category => {
    if (!settings || !settings[category]) return null
    const entries = Object.entries(settings[category])
    return (
      <div style={s.section}>
        <div style={s.sectionHead}>{tabLabels[category]}</div>
        {entries.map(([key, meta]) => (
          <div key={key} style={s.row}>
            <div style={s.rowLabel}>{meta.label}</div>
            <input
              style={s.rowInput}
              type={meta.is_secret ? 'password' : 'text'}
              value={getValue(key)}
              onChange={e => handleChange(key, e.target.value)}
              placeholder={meta.is_secret ? (meta.has_value ? '(configured)' : '(not set)') : ''}
            />
            {meta.is_secret && meta.has_value && (
              <span style={{ ...s.rowBadge, background: '#f0fff4', color: '#276749' }}>SET</span>
            )}
          </div>
        ))}
        <div style={s.saveBar}>
          <button style={{ ...s.btn, ...s.btnPrimary }} onClick={saveSettings}>SAVE CHANGES</button>
        </div>
      </div>
    )
  }

  const renderUsers = () => (
    <div style={s.section}>
      <div style={{ ...s.sectionHead, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span>Users</span>
        <button style={{ ...s.btn, ...s.btnPrimary, padding: '4px 12px', fontSize: '10px' }} onClick={() => setShowAddUser(true)}>ADD USER</button>
      </div>
      {users.map(u => (
        <div key={u.id} style={s.userRow}>
          <div style={s.avatar}>{u.username[0].toUpperCase()}</div>
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: '12px', fontWeight: '600', color: '#1a202c' }}>{u.username}</div>
            <div style={{ fontSize: '11px', color: '#a0aec0' }}>{u.email}</div>
          </div>
          <span style={{ ...s.rowBadge, background: u.role === 'admin' ? '#ebf8ff' : '#f7fafc', color: u.role === 'admin' ? '#2b6cb0' : '#a0aec0' }}>
            {u.role.toUpperCase()}
          </span>
          <span style={{ ...s.rowBadge, background: u.is_active ? '#f0fff4' : '#fff5f5', color: u.is_active ? '#276749' : '#c53030' }}>
            {u.is_active ? 'ACTIVE' : 'DISABLED'}
          </span>
          {u.id !== user.id && (
            <>
              <button style={{ ...s.btn, ...s.btnGhost, padding: '3px 8px', fontSize: '9px' }} onClick={() => toggleActive(u.id, u.is_active)}>
                {u.is_active ? 'DISABLE' : 'ENABLE'}
              </button>
              <button style={{ ...s.btn, ...s.btnGhost, padding: '3px 8px', fontSize: '9px' }} onClick={() => resetPw(u.id)}>RESET PW</button>
              <button style={{ ...s.btn, ...s.btnDanger, padding: '3px 8px', fontSize: '9px' }} onClick={() => deleteUser(u.id)}>DELETE</button>
            </>
          )}
        </div>
      ))}
    </div>
  )

  const renderProfile = () => (
    <>
      <div style={s.section}>
        <div style={s.sectionHead}>Account</div>
        <div style={s.row}>
          <div style={s.rowLabel}>Username</div>
          <div style={{ fontSize: '12px', fontWeight: '600' }}>{user?.username}</div>
        </div>
        <div style={s.row}>
          <div style={s.rowLabel}>Email</div>
          <div style={{ fontSize: '12px' }}>{user?.email}</div>
        </div>
        <div style={s.row}>
          <div style={s.rowLabel}>Role</div>
          <span style={{ ...s.rowBadge, background: user?.role === 'admin' ? '#ebf8ff' : '#f7fafc', color: user?.role === 'admin' ? '#2b6cb0' : '#a0aec0' }}>
            {user?.role?.toUpperCase()}
          </span>
        </div>
        <div style={s.row}>
          <div style={s.rowLabel}>Last Login</div>
          <div style={{ fontSize: '12px' }}>{user?.last_login ? new Date(user.last_login).toLocaleString() : 'N/A'}</div>
        </div>
      </div>
      <div style={s.section}>
        <div style={s.sectionHead}>Change Password</div>
        <div style={s.row}>
          <div style={s.rowLabel}>Current Password</div>
          <input style={s.rowInput} type="password" value={pwForm.current} onChange={e => setPwForm(p => ({ ...p, current: e.target.value }))} />
        </div>
        <div style={s.row}>
          <div style={s.rowLabel}>New Password</div>
          <input style={s.rowInput} type="password" value={pwForm.new_pw} onChange={e => setPwForm(p => ({ ...p, new_pw: e.target.value }))} />
        </div>
        <div style={s.row}>
          <div style={s.rowLabel}>Confirm Password</div>
          <input style={s.rowInput} type="password" value={pwForm.confirm} onChange={e => setPwForm(p => ({ ...p, confirm: e.target.value }))} />
        </div>
        <div style={s.saveBar}>
          <button style={{ ...s.btn, ...s.btnPrimary }} onClick={changePw}>CHANGE PASSWORD</button>
        </div>
      </div>
    </>
  )

  const renderSystem = () => (
    <div style={s.section}>
      <div style={s.sectionHead}>System Status</div>
      {status && (
        <>
          <div style={s.row}>
            <div style={s.rowLabel}>Database</div>
            <span style={{ ...s.rowBadge, background: '#f0fff4', color: '#276749' }}>CONNECTED</span>
          </div>
          <div style={s.row}>
            <div style={s.rowLabel}>GPU</div>
            <span style={{ ...s.rowBadge, background: status.gpu ? '#f0fff4' : '#f7fafc', color: status.gpu ? '#276749' : '#a0aec0' }}>
              {status.gpu ? status.gpu_name || 'AVAILABLE' : 'CPU ONLY'}
            </span>
          </div>
          <div style={s.row}><div style={s.rowLabel}>Articles</div><div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '13px', fontWeight: '600' }}>{status.counts?.articles?.toLocaleString()}</div></div>
          <div style={s.row}><div style={s.rowLabel}>Events</div><div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '13px', fontWeight: '600' }}>{status.counts?.events?.toLocaleString()}</div></div>
          <div style={s.row}><div style={s.rowLabel}>Cyber Threats</div><div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '13px', fontWeight: '600' }}>{status.counts?.cyber_threats?.toLocaleString()}</div></div>
          <div style={s.row}><div style={s.rowLabel}>Entities</div><div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '13px', fontWeight: '600' }}>{status.counts?.entities?.toLocaleString()}</div></div>
        </>
      )}
    </div>
  )

  return (
    <div style={s.page}>
      <div style={s.topBar}>
        <div style={s.brand}>
          <span style={s.brandName} onClick={() => navigate('/')}>VANTAGE</span>
        </div>
        <div style={s.topRight}>
          <button style={s.topBtn} onClick={() => navigate('/')}>DASHBOARD</button>
          <button style={s.topBtn} onClick={logout}>LOGOUT</button>
        </div>
      </div>

      <div style={s.container}>
        <div style={s.heading}>Settings</div>
        <div style={s.subhead}>
          {isAdmin ? 'Platform configuration, API keys, scheduling, and user management' : 'Your account settings'}
        </div>

        <div style={s.tabs}>
          {tabs.map(t => (
            <button key={t} style={{ ...s.tab, ...(tab === t ? s.tabActive : {}) }} onClick={() => setTab(t)}>
              {tabLabels[t]}
            </button>
          ))}
        </div>

        {tab === 'api_keys' && isAdmin && renderSettings('api_keys')}
        {tab === 'scheduling' && isAdmin && renderSettings('scheduling')}
        {tab === 'ml' && isAdmin && renderSettings('ml')}
        {tab === 'users' && isAdmin && renderUsers()}
        {tab === 'profile' && renderProfile()}
        {tab === 'system' && isAdmin && renderSystem()}
      </div>

      {toast && <div style={s.toast}>{toast}</div>}

      {showAddUser && (
        <div style={s.modal} onClick={() => setShowAddUser(false)}>
          <div style={s.modalCard} onClick={e => e.stopPropagation()}>
            <div style={s.modalTitle}>Add User</div>
            <label style={s.modalLabel}>Username</label>
            <input style={s.modalInput} value={newUser.username} onChange={e => setNewUser(u => ({ ...u, username: e.target.value }))} />
            <label style={s.modalLabel}>Email</label>
            <input style={s.modalInput} value={newUser.email} onChange={e => setNewUser(u => ({ ...u, email: e.target.value }))} />
            <label style={s.modalLabel}>Password</label>
            <input style={s.modalInput} type="password" value={newUser.password} onChange={e => setNewUser(u => ({ ...u, password: e.target.value }))} />
            <label style={s.modalLabel}>Role</label>
            <select style={s.modalSelect} value={newUser.role} onChange={e => setNewUser(u => ({ ...u, role: e.target.value }))}>
              <option value="user">User</option>
              <option value="admin">Admin</option>
            </select>
            <div style={{ ...s.saveBar, marginTop: '20px' }}>
              <button style={{ ...s.btn, ...s.btnGhost }} onClick={() => setShowAddUser(false)}>CANCEL</button>
              <button style={{ ...s.btn, ...s.btnPrimary }} onClick={addUser}>CREATE</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
