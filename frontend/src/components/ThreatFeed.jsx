import React from 'react'

const typeStyle = t => {
  const map = {
    vulnerability: { bg: '#fff5f5', fg: '#c53030' },
    c2: { bg: '#faf5ff', fg: '#6b46c1' },
    malware: { bg: '#fffff0', fg: '#975a16' },
    ransomware: { bg: '#fff5f5', fg: '#feb2b2' },
  }
  return map[t] || { bg: '#ebf8ff', fg: '#2c5282' }
}

export default function ThreatFeed({ threats }) {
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
            display: 'flex', gap: '8px', padding: '5px 12px',
            borderBottom: '1px solid #f1f3f5', alignItems: 'center',
          }}>
            <span style={{
              fontSize: '9px', padding: '1px 5px', borderRadius: '2px',
              background: ts.bg, color: ts.fg, fontWeight: '600',
              textTransform: 'uppercase', letterSpacing: '0.3px', whiteSpace: 'nowrap',
            }}>
              {t.type}
            </span>
            <span style={{
              fontSize: '11px', color: '#4a5568', flex: 1,
              overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
            }} title={t.name}>
              {t.name}
            </span>
            <span style={{ fontSize: '9px', color: '#a0aec0', whiteSpace: 'nowrap' }}>
              {t.source}
            </span>
          </div>
        )
      })}
    </div>
  )
}
