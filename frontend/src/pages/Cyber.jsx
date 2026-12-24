import React, { useState, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { AreaChart, Area, BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer, PieChart, Pie, Cell, CartesianGrid } from 'recharts'
import { timeAgo, fmtDate } from '../utils'

const fillDates = (data, days) => {
  const end = new Date()
  const start = new Date(end)
  start.setDate(start.getDate() - days + 1)
  const byDate = {}
  data.forEach(d => { byDate[d.date] = d })
  const result = []
  for (let d = new Date(start); d <= end; d.setDate(d.getDate() + 1)) {
    const key = d.toISOString().slice(0, 10)
    result.push(byDate[key] || { date: key })
  }
  return result
}

const sevColors = {
  critical: { bg: '#fff5f5', fg: '#c53030', bar: '#e53e3e' },
  high:     { bg: '#fffff0', fg: '#975a16', bar: '#dd6b20' },
  medium:   { bg: '#fffff0', fg: '#d69e2e', bar: '#d69e2e' },
  low:      { bg: '#f0fff4', fg: '#276749', bar: '#38a169' },
}
const motColors = {
  espionage: { bg: '#fff5f5', fg: '#c53030' },
  financial: { bg: '#fffff0', fg: '#975a16' },
  sabotage: { bg: '#faf5ff', fg: '#6b46c1' },
  hacktivism: { bg: '#ebf8ff', fg: '#2c5282' },
}
const defaultMot = { bg: '#f7fafc', fg: '#4a5568' }
const PIE_COLORS = ['#c53030', '#dd6b20', '#d69e2e', '#38a169', '#2c5282', '#6b46c1', '#975a16', '#3182ce']

const getSev = severity => {
  if (typeof severity === 'number') {
    if (severity <= 1) {
      if (severity >= 0.9) return 'critical'
      if (severity >= 0.7) return 'high'
      if (severity >= 0.4) return 'medium'
      return 'low'
    }
    if (severity >= 9) return 'critical'
    if (severity >= 7) return 'high'
    if (severity >= 4) return 'medium'
    return 'low'
  }
  if (typeof severity === 'string') {
    const l = severity.toLowerCase()
    if (sevColors[l]) return l
  }
  return 'low'
}

const TABS = ['OVERVIEW', 'CVE TRACKER', 'APT GROUPS', 'RANSOMWARE', 'THREAT FEEDS']

export default function CyberPage() {
  const params = new URLSearchParams(window.location.search)
  const navigate = useNavigate()
  const tabMap = { overview: 0, cve: 1, apt: 2, ransomware: 3, feeds: 4 }
  const initTab = params.get('threat') || params.get('severity') ? 1 : (tabMap[params.get('tab')] ?? 0)
  const [tab, setTab] = useState(initTab)
  const [stats, setStats] = useState(null)
  const [threats, setThreats] = useState([])
  const [actors, setActors] = useState([])
  const [feeds, setFeeds] = useState({ entries: [], feed_health: [] })
  const [kev, setKev] = useState([])
  const [cyberTimeline, setCyberTimeline] = useState([])
  const [ransomware, setRansomware] = useState(null)
  const [loading, setLoading] = useState(true)

  const [expandedActor, setExpandedActor] = useState(null)
  const [expandedCve, setExpandedCve] = useState(params.get('threat') || null)
  const [cveSearch, setCveSearch] = useState('')
  const initSev = params.get('severity')
  const [cveFilter, setCveFilter] = useState(initSev || 'all')
  const [actorSearch, setActorSearch] = useState('')
  const [countryFilter, setCountryFilter] = useState('all')
  const [motFilter, setMotFilter] = useState('all')
  const [feedSource, setFeedSource] = useState('')
  const [codeMap, setCodeMap] = useState({})

  const goCountry = code => {
    if (!code) return
    const resolved = code.length === 2 ? (codeMap[code] || code) : code
    navigate(`/country/${resolved}`)
  }

  useEffect(() => {
    Promise.all([
      fetch('/api/cyber/stats').then(r => r.json()).catch(() => null),
      fetch('/api/cyber?days=30&limit=500').then(r => r.json()).catch(() => []),
      fetch('/api/cyber/actors?active_only=false').then(r => r.json()).catch(() => []),
      fetch('/api/cyber/feeds?limit=200').then(r => r.json()).catch(() => ({ entries: [], feed_health: [] })),
      fetch('/api/cyber/kev?limit=100').then(r => r.json()).catch(() => []),
      fetch('/api/countries').then(r => r.json()).catch(() => []),
    ]).then(([st, th, ac, fd, kv, countries]) => {
      setStats(st)
      setThreats(Array.isArray(th) ? th : [])
      setActors(Array.isArray(ac) ? ac : [])
      setFeeds(fd || { entries: [], feed_health: [] })
      setKev(Array.isArray(kv) ? kv : [])
      const map = {}
      ;(Array.isArray(countries) ? countries : []).forEach(c => { if (c.code_2 && c.code) map[c.code_2] = c.code })
      setCodeMap(map)
      setLoading(false)
    })
    fetch('/api/cyber/timeline?days=30').then(r => r.json()).then(d => setCyberTimeline(Array.isArray(d) ? d : [])).catch(() => {})
    fetch('/api/cyber/ransomware?days=90').then(r => r.json()).then(d => setRansomware(d)).catch(() => {})
  }, [])

  const kevIds = useMemo(() => new Set(kev.map(k => k.cve).filter(Boolean)), [kev])
  const actorCountries = useMemo(() => [...new Set(actors.map(a => a.country).filter(Boolean))].sort(), [actors])

  const cveThreats = useMemo(() =>
    threats.filter(t => {
      const tp = (t.type || '').toLowerCase()
      const nm = (t.name || '').toLowerCase()
      return tp.includes('cve') || tp.includes('vulnerability') || nm.match(/^cve-\d/)
    }).filter(t => {
      if (cveSearch && !(t.name || '').toLowerCase().includes(cveSearch.toLowerCase()) &&
          !(t.description || '').toLowerCase().includes(cveSearch.toLowerCase())) return false
      if (cveFilter === 'kev' && !kevIds.has(t.cve)) return false
      if (cveFilter === 'critical' && getSev(t.severity) !== 'critical') return false
      return true
    }).sort((a, b) => new Date(b.first_seen || b.date || 0) - new Date(a.first_seen || a.date || 0)),
    [threats, cveSearch, cveFilter, kevIds]
  )

  const nationStateActors = useMemo(() => actors.filter(a => a.country && !['financial'].includes(a.motivation)), [actors])
  const ransomwareActors = useMemo(() => actors.filter(a => a.motivation === 'financial'), [actors])

  const filteredActors = useMemo(() =>
    actors.filter(a => {
      if (actorSearch && !(a.actor || '').toLowerCase().includes(actorSearch.toLowerCase()) &&
          !(a.aliases || []).some(al => (al || '').toLowerCase().includes(actorSearch.toLowerCase()))) return false
      if (countryFilter !== 'all' && a.country !== countryFilter) return false
      if (motFilter === 'nation-state' && a.motivation === 'financial') return false
      if (motFilter === 'ransomware' && a.motivation !== 'financial') return false
      if (motFilter !== 'all' && motFilter !== 'nation-state' && motFilter !== 'ransomware' && a.motivation !== motFilter) return false
      return true
    }).sort((a, b) => {
      if (a.country && !b.country) return -1
      if (!a.country && b.country) return 1
      return (b.active ? 1 : 0) - (a.active ? 1 : 0)
    }),
    [actors, actorSearch, countryFilter, motFilter]
  )

  const feedEntries = useMemo(() => {
    if (!feedSource) return feeds.entries || []
    return (feeds.entries || []).filter(e => e.source === feedSource)
  }, [feeds.entries, feedSource])

  const topTargetedCountries = useMemo(() => {
    const map = {}
    threats.forEach(t => {
      (t.target_countries || []).forEach(c => { map[c] = (map[c] || 0) + 1 })
      if (t.attributed_country) map[t.attributed_country] = (map[t.attributed_country] || 0) + 1
    })
    return Object.entries(map).map(([c, n]) => ({ country: c, count: n })).sort((a, b) => b.count - a.count).slice(0, 15)
  }, [threats])

  const topSectors = useMemo(() => {
    const map = {}
    actors.forEach(a => {
      (a.sectors || []).forEach(s => { map[s] = (map[s] || 0) + 1 })
    })
    threats.forEach(t => {
      (t.target_sectors || []).forEach(s => { map[s] = (map[s] || 0) + 1 })
    })
    return Object.entries(map).map(([s, n]) => ({ sector: s, count: n })).sort((a, b) => b.count - a.count).slice(0, 12)
  }, [actors, threats])

  if (loading) return <div style={s.page}><div style={{ padding: '40px', color: '#a0aec0' }}>Loading cyber intelligence...</div></div>

  return (
    <div style={s.page}>
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>← DASHBOARD</button>
        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.title}>CYBER INTELLIGENCE</span>
        <span style={s.hBadge}>{stats?.total || threats.length} threats</span>
        <span style={s.hBadge}>{actors.length} actors</span>
        <span style={s.hBadge}>{stats?.kev_exploited || 0} KEV</span>
      </div>

      {/* Stats Row */}
      <div style={{ ...s.statBar, gridTemplateColumns: 'repeat(7, 1fr)' }}>
        <div style={{ ...s.stat, cursor: 'pointer' }} onClick={() => setTab(0)}><div style={s.statVal}>{stats?.total || threats.length}</div><div style={s.statLbl}>Total Threats</div></div>
        <div style={{ ...s.stat, cursor: 'pointer' }} onClick={() => { setCveFilter('critical'); setTab(1) }}><div style={{ ...s.statVal, color: '#c53030' }}>{stats?.critical_cves || 0}</div><div style={s.statLbl}>Critical CVEs</div></div>
        <div style={{ ...s.stat, cursor: 'pointer' }} onClick={() => { setCveFilter('kev'); setTab(1) }}><div style={{ ...s.statVal, color: '#dd6b20' }}>{stats?.kev_exploited || 0}</div><div style={s.statLbl}>KEV Exploited</div></div>
        <div style={{ ...s.stat, cursor: 'pointer' }} onClick={() => setTab(3)}><div style={{ ...s.statVal, color: '#975a16' }}>{ransomware?.total || 0}</div><div style={s.statLbl}>Ransomware (90d)</div></div>
        <div style={{ ...s.stat, cursor: 'pointer' }} onClick={() => { setMotFilter('nation-state'); setTab(2) }}><div style={{ ...s.statVal, color: '#6b46c1' }}>{nationStateActors.length}</div><div style={s.statLbl}>Nation-State APTs</div></div>
        <div style={{ ...s.stat, cursor: 'pointer' }} onClick={() => { setFeedSource('abuse_feodo'); setTab(4) }}><div style={{ ...s.statVal, color: '#2c5282' }}>{stats?.c2_servers || 0}</div><div style={s.statLbl}>C2 Servers</div></div>
        <div style={{ ...s.stat, cursor: 'pointer' }} onClick={() => setTab(0)}><div style={{ ...s.statVal, color: '#38a169' }}>{stats?.total_30d || 0}</div><div style={s.statLbl}>New (30d)</div></div>
      </div>

      <div style={s.tabBar}>
        {TABS.map((t, i) => (
          <button key={t} style={{ ...s.tabBtn, borderBottom: tab === i ? '2px solid #6b46c1' : '2px solid transparent', color: tab === i ? '#1a202c' : '#a0aec0' }}
            onClick={() => setTab(i)}>{t}</button>
        ))}
      </div>

      {/* OVERVIEW */}
      {tab === 0 && (() => {
        const criticalKev = kev.slice(0, 6)
        const recentHighImpact = threats.filter(t => getSev(t.severity) === 'critical' || getSev(t.severity) === 'high')
          .filter(t => (t.description && t.description !== 'N/A' && t.description.toLowerCase() !== 'n/a') || (t.name && !t.name.includes('N/A'))).slice(0, 8)
        const c2Threats = threats.filter(t => (t.type || '').toLowerCase().includes('c2') || (t.type || '').toLowerCase().includes('botnet'))
        const byCountry = {}
        nationStateActors.forEach(a => { if (a.country) byCountry[a.country] = (byCountry[a.country] || 0) + 1 })
        const topAptCountries = Object.entries(byCountry).sort((a, b) => b[1] - a[1]).slice(0, 8)
        const recentRansomware = (ransomware?.attacks || []).slice(0, 6)

        return (
        <div style={{ flex: 1, overflow: 'auto', padding: '16px' }}>
          {/* Summary Cards */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '12px', marginBottom: '16px' }}>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #c53030', cursor: 'pointer' }} onClick={() => { setCveFilter('critical'); setTab(1) }}>
              <div style={s.cardTitle}>Critical CVEs</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '26px', fontWeight: '700', color: '#c53030' }}>{stats?.critical_cves || 0}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>{stats?.kev_exploited || 0} exploited in wild</div>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #dd6b20', cursor: 'pointer' }} onClick={() => setTab(3)}>
              <div style={s.cardTitle}>Ransomware Attacks</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '26px', fontWeight: '700', color: '#dd6b20' }}>{ransomware?.total || 0}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>{ransomware?.top_groups?.length || 0} active groups (90d)</div>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #6b46c1', cursor: 'pointer' }} onClick={() => { setMotFilter('nation-state'); setTab(2) }}>
              <div style={s.cardTitle}>Nation-State APTs</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '26px', fontWeight: '700', color: '#6b46c1' }}>{nationStateActors.length}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>{nationStateActors.filter(a => a.active).length} currently active</div>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #2c5282', cursor: 'pointer' }} onClick={() => { setFeedSource('abuse_feodo'); setTab(4) }}>
              <div style={s.cardTitle}>C2 Infrastructure</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '26px', fontWeight: '700', color: '#2c5282' }}>{stats?.c2_servers || c2Threats.length}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>command & control servers</div>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #38a169', cursor: 'pointer' }} onClick={() => setTab(4)}>
              <div style={s.cardTitle}>Intel Feeds</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '26px', fontWeight: '700', color: '#38a169' }}>{(feeds.feed_health || []).filter(f => f.count_7d > 0).length}/{(feeds.feed_health || []).length}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>feeds active and reporting</div>
            </div>
          </div>

          {/* Threat Activity (30d) */}
          {cyberTimeline.length > 0 && (() => {
            const filled = fillDates(cyberTimeline, 30)
            const types = [...new Set(cyberTimeline.flatMap(d => Object.keys(d).filter(k => k !== 'date' && k !== 'total')))]
            const typeColors = { vulnerability: '#c53030', ransomware: '#dd6b20', c2: '#2c5282', malware: '#6b46c1', botnet: '#975a16', other: '#a0aec0' }
            return (
            <div style={{ ...s.sideCard, marginBottom: '16px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>Threat Activity (30d)</div>
                <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
                  {types.map(t => (
                    <span key={t} style={{ display: 'flex', alignItems: 'center', gap: '3px', fontSize: '9px', color: '#718096' }}>
                      <span style={{ width: '8px', height: '8px', borderRadius: '1px', background: typeColors[t] || '#a0aec0' }} />
                      {t}
                    </span>
                  ))}
                  <span style={{ fontSize: '9px', color: '#718096', fontFamily: "'JetBrains Mono', monospace", marginLeft: '6px' }}>{stats?.total_30d || 0} total</span>
                </div>
              </div>
              <div style={{ height: '150px' }}>
                <ResponsiveContainer>
                  <BarChart data={filled} barCategoryGap="1%" barGap={0}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 8 }} tickFormatter={d => d.slice(5)} interval={Math.floor(filled.length / 8)} />
                    <YAxis tick={{ fontSize: 8 }} width={28} allowDecimals={false} />
                    <RTooltip contentStyle={{ fontSize: '10px', border: '1px solid #e2e8f0', borderRadius: '4px' }} labelFormatter={d => d} />
                    {types.map(t => (
                      <Bar key={t} dataKey={t} stackId="a" fill={typeColors[t] || '#a0aec0'} name={t} />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            )
          })()}

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '16px', marginBottom: '16px' }}>
            {/* KEV - Actively Exploited */}
            <div style={s.sideCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>Actively Exploited (KEV)</div>
                <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '9px' }}
                  onClick={() => { setCveFilter('kev'); setTab(1) }}>View all →</button>
              </div>
              {criticalKev.length === 0 && <div style={{ fontSize: '11px', color: '#a0aec0', padding: '8px 0' }}>No KEV entries</div>}
              {criticalKev.map((t, i) => (
                <div key={`kev-${t.id || t.cve || i}-${i}`} style={{ display: 'flex', gap: '6px', padding: '4px 0', borderBottom: '1px solid #f1f3f5', alignItems: 'flex-start' }}>
                  <div style={{ width: '3px', minHeight: '20px', background: '#c53030', borderRadius: '2px', flexShrink: 0 }} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '700', color: '#c53030' }}>{t.cve || t.name}</span>
                      <span style={s.badge('#fff5f5', '#c53030')}>KEV</span>
                    </div>
                    <div style={{ fontSize: '10px', color: '#4a5568', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {(t.description && t.description !== 'N/A') ? t.description : ((t.name || '').replace(/^CVE-\d{4}-\d+\s*[-—]\s*/, '') || 'No description')}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Recent Ransomware Attacks */}
            <div style={s.sideCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>Recent Ransomware Attacks</div>
                <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '9px' }}
                  onClick={() => setTab(3)}>View all →</button>
              </div>
              {recentRansomware.length === 0 && <div style={{ fontSize: '11px', color: '#a0aec0', padding: '8px 0' }}>No ransomware data</div>}
              {recentRansomware.map((a, i) => (
                <div key={`rw-${a.id || i}`} style={{ display: 'flex', gap: '6px', padding: '4px 0', borderBottom: '1px solid #f1f3f5', alignItems: 'flex-start' }}>
                  <div style={{ width: '3px', minHeight: '20px', background: '#dd6b20', borderRadius: '2px', flexShrink: 0 }} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <span style={{ fontSize: '11px', fontWeight: '600', color: '#1a202c' }}>{a.victim || 'Unknown'}</span>
                      <span style={{ marginLeft: 'auto', fontSize: '8px', color: '#a0aec0' }}>{timeAgo(a.date)}</span>
                    </div>
                    <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }}>
                      <span style={s.badge('#fffff0', '#975a16')}>{a.group}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Nation-State APT Attribution */}
            <div style={s.sideCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>Nation-State APT Attribution</div>
                <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '9px' }}
                  onClick={() => { setMotFilter('nation-state'); setTab(2) }}>View all →</button>
              </div>
              {topAptCountries.map(([c, n], i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 0', cursor: 'pointer' }}
                  onClick={() => goCountry(c)}>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '700', color: '#2c5282', width: '30px' }}>{c}</span>
                  <div style={{ flex: 1, height: '14px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                    <div style={{ height: '100%', width: `${Math.min(100, (n / (topAptCountries[0]?.[1] || 1)) * 100)}%`, background: '#6b46c1', borderRadius: '2px' }} />
                  </div>
                  <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", color: '#718096', width: '25px', textAlign: 'right' }}>{n}</span>
                </div>
              ))}
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
            {/* Severity Distribution */}
            {stats?.severity_dist?.length > 0 && (
              <div style={s.sideCard}>
                <div style={s.cardTitle}>Severity Distribution (30d)</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '8px', marginTop: '8px' }}>
                  {stats.severity_dist.map((d, i) => {
                    const sc = sevColors[d.level] || sevColors.low
                    return (
                      <div key={i} style={{ textAlign: 'center', padding: '8px', background: sc.bg, borderRadius: '4px', cursor: 'pointer' }}
                        onClick={() => { setCveFilter(d.level === 'critical' ? 'critical' : 'all'); setTab(1) }}>
                        <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '22px', fontWeight: '700', color: sc.fg }}>{d.count}</div>
                        <div style={{ fontSize: '9px', color: sc.fg, textTransform: 'uppercase', fontWeight: '600' }}>{d.level}</div>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

            {/* Feed Health */}
            <div style={s.sideCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>Intelligence Feed Status</div>
                <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '9px' }}
                  onClick={() => setTab(4)}>View all →</button>
              </div>
              {(feeds.feed_health || []).map((f, i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '5px 0', borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                  onClick={() => { setFeedSource(f.source); setTab(4) }}>
                  <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: f.count_7d > 0 ? '#38a169' : '#e53e3e', flexShrink: 0 }} />
                  <span style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', flex: 1 }}>{f.source.replace(/_/g, ' ')}</span>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', color: '#718096' }}>{f.count_7d}</span>
                  <span style={{ fontSize: '9px', color: '#a0aec0' }}>{timeAgo(f.last_update)}</span>
                </div>
              ))}
              {(!feeds.feed_health || feeds.feed_health.length === 0) && <div style={{ fontSize: '10px', color: '#a0aec0' }}>No feed data</div>}
            </div>
          </div>
        </div>
        )
      })()}

      {/* CVE TRACKER */}
      {tab === 1 && (
        <div style={{ flex: 1, overflow: 'auto' }}>
          <div style={s.filterRow}>
            <input style={{ ...s.filterInput, width: '250px' }} placeholder="Search CVEs..." value={cveSearch} onChange={e => setCveSearch(e.target.value)} />
            <select style={s.filterInput} value={cveFilter} onChange={e => setCveFilter(e.target.value)}>
              <option value="all">All CVEs</option>
              <option value="critical">Critical Only</option>
              <option value="kev">KEV (Exploited in Wild)</option>
            </select>
            <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#718096' }}>{cveThreats.length} vulnerabilities</span>
          </div>
          <table style={s.table}>
            <thead>
              <tr>
                <th style={s.th}>CVE ID</th>
                <th style={s.th}>Severity</th>
                <th style={s.th}>CVSS</th>
                <th style={s.th}>KEV</th>
                <th style={s.th}>Description</th>
                <th style={s.th}>Affected</th>
                <th style={s.th}>Date</th>
              </tr>
            </thead>
            <tbody>
              {cveThreats.map((t, i) => {
                const sev = getSev(t.severity)
                const sc = sevColors[sev]
                const isKev = kevIds.has(t.cve)
                const isExp = expandedCve === t.id
                const products = (t.name || '').replace(/^CVE-\d{4}-\d+\s*[-—]\s*/, '').trim()
                return (
                  <React.Fragment key={`cve-${t.id || t.cve || i}-${i}`}>
                    <tr style={{ cursor: 'pointer', background: isExp ? '#f8f9fa' : 'transparent' }} onClick={() => setExpandedCve(isExp ? null : t.id)}>
                      <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontWeight: '600', color: '#1a202c', whiteSpace: 'nowrap' }}>
                        {t.cve || '-'}
                        {t.source_url && <a href={t.source_url} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()} style={{ color: '#2c5282', marginLeft: '4px', fontSize: '8px' }}>↗</a>}
                      </td>
                      <td style={s.td}><span style={s.badge(sc.bg, sc.fg)}>{sev}</span></td>
                      <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', fontWeight: '700', color: sev === 'critical' ? '#c53030' : sev === 'high' ? '#dd6b20' : '#4a5568' }}>
                        {t.cvss_score != null ? t.cvss_score.toFixed(1) : typeof t.severity === 'number' ? (t.severity * 10).toFixed(1) : '-'}
                      </td>
                      <td style={s.td}>{isKev ? <span style={s.badge('#fff5f5', '#c53030')}>EXPLOITED</span> : <span style={{ fontSize: '9px', color: '#a0aec0' }}>-</span>}</td>
                      <td style={{ ...s.td, maxWidth: '400px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {(t.description && t.description !== 'N/A') ? t.description : (products || '-')}
                      </td>
                      <td style={{ ...s.td, fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", maxWidth: '150px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {products && products !== 'N/A' ? products : '-'}
                      </td>
                      <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', whiteSpace: 'nowrap' }}>{fmtDate(t.first_seen || t.date)}</td>
                    </tr>
                    {isExp && (
                      <tr>
                        <td colSpan="7" style={{ padding: '12px 16px', background: '#f8f9fa', borderBottom: '2px solid #e2e8f0' }}>
                          <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '16px' }}>
                            <div>
                              <div style={s.detailLabel}>Full Description</div>
                              <div style={{ fontSize: '12px', color: '#1a202c', lineHeight: '1.5', marginBottom: '8px' }}>
                                {(t.description && t.description !== 'N/A') ? t.description : 'No description available from NVD'}
                              </div>
                              {t.source_url && (
                                <a href={t.source_url} target="_blank" rel="noopener noreferrer"
                                  style={{ fontSize: '11px', color: '#2c5282', textDecoration: 'none' }}>
                                  View on NVD ↗
                                </a>
                              )}
                            </div>
                            <div>
                              <div style={s.detailLabel}>Details</div>
                              <div style={{ fontSize: '11px', color: '#4a5568', marginBottom: '4px' }}>
                                <strong>CVSS:</strong> {t.cvss_score != null ? t.cvss_score.toFixed(1) : '-'} / 10
                              </div>
                              <div style={{ fontSize: '11px', color: '#4a5568', marginBottom: '4px' }}>
                                <strong>Affected:</strong> {products && products !== 'N/A' ? products : 'Not specified'}
                              </div>
                              <div style={{ fontSize: '11px', color: '#4a5568', marginBottom: '4px' }}>
                                <strong>Published:</strong> {fmtDate(t.first_seen)}
                              </div>
                              <div style={{ fontSize: '11px', color: '#4a5568', marginBottom: '4px' }}>
                                <strong>Last Modified:</strong> {fmtDate(t.last_seen)}
                              </div>
                              <div style={{ fontSize: '11px', color: '#4a5568', marginBottom: '4px' }}>
                                <strong>Source:</strong> {t.source || '-'}
                              </div>
                              {isKev && <div style={{ ...s.badge('#fff5f5', '#c53030'), marginTop: '4px', fontSize: '10px' }}>Known Exploited Vulnerability</div>}
                              {t.mitre_techniques?.length > 0 && (
                                <div style={{ marginTop: '6px' }}>
                                  <div style={s.detailLabel}>MITRE ATT&CK</div>
                                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '2px' }}>
                                    {t.mitre_techniques.map((tech, i) => (
                                      <span key={i} style={{ fontSize: '8px', padding: '1px 4px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282', fontWeight: '600' }}>{tech}</span>
                                    ))}
                                  </div>
                                </div>
                              )}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                )
              })}
            </tbody>
          </table>
          {cveThreats.length === 0 && <div style={{ padding: '40px', textAlign: 'center', color: '#a0aec0' }}>No CVE data</div>}
        </div>
      )}

      {/* APT GROUPS */}
      {tab === 2 && (
        <div style={{ flex: 1, overflow: 'auto' }}>
          <div style={s.filterRow}>
            <input style={{ ...s.filterInput, width: '220px' }} placeholder="Search APT groups..." value={actorSearch} onChange={e => setActorSearch(e.target.value)} />
            <select style={s.filterInput} value={motFilter} onChange={e => setMotFilter(e.target.value)}>
              <option value="all">All Types ({actors.length})</option>
              <option value="nation-state">Nation-State APTs ({nationStateActors.length})</option>
              <option value="ransomware">Ransomware Operators ({ransomwareActors.length})</option>
              <option value="espionage">Espionage</option>
              <option value="sabotage">Sabotage</option>
              <option value="hacktivism">Hacktivism</option>
            </select>
            <select style={s.filterInput} value={countryFilter} onChange={e => setCountryFilter(e.target.value)}>
              <option value="all">All Countries</option>
              {actorCountries.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
            <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#718096' }}>{filteredActors.length} groups</span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1px' }}>
            {filteredActors.map((actor, i) => {
              const mc = motColors[actor.motivation] || defaultMot
              const isExp = expandedActor === actor.id
              return (
                <React.Fragment key={`apt-${actor.id || actor.actor || i}-${i}`}>
                  <div style={{ background: '#f8f9fa', border: '1px solid #e2e8f0', padding: '12px', cursor: 'pointer',
                    borderLeft: isExp ? '3px solid #6b46c1' : '3px solid transparent' }}
                    onClick={() => setExpandedActor(isExp ? null : actor.id)}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                      <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: actor.active ? '#38a169' : '#a0aec0' }} />
                      <span style={{ fontSize: '13px', fontWeight: '700', color: '#1a202c' }}>{actor.actor}</span>
                      {actor.mitre_id && <span style={{ fontSize: '8px', fontFamily: "'JetBrains Mono', monospace", color: '#718096' }}>{actor.mitre_id}</span>}
                    </div>
                    <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap', marginBottom: '4px' }}>
                      <span style={s.badge(mc.bg, mc.fg)}>{(actor.motivation || 'unknown').replace(/_/g, ' ')}</span>
                      {actor.country && <span style={{ fontSize: '9px', fontFamily: "'JetBrains Mono', monospace", color: '#2c5282', cursor: 'pointer', fontWeight: '700' }}
                        onClick={e => { e.stopPropagation(); goCountry(actor.country) }}>{actor.country}</span>}
                    </div>
                    {actor.aliases?.length > 0 && (
                      <div style={{ fontSize: '9px', color: '#718096', marginBottom: '3px' }}>
                        aka {(actor.aliases || []).slice(0, 4).join(', ')}{actor.aliases.length > 4 ? ` +${actor.aliases.length - 4}` : ''}
                      </div>
                    )}
                    {actor.ttps?.length > 0 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '2px', marginTop: '3px' }}>
                        {(actor.ttps || []).slice(0, 8).map((t, i) => (
                          <span key={i} style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600', background: '#ebf8ff', color: '#2c5282' }}>{t}</span>
                        ))}
                        {actor.ttps.length > 8 && <span style={{ fontSize: '7px', color: '#a0aec0' }}>+{actor.ttps.length - 8}</span>}
                      </div>
                    )}
                    {actor.sectors?.length > 0 && (
                      <div style={{ fontSize: '9px', color: '#975a16', marginTop: '3px' }}>
                        Targets: {(actor.sectors || []).join(', ')}
                      </div>
                    )}
                  </div>
                  {isExp && (
                    <div style={{ background: '#f8f9fa', border: '1px solid #e2e8f0', borderTop: 'none', padding: '12px', gridColumn: '1 / -1' }}>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '12px' }}>
                        {actor.aliases?.length > 0 && (
                          <div>
                            <div style={s.detailLabel}>Aliases</div>
                            <div style={{ fontSize: '11px', color: '#4a5568' }}>{(actor.aliases || []).join(', ')}</div>
                          </div>
                        )}
                        {actor.ttps?.length > 0 && (
                          <div>
                            <div style={s.detailLabel}>MITRE ATT&CK TTPs</div>
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '2px' }}>
                              {(actor.ttps || []).map((t, i) => (
                                <span key={i} style={{ fontSize: '8px', padding: '1px 4px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282', fontWeight: '600' }}>{t}</span>
                              ))}
                            </div>
                          </div>
                        )}
                        {actor.malware?.length > 0 && (
                          <div>
                            <div style={s.detailLabel}>Known Malware</div>
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '2px' }}>
                              {(actor.malware || []).map((m, i) => (
                                <span key={i} style={{ fontSize: '8px', padding: '1px 4px', borderRadius: '2px', background: '#fff5f5', color: '#c53030', fontWeight: '600' }}>{m}</span>
                              ))}
                            </div>
                          </div>
                        )}
                        {actor.regions?.length > 0 && (
                          <div>
                            <div style={s.detailLabel}>Target Regions</div>
                            <div style={{ fontSize: '11px', color: '#4a5568' }}>{(actor.regions || []).join(', ')}</div>
                          </div>
                        )}
                        <div>
                          <div style={s.detailLabel}>Status</div>
                          <div style={{ fontSize: '11px', color: actor.active ? '#38a169' : '#a0aec0' }}>{actor.active ? 'Active' : 'Inactive'}</div>
                          {actor.last_activity && <div style={{ fontSize: '9px', color: '#718096' }}>Last seen: {fmtDate(actor.last_activity)}</div>}
                        </div>
                        <div>
                          <div style={s.detailLabel}>Attribution</div>
                          <div style={{ fontSize: '11px' }}>
                            <span style={{ color: '#2c5282', fontWeight: '700', cursor: 'pointer' }}
                              onClick={() => goCountry(actor.country)}>{actor.country}</span>
                            {' '}<span style={{ color: '#718096' }}>({(actor.motivation || 'unknown').replace(/_/g, ' ')})</span>
                          </div>
                        </div>
                      </div>
                    </div>
                  )}
                </React.Fragment>
              )
            })}
          </div>
          {filteredActors.length === 0 && <div style={{ padding: '40px', textAlign: 'center', color: '#a0aec0' }}>No APT groups match filters</div>}
        </div>
      )}

      {/* THREAT FEEDS */}
      {tab === 4 && (
        <div style={{ flex: 1, overflow: 'auto' }}>
          <div style={s.filterRow}>
            <span style={{ fontSize: '9px', fontWeight: '700', color: '#4a5568', textTransform: 'uppercase' }}>Source:</span>
            <select style={s.filterInput} value={feedSource} onChange={e => setFeedSource(e.target.value)}>
              <option value="">All Sources</option>
              {(feeds.feed_health || []).map(f => <option key={f.source} value={f.source}>{f.source} ({f.count_7d})</option>)}
            </select>
            <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#718096' }}>{feedEntries.length} entries</span>
          </div>

          {/* Feed health cards */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '1px', borderBottom: '1px solid #e2e8f0' }}>
            {(feeds.feed_health || []).map((f, i) => (
              <div key={i} style={{ padding: '10px 14px', background: '#f8f9fa', borderRight: '1px solid #e2e8f0' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                  <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: f.count_7d > 0 ? '#38a169' : '#e53e3e' }} />
                  <span style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c' }}>{f.source}</span>
                </div>
                <div style={{ fontSize: '20px', fontWeight: '700', fontFamily: "'JetBrains Mono', monospace", color: '#1a202c' }}>{f.count_7d}</div>
                <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase' }}>entries (7d)</div>
                <div style={{ fontSize: '9px', color: '#a0aec0', marginTop: '2px' }}>Last: {timeAgo(f.last_update)} ago</div>
              </div>
            ))}
          </div>

          {/* Feed entries */}
          <table style={s.table}>
            <thead>
              <tr>
                <th style={s.th}>Source</th>
                <th style={s.th}>Type</th>
                <th style={s.th}>Indicator / Name</th>
                <th style={s.th}>Severity</th>
                <th style={s.th}>Country</th>
                <th style={s.th}>Date</th>
              </tr>
            </thead>
            <tbody>
              {feedEntries.slice(0, 200).map((e, i) => {
                const sev = getSev(e.severity)
                const sc = sevColors[sev]
                return (
                  <tr key={`feed-${e.id || i}-${i}`}>
                    <td style={{ ...s.td, fontSize: '10px' }}><span style={s.badge('#f1f3f5', '#4a5568')}>{e.source}</span></td>
                    <td style={{ ...s.td, fontSize: '10px' }}><span style={s.badge('#ebf8ff', '#2c5282')}>{e.type || '-'}</span></td>
                    <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', maxWidth: '300px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {e.ioc_value || e.name || e.cve || '-'}
                      {e.source_url && <a href={e.source_url} target="_blank" rel="noopener noreferrer" style={{ color: '#2c5282', marginLeft: '4px', fontSize: '8px' }}>↗</a>}
                    </td>
                    <td style={s.td}><span style={s.badge(sc.bg, sc.fg)}>{sev}</span></td>
                    <td style={{ ...s.td, fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", color: '#2c5282', cursor: e.country ? 'pointer' : 'default' }}
                      onClick={() => e.country && goCountry(e.country)}>{e.country || '-'}</td>
                    <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', whiteSpace: 'nowrap' }}>{timeAgo(e.date)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* RANSOMWARE */}
      {tab === 3 && (
        <div style={{ flex: 1, overflow: 'auto', padding: '16px' }}>
          {/* Summary strip */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '12px', marginBottom: '16px' }}>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #dd6b20' }}>
              <div style={s.cardTitle}>Total Attacks (90d)</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '28px', fontWeight: '700', color: '#dd6b20' }}>{ransomware?.total || 0}</div>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #c53030' }}>
              <div style={s.cardTitle}>Active Groups</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '28px', fontWeight: '700', color: '#c53030' }}>{ransomware?.top_groups?.length || 0}</div>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #975a16' }}>
              <div style={s.cardTitle}>Top Operator</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '700', color: '#975a16' }}>{ransomware?.top_groups?.[0]?.group || '-'}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>{ransomware?.top_groups?.[0]?.count || 0} victims</div>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #6b46c1' }}>
              <div style={s.cardTitle}>Ransomware Operators</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '28px', fontWeight: '700', color: '#6b46c1' }}>{ransomwareActors.length}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>tracked in database</div>
            </div>
          </div>

          {/* Activity by threat actor */}
          {(ransomware?.daily?.length || 0) > 0 && (() => {
            const groups = ransomware.daily_groups || []
            const allKeys = groups.length > 0 ? [...groups, 'Other'] : ['Other']
            const grpColors = ['#c53030', '#dd6b20', '#d69e2e', '#38a169', '#2c5282', '#6b46c1', '#975a16', '#3182ce', '#a0aec0']
            const filled = fillDates(ransomware.daily, 90)
            return (
            <div style={{ ...s.sideCard, marginBottom: '16px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>Attack Activity by Group (90d)</div>
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
                  {allKeys.map((g, i) => (
                    <span key={g} style={{ display: 'flex', alignItems: 'center', gap: '3px', fontSize: '8px', color: '#718096' }}>
                      <span style={{ width: '8px', height: '8px', borderRadius: '1px', background: grpColors[i] || '#a0aec0' }} />
                      {g}
                    </span>
                  ))}
                </div>
              </div>
              <div style={{ height: '180px' }}>
                <ResponsiveContainer>
                  <BarChart data={filled} barCategoryGap="1%" barGap={0}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 8 }} tickFormatter={d => d.slice(5)} interval={Math.floor(filled.length / 12)} />
                    <YAxis tick={{ fontSize: 8 }} width={25} allowDecimals={false} />
                    <RTooltip contentStyle={{ fontSize: '10px', border: '1px solid #e2e8f0', borderRadius: '4px' }} labelFormatter={d => d} />
                    {allKeys.map((g, i) => (
                      <Bar key={g} dataKey={g} stackId="a" fill={grpColors[i] || '#a0aec0'} name={g} />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            )
          })()}

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 2fr', gap: '16px' }}>
            {/* Top groups */}
            <div style={s.sideCard}>
              <div style={s.cardTitle}>Most Active Ransomware Groups</div>
              {(ransomware?.top_groups || []).map((g, i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '5px 0', borderBottom: '1px solid #f1f3f5' }}>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '9px', color: '#a0aec0', width: '14px' }}>{i + 1}</span>
                  <span style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c', flex: 1 }}>{g.group}</span>
                  <div style={{ width: '60px', height: '10px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                    <div style={{ height: '100%', width: `${Math.min(100, (g.count / (ransomware.top_groups[0]?.count || 1)) * 100)}%`, background: '#dd6b20', borderRadius: '2px' }} />
                  </div>
                  <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", color: '#dd6b20', fontWeight: '700', width: '25px', textAlign: 'right' }}>{g.count}</span>
                </div>
              ))}
            </div>

            {/* Recent attacks */}
            <div style={s.sideCard}>
              <div style={s.cardTitle}>Recent Ransomware Victims</div>
              <table style={s.table}>
                <thead>
                  <tr>
                    <th style={s.th}>Victim</th>
                    <th style={s.th}>Ransomware Group</th>
                    <th style={s.th}>Sector</th>
                    <th style={s.th}>Country</th>
                    <th style={s.th}>Discovered</th>
                  </tr>
                </thead>
                <tbody>
                  {(ransomware?.attacks || []).map((a, i) => (
                    <tr key={`rwa-${a.id || i}`}>
                      <td style={{ ...s.td, fontWeight: '600', color: '#1a202c' }}>
                        {a.victim || 'Unknown'}
                        {a.source_url && <a href={a.source_url} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()} style={{ color: '#2c5282', marginLeft: '4px', fontSize: '8px' }}>↗</a>}
                      </td>
                      <td style={s.td}><span style={s.badge('#fffff0', '#975a16')}>{a.group}</span></td>
                      <td style={{ ...s.td, fontSize: '10px', color: '#718096' }}>{a.sector || '-'}</td>
                      <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', color: '#2c5282', fontWeight: '600' }}>{a.country || '-'}</td>
                      <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', whiteSpace: 'nowrap' }}>{fmtDate(a.date)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {(!ransomware?.attacks || ransomware.attacks.length === 0) && <div style={{ padding: '20px', textAlign: 'center', color: '#a0aec0', fontSize: '11px' }}>No ransomware data</div>}
            </div>
          </div>

          {/* Sector & Country breakdown */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
            {(ransomware?.sectors?.length || 0) > 0 && (
              <div style={s.sideCard}>
                <div style={s.cardTitle}>Targeted Sectors</div>
                {ransomware.sectors.map((sec, i) => (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 0', borderBottom: '1px solid #f1f3f5' }}>
                    <span style={{ fontSize: '11px', color: '#1a202c', flex: 1, fontWeight: i < 3 ? '700' : '400' }}>{sec.sector}</span>
                    <div style={{ width: '100px', height: '12px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${Math.min(100, (sec.count / (ransomware.sectors[0]?.count || 1)) * 100)}%`, background: '#6b46c1', borderRadius: '2px' }} />
                    </div>
                    <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", color: '#6b46c1', fontWeight: '700', width: '28px', textAlign: 'right' }}>{sec.count}</span>
                  </div>
                ))}
              </div>
            )}
            {(ransomware?.countries?.length || 0) > 0 && (
              <div style={s.sideCard}>
                <div style={s.cardTitle}>Targeted Countries</div>
                {ransomware.countries.map((co, i) => (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 0', borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                    onClick={() => goCountry(co.country)}>
                    <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', fontWeight: '700', color: '#2c5282', width: '28px' }}>{co.country}</span>
                    <div style={{ flex: 1, height: '12px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${Math.min(100, (co.count / (ransomware.countries[0]?.count || 1)) * 100)}%`, background: '#2c5282', borderRadius: '2px' }} />
                    </div>
                    <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", color: '#2c5282', fontWeight: '700', width: '28px', textAlign: 'right' }}>{co.count}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

const s = {
  page: { minHeight: '100vh', background: '#ffffff', color: '#4a5568', fontFamily: "'Inter', -apple-system, sans-serif", fontSize: '13px', display: 'flex', flexDirection: 'column' },
  topBar: { display: 'flex', alignItems: 'center', gap: '12px', height: '36px', padding: '0 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0', flexShrink: 0 },
  backBtn: { background: 'none', border: 'none', color: '#4a5568', cursor: 'pointer', fontSize: '11px', padding: '0' },
  title: { fontWeight: '700', color: '#6b46c1', fontSize: '12px', letterSpacing: '2px' },
  hBadge: { background: '#faf5ff', color: '#6b46c1', fontSize: '10px', padding: '1px 6px', borderRadius: '2px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '600' },
  statBar: { display: 'grid', gridTemplateColumns: 'repeat(6, 1fr)', gap: '1px', background: '#e2e8f0', borderBottom: '1px solid #e2e8f0', flexShrink: 0 },
  stat: { background: '#ffffff', padding: '8px 12px', textAlign: 'center' },
  statVal: { fontFamily: "'JetBrains Mono', monospace", fontSize: '20px', fontWeight: '700', color: '#1a202c' },
  statLbl: { fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px' },
  tabBar: { display: 'flex', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa', flexShrink: 0, overflowX: 'auto' },
  tabBtn: { padding: '8px 18px', fontSize: '10px', fontWeight: '700', letterSpacing: '0.5px', cursor: 'pointer', border: 'none', background: 'none', whiteSpace: 'nowrap' },
  panelHead: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa', position: 'sticky', top: 0, zIndex: 1 },
  panelTitle: { fontSize: '10px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600' },
  panelCount: { fontSize: '9px', color: '#718096', fontFamily: "'JetBrains Mono', monospace" },
  filterRow: { display: 'flex', alignItems: 'center', gap: '8px', padding: '6px 12px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa', flexShrink: 0 },
  filterInput: { background: '#f1f3f5', border: '1px solid #e2e8f0', borderRadius: '2px', color: '#4a5568', padding: '4px 8px', fontSize: '11px', outline: 'none' },
  threatRow: { display: 'flex', gap: '8px', padding: '6px 12px', borderBottom: '1px solid #f1f3f5', alignItems: 'flex-start' },
  badge: (bg, fg) => ({ fontSize: '8px', padding: '1px 5px', borderRadius: '2px', fontWeight: '600', textTransform: 'uppercase', background: bg, color: fg, display: 'inline-block' }),
  sideCard: { border: '1px solid #e2e8f0', borderRadius: '4px', padding: '12px', background: '#fafbfc', marginBottom: '12px' },
  cardTitle: { fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '700', marginBottom: '8px' },
  detailLabel: { fontSize: '9px', color: '#718096', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600', marginBottom: '4px' },
  table: { width: '100%', borderCollapse: 'collapse' },
  th: { textAlign: 'left', padding: '8px 12px', fontSize: '9px', color: '#718096', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa', position: 'sticky', top: 0, zIndex: 1 },
  td: { padding: '6px 12px', fontSize: '11px', borderBottom: '1px solid #f1f3f5', verticalAlign: 'top', color: '#4a5568' },
}
