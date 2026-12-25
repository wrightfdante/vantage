import React from 'react'
import { useNavigate } from 'react-router-dom'

const typeStyle = t => {
  const map = {
    vulnerability: { bg: '#fff5f5', fg: '#c53030' },
    c2: { bg: '#faf5ff', fg: '#6b46c1' },
    malware: { bg: '#fffff0', fg: '#975a16' },
    ransomware: { bg: '#fff5f5', fg: '#e53e3e' },
    apt: { bg: '#ebf8ff', fg: '#2c5282' },
  }
  return map[t] || { bg: '#ebf8ff', fg: '#2c5282' }
}

const severityColor = s => {
  if (s == null) return '#a0aec0'
  if (typeof s === 'number') {
    const v = s <= 1 ? s * 10 : s
    if (v >= 9) return '#c53030'
    if (v >= 7) return '#dd6b20'
    if (v >= 4) return '#d69e2e'
    return '#38a169'
  }
  const sl = String(s).toLowerCase()
  if (sl === 'critical') return '#c53030'
  if (sl === 'high') return '#dd6b20'
  if (sl === 'medium') return '#d69e2e'
  return '#38a169'
}

export default function ThreatFeed({ threats }) {
  const navigate = useNavigate()

  if (!threats?.length) return (
    <div style={{ padding: '20px', textAlign: 'center', color: '#a0aec0', fontSize: '11px' }}>
      No recent threats
    </div>
  )

  return (
    <div>
      {threats.map(t => {
        const ts = typeStyle(t.type)
        return (
          <div key={t.id} style={{
            display: 'flex', flexDirection: 'column', gap: '2px', padding: '5px 12px',
            borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
            transition: 'background 0.1s',
          }}
            onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
            onMouseOut={e => e.currentTarget.style.background = 'transparent'}
            onClick={() => navigate(`/cyber?threat=${t.id}`)}>
            <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
              <span style={{
                fontSize: '7px', padding: '1px 4px', borderRadius: '2px',
                background: ts.bg, color: ts.fg, fontWeight: '700',
                textTransform: 'uppercase', letterSpacing: '0.3px', whiteSpace: 'nowrap',
              }}>
                {t.type}
              </span>
              {t.severity != null && (
                <span style={{
                  fontSize: '7px', fontWeight: '700', color: severityColor(t.severity),
                  textTransform: 'uppercase', letterSpacing: '0.3px',
                }}>{typeof t.severity === 'number' ? ((() => { const v = t.severity <= 1 ? t.severity * 10 : t.severity; return v >= 9 ? 'CRITICAL' : v >= 7 ? 'HIGH' : v >= 4 ? 'MEDIUM' : 'LOW' })()) : t.severity}</span>
              )}
              <span style={{
                fontSize: '10px', color: '#1a202c', fontWeight: '600', flex: 1,
                overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
              }} title={t.name}>
                {t.name}
              </span>
            </div>
            {t.description && (
              <div style={{
                fontSize: '9px', color: '#718096', lineHeight: '1.3',
                overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
              }}>{t.description}</div>
            )}
          </div>
        )
      })}
    </div>
  )
}
