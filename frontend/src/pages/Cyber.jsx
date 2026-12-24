import React, { useState, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { BarChart, Bar, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts'
import { timeAgo, fmtDate } from '../utils'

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

const TABS = ['OVERVIEW', 'CVE TRACKER', 'APT GROUPS', 'THREAT FEEDS', 'ATTACK SURFACE']

export default function CyberPage() {
  const params = new URLSearchParams(window.location.search)
  const navigate = useNavigate()
  const tabMap = { overview: 0, cve: 1, apt: 2, feeds: 3, surface: 4 }
  const initTab = params.get('threat') || params.get('severity') ? 1 : (tabMap[params.get('tab')] ?? 0)
  const [tab, setTab] = useState(initTab)
  const [stats, setStats] = useState(null)
  const [threats, setThreats] = useState([])
  const [actors, setActors] = useState([])
  const [feeds, setFeeds] = useState({ entries: [], feed_health: [] })
  const [kev, setKev] = useState([])
  const [loading, setLoading] = useState(true)

  const [expandedActor, setExpandedActor] = useState(null)
  const [expandedCve, setExpandedCve] = useState(params.get('threat') || null)
  const [cveSearch, setCveSearch] = useState('')
  const initSev = params.get('severity')
  const [cveFilter, setCveFilter] = useState(initSev || 'all')
  const [actorSearch, setActorSearch] = useState('')
  const [countryFilter, setCountryFilter] = useState('all')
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
    }).sort((a, b) => (b.severity || 0) - (a.severity || 0)),
    [threats, cveSearch, cveFilter, kevIds]
  )

  const filteredActors = useMemo(() =>
    actors.filter(a => {
      if (actorSearch && !(a.actor || '').toLowerCase().includes(actorSearch.toLowerCase()) &&
          !(a.aliases || []).some(al => (al || '').toLowerCase().includes(actorSearch.toLowerCase()))) return false
      if (countryFilter !== 'all' && a.country !== countryFilter) return false
      return true
    }).sort((a, b) => (b.active ? 1 : 0) - (a.active ? 1 : 0)),
    [actors, actorSearch, countryFilter]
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
      <div style={s.statBar}>
        <div style={s.stat}><div style={s.statVal}>{stats?.total || threats.length}</div><div style={s.statLbl}>Total Threats</div></div>
        <div style={s.stat}><div style={{ ...s.statVal, color: '#c53030' }}>{stats?.critical_cves || 0}</div><div style={s.statLbl}>Critical CVEs</div></div>
        <div style={s.stat}><div style={{ ...s.statVal, color: '#dd6b20' }}>{stats?.kev_exploited || 0}</div><div style={s.statLbl}>KEV Exploited</div></div>
        <div style={s.stat}><div style={{ ...s.statVal, color: '#6b46c1' }}>{stats?.apt_groups || actors.length}</div><div style={s.statLbl}>APT Groups</div></div>
        <div style={s.stat}><div style={{ ...s.statVal, color: '#2c5282' }}>{stats?.c2_servers || 0}</div><div style={s.statLbl}>C2 Servers</div></div>
        <div style={s.stat}><div style={{ ...s.statVal, color: '#975a16' }}>{stats?.total_30d || 0}</div><div style={s.statLbl}>New (30d)</div></div>
      </div>

      <div style={s.tabBar}>
        {TABS.map((t, i) => (
          <button key={t} style={{ ...s.tabBtn, borderBottom: tab === i ? '2px solid #6b46c1' : '2px solid transparent', color: tab === i ? '#1a202c' : '#a0aec0' }}
            onClick={() => setTab(i)}>{t}</button>
        ))}
      </div>

      {/* OVERVIEW */}
      {tab === 0 && (() => {
        const criticalKev = kev.slice(0, 8)
        const recentHighImpact = threats.filter(t => getSev(t.severity) === 'critical' || getSev(t.severity) === 'high')
          .filter(t => (t.description && t.description !== 'N/A' && t.description.toLowerCase() !== 'n/a') || (t.name && !t.name.includes('N/A'))).slice(0, 12)
        const c2Threats = threats.filter(t => (t.type || '').toLowerCase().includes('c2') || (t.type || '').toLowerCase().includes('botnet'))
        const topActors = actors.filter(a => a.active).slice(0, 8)
        const byCountry = {}
        actors.forEach(a => { if (a.country) byCountry[a.country] = (byCountry[a.country] || 0) + 1 })
        const topAptCountries = Object.entries(byCountry).sort((a, b) => b[1] - a[1]).slice(0, 10)

        return (
        <div style={{ flex: 1, overflow: 'auto', padding: '16px' }}>
          {/* Threat Landscape Summary */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '12px', marginBottom: '16px' }}>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #c53030' }}>
              <div style={s.cardTitle}>Critical Vulnerabilities</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '28px', fontWeight: '700', color: '#c53030' }}>{stats?.critical_cves || 0}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>{stats?.kev_exploited || 0} actively exploited in the wild (KEV)</div>
              <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '10px', marginTop: '4px', padding: 0 }}
                onClick={() => { setCveFilter('kev'); setTab(1) }}>View KEV list →</button>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #6b46c1' }}>
              <div style={s.cardTitle}>Threat Actors Tracked</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '28px', fontWeight: '700', color: '#6b46c1' }}>{actors.length}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>{actors.filter(a => a.active).length} currently active APT groups</div>
              <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '10px', marginTop: '4px', padding: 0 }}
                onClick={() => setTab(2)}>View APT groups →</button>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #2c5282' }}>
              <div style={s.cardTitle}>C2 Infrastructure</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '28px', fontWeight: '700', color: '#2c5282' }}>{stats?.c2_servers || c2Threats.length}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>Active command & control servers tracked</div>
              <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '10px', marginTop: '4px', padding: 0 }}
                onClick={() => { setFeedSource('abuse_feodo'); setTab(3) }}>View C2 feed →</button>
            </div>
            <div style={{ ...s.sideCard, borderLeft: '3px solid #38a169' }}>
              <div style={s.cardTitle}>Intelligence Feeds</div>
              <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '28px', fontWeight: '700', color: '#38a169' }}>{(feeds.feed_health || []).filter(f => f.count_7d > 0).length}/{(feeds.feed_health || []).length}</div>
              <div style={{ fontSize: '10px', color: '#718096' }}>feeds active and reporting</div>
              <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '10px', marginTop: '4px', padding: 0 }}
                onClick={() => setTab(3)}>View feed health →</button>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
            {/* KEV - Actively Exploited */}
            <div style={s.sideCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>Actively Exploited (KEV)</div>
                <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '9px' }}
                  onClick={() => { setCveFilter('kev'); setTab(1) }}>View all →</button>
              </div>
              {criticalKev.length === 0 && <div style={{ fontSize: '11px', color: '#a0aec0', padding: '8px 0' }}>No critical KEV entries in current window</div>}
              {criticalKev.map((t, i) => (
                <div key={`kev-${t.id || t.cve || i}-${i}`} style={{ display: 'flex', gap: '6px', padding: '4px 0', borderBottom: '1px solid #f1f3f5', alignItems: 'flex-start' }}>
                  <div style={{ width: '3px', minHeight: '20px', background: '#c53030', borderRadius: '2px', flexShrink: 0 }} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '700', color: '#c53030' }}>{t.cve || t.name}</span>
                      <span style={s.badge('#fff5f5', '#c53030')}>KEV</span>
                      <span style={{ marginLeft: 'auto', fontSize: '8px', color: '#a0aec0' }}>{timeAgo(t.date)}</span>
                    </div>
                    <div style={{ fontSize: '10px', color: '#4a5568', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {(t.description && t.description !== 'N/A') ? t.description : ((t.name || '').replace(/^CVE-\d{4}-\d+\s*[-—]\s*/, '') || 'No description')}
                    </div>
                    {t.cvss_score && <span style={{ fontSize: '8px', color: '#718096', fontFamily: "'JetBrains Mono', monospace" }}>CVSS {t.cvss_score}</span>}
                  </div>
                </div>
              ))}
            </div>

            {/* Recent High-Impact Threats */}
            <div style={s.sideCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <div style={s.cardTitle}>High-Impact Threats</div>
                <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '9px' }}
                  onClick={() => { setCveFilter('critical'); setTab(1) }}>View all →</button>
              </div>
              {recentHighImpact.slice(0, 8).map((t, i) => {
                const sev = getSev(t.severity)
                const sc = sevColors[sev]
                return (
                  <div key={`hi-${t.id || t.cve || i}-${i}`} style={{ display: 'flex', gap: '6px', padding: '4px 0', borderBottom: '1px solid #f1f3f5', alignItems: 'flex-start' }}>
                    <div style={{ width: '3px', minHeight: '20px', background: sc.bar, borderRadius: '2px', flexShrink: 0 }} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <span style={s.badge(sc.bg, sc.fg)}>{sev}</span>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '600', color: '#1a202c' }}>{t.cve || ''}</span>
                        {t.cvss_score && <span style={{ fontSize: '9px', fontFamily: "'JetBrains Mono', monospace", color: sc.fg }}>CVSS {t.cvss_score}</span>}
                        <span style={{ marginLeft: 'auto', fontSize: '8px', color: '#a0aec0' }}>{timeAgo(t.date)}</span>
                      </div>
                      <div style={{ fontSize: '10px', color: '#4a5568', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {(t.description && t.description !== 'N/A') ? t.description : ((t.name || '').replace(/^CVE-\d{4}-\d+\s*[-—]\s*/, '') || '-')}
                      </div>
                      {t.source_url && <a href={t.source_url} target="_blank" rel="noopener noreferrer" style={{ fontSize: '8px', color: '#2c5282' }}>View details ↗</a>}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '16px' }}>
            {/* Severity Distribution */}
            {stats?.severity_dist?.length > 0 && (
              <div style={s.sideCard}>
                <div style={s.cardTitle}>CVSS Severity Breakdown</div>
                <div style={{ height: '200px' }}>
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={stats.severity_dist} dataKey="count" nameKey="level" cx="50%" cy="50%" innerRadius={40} outerRadius={70}
                        label={({ level, count }) => `${level}: ${count}`} labelLine={true}>
                        {stats.severity_dist.map((_, i) => <Cell key={i} fill={(sevColors[stats.severity_dist[i]?.level] || sevColors.low).bar} />)}
                      </Pie>
                      <RTooltip contentStyle={{ fontSize: '10px' }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* APT Attribution Map */}
            <div style={s.sideCard}>
              <div style={s.cardTitle}>APT Groups by Country</div>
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
              <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '10px', marginTop: '6px', padding: 0 }}
                onClick={() => setTab(2)}>View all APT groups →</button>
            </div>

            {/* Feed Health */}
            <div style={s.sideCard}>
              <div style={s.cardTitle}>Intelligence Feed Status</div>
              {(feeds.feed_health || []).map((f, i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '5px 0', borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                  onClick={() => { setFeedSource(f.source); setTab(3) }}>
                  <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: f.count_7d > 0 ? '#38a169' : '#e53e3e', flexShrink: 0 }} />
                  <span style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', flex: 1 }}>{f.source.replace(/_/g, ' ')}</span>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', color: '#718096' }}>{f.count_7d}</span>
                  <span style={{ fontSize: '9px', color: '#a0aec0' }}>{timeAgo(f.last_update)}</span>
                </div>
              ))}
              {(!feeds.feed_health || feeds.feed_health.length === 0) && <div style={{ fontSize: '10px', color: '#a0aec0' }}>No feed data</div>}

              {/* Source breakdown */}
              {stats?.by_source?.length > 0 && (
                <div style={{ marginTop: '12px' }}>
                  <div style={{ ...s.cardTitle, marginBottom: '6px' }}>By Source (30d)</div>
                  {stats.by_source.slice(0, 6).map((src, i) => (
                    <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '2px 0' }}>
                      <span style={{ fontSize: '10px', color: '#4a5568', flex: 1 }}>{src.source}</span>
                      <div style={{ width: '60px', height: '10px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                        <div style={{ height: '100%', width: `${Math.min(100, (src.count / (stats.by_source[0]?.count || 1)) * 100)}%`, background: '#6b46c1', borderRadius: '2px' }} />
                      </div>
                      <span style={{ fontSize: '9px', fontFamily: "'JetBrains Mono', monospace", color: '#718096', width: '35px', textAlign: 'right' }}>{src.count}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Active APT Groups */}
          {topActors.length > 0 && (
            <div style={{ marginTop: '16px' }}>
              <div style={s.panelHead}><span style={s.panelTitle}>Active Threat Actors</span>
                <button style={{ background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '9px' }}
                  onClick={() => setTab(2)}>View all {actors.length} →</button>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '1px', background: '#e2e8f0' }}>
                {topActors.map((actor, i) => {
                  const mc = motColors[actor.motivation] || defaultMot
                  return (
                    <div key={`oa-${actor.id || actor.actor || i}-${i}`} style={{ background: '#ffffff', padding: '10px 12px', cursor: 'pointer' }}
                      onClick={() => setTab(2)}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                        <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: '#38a169', flexShrink: 0 }} />
                        <span style={{ fontSize: '12px', fontWeight: '700', color: '#1a202c' }}>{actor.actor}</span>
                      </div>
                      <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                        <span style={s.badge(mc.bg, mc.fg)}>{(actor.motivation || '').replace(/_/g, ' ')}</span>
                        {actor.country && <span style={{ fontSize: '9px', fontFamily: "'JetBrains Mono', monospace", color: '#2c5282', fontWeight: '700', cursor: 'pointer' }}
                          onClick={e => { e.stopPropagation(); goCountry(actor.country) }}>{actor.country}</span>}
                      </div>
                      {actor.sectors?.length > 0 && (
                        <div style={{ fontSize: '9px', color: '#718096', marginTop: '3px' }}>
                          Targets: {(actor.sectors || []).slice(0, 3).join(', ')}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}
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
            <input style={{ ...s.filterInput, width: '250px' }} placeholder="Search APT groups..." value={actorSearch} onChange={e => setActorSearch(e.target.value)} />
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
      {tab === 3 && (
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

      {/* ATTACK SURFACE */}
      {tab === 4 && (
        <div style={{ flex: 1, overflow: 'auto', padding: '16px' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
            {/* Top targeted countries */}
            <div style={s.sideCard}>
              <div style={s.cardTitle}>Top Targeted / Attributed Countries</div>
              {topTargetedCountries.map((c, i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '3px 0', cursor: 'pointer' }}
                  onClick={() => goCountry(c.country)}>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '700', color: '#2c5282', width: '30px' }}>{c.country}</span>
                  <div style={{ flex: 1, height: '12px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                    <div style={{ height: '100%', width: `${Math.min(100, (c.count / (topTargetedCountries[0]?.count || 1)) * 100)}%`, background: '#c53030', borderRadius: '2px' }} />
                  </div>
                  <span style={{ fontSize: '9px', fontFamily: "'JetBrains Mono', monospace", color: '#718096', width: '25px', textAlign: 'right' }}>{c.count}</span>
                </div>
              ))}
            </div>

            {/* Top targeted sectors */}
            <div style={s.sideCard}>
              <div style={s.cardTitle}>Targeted Sectors</div>
              <div style={{ height: '300px' }}>
                <ResponsiveContainer>
                  <BarChart data={topSectors} layout="vertical">
                    <XAxis type="number" tick={{ fontSize: 9 }} />
                    <YAxis dataKey="sector" type="category" tick={{ fontSize: 8 }} width={120} />
                    <RTooltip contentStyle={{ fontSize: '10px' }} />
                    <Bar dataKey="count" fill="#6b46c1" radius={[0, 2, 2, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* APT groups by country */}
            <div style={s.sideCard}>
              <div style={s.cardTitle}>APT Groups by Attribution Country</div>
              {(() => {
                const byCountry = {}
                actors.forEach(a => { if (a.country) byCountry[a.country] = (byCountry[a.country] || 0) + 1 })
                return Object.entries(byCountry).sort((a, b) => b[1] - a[1]).map(([c, n], i) => (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '3px 0', cursor: 'pointer' }}
                    onClick={() => goCountry(c)}>
                    <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '700', color: '#2c5282', width: '30px' }}>{c}</span>
                    <div style={{ flex: 1, height: '12px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${Math.min(100, (n / (Object.values(byCountry).sort((a, b) => b - a)[0] || 1)) * 100)}%`, background: '#6b46c1', borderRadius: '2px' }} />
                    </div>
                    <span style={{ fontSize: '9px', fontFamily: "'JetBrains Mono', monospace", color: '#718096', width: '25px', textAlign: 'right' }}>{n}</span>
                  </div>
                ))
              })()}
            </div>

            {/* Threat type distribution pie */}
            {stats?.by_type?.length > 0 && (
              <div style={s.sideCard}>
                <div style={s.cardTitle}>Threat Type Distribution (30d)</div>
                <div style={{ height: '250px' }}>
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={stats.by_type.slice(0, 8)} dataKey="count" nameKey="type" cx="50%" cy="50%" outerRadius={80}
                        label={({ type }) => type?.slice(0, 12)} labelLine={false}>
                        {stats.by_type.slice(0, 8).map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                      </Pie>
                      <RTooltip contentStyle={{ fontSize: '10px' }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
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
