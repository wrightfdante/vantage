export const riskColor = v => {
  if (v >= 70) return '#c53030'
  if (v >= 50) return '#dd6b20'
  if (v >= 30) return '#d69e2e'
  return '#38a169'
}

export const fmtNum = v => {
  if (v == null) return '-'
  if (Math.abs(v) >= 1e12) return `${(v / 1e12).toFixed(1)}T`
  if (Math.abs(v) >= 1e9) return `${(v / 1e9).toFixed(1)}B`
  if (Math.abs(v) >= 1e6) return `${(v / 1e6).toFixed(1)}M`
  if (Math.abs(v) >= 1e3) return `${(v / 1e3).toFixed(1)}K`
  return String(Math.round(v))
}

export const fmtUsd = v => v != null ? `$${fmtNum(v)}` : '-'

export const fmtPct = v => v != null ? `${v.toFixed(1)}%` : '-'

export const fmtDate = d => {
  if (!d) return '-'
  try { return new Date(d).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }) }
  catch { return String(d) }
}

export const timeAgo = d => {
  if (!d) return ''
  const ms = Date.now() - new Date(d).getTime()
  if (ms < 0) return 'future'
  if (ms < 60000) return 'now'
  if (ms < 3600000) return `${Math.floor(ms / 60000)}m ago`
  if (ms < 86400000) return `${Math.floor(ms / 3600000)}h ago`
  return `${Math.floor(ms / 86400000)}d ago`
}

export const sentimentColor = v => {
  if (v == null) return '#718096'
  if (typeof v === 'string') {
    if (v === 'positive') return '#38a169'
    if (v === 'negative') return '#e53e3e'
    if (v === 'mixed') return '#805ad5'
    return '#d69e2e'
  }
  if (v < -0.3) return '#c53030'
  if (v < -0.1) return '#dd6b20'
  if (v > 0.3) return '#276749'
  if (v > 0.1) return '#38a169'
  return '#718096'
}
