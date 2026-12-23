import React, { useState, useEffect, useRef, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { AreaChart, Area, BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import WorldMap from './components/WorldMap'
import ThreatFeed from './components/ThreatFeed'
import { timeAgo, riskColor, fmtNum } from './utils'
import { useAuth } from './AuthContext'


const evtColorMap = {
  conflict: { bg: '#fff5f5', fg: '#c53030' },
  cooperation: { bg: '#f0fff4', fg: '#276749' },
  economic: { bg: '#fffff0', fg: '#975a16' },
  economic_crisis: { bg: '#fffff0', fg: '#975a16' },
  cyber: { bg: '#faf5ff', fg: '#6b46c1' },
  cyber_attack: { bg: '#faf5ff', fg: '#6b46c1' },
  diplomatic: { bg: '#ebf8ff', fg: '#2c5282' },
  policy: { bg: '#ebf8ff', fg: '#4299e1' },
  protest: { bg: '#fff5f5', fg: '#c53030' },
  terrorism: { bg: '#fff5f5', fg: '#f56565' },
  election: { bg: '#f0fff4', fg: '#276749' },
  natural_disaster: { bg: '#fffff0', fg: '#ed8936' },
}

const sentColor = v => { if (typeof v === 'number') return v > 0.2 ? '#38a169' : v < -0.2 ? '#e53e3e' : '#d69e2e'; return '#4a5568' }

const s = {
  app: { minHeight: '100vh', background: '#ffffff', color: '#4a5568', fontFamily: "'Inter', -apple-system, sans-serif", fontSize: '13px' },

  topBar: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    height: '40px', padding: '0 20px', background: '#1a365d',
    borderBottom: '1px solid #2a4a7f', fontSize: '11px',
  },
  brand: { display: 'flex', alignItems: 'center', gap: '10px' },
  brandMark: { width: '22px', height: '22px', flexShrink: 0 },
  brandName: { fontWeight: '800', color: '#ffffff', letterSpacing: '4px', fontSize: '13px' },
  brandSep: { width: '1px', height: '16px', background: 'rgba(255,255,255,0.15)' },
  brandSub: { color: 'rgba(255,255,255,0.5)', fontSize: '9px', letterSpacing: '1.5px', fontWeight: '500', textTransform: 'uppercase' },
  topNav: { display: 'flex', alignItems: 'center', gap: '2px' },
  topRight: { display: 'flex', alignItems: 'center', gap: '12px', color: 'rgba(255,255,255,0.7)' },
  statusDot: { width: '6px', height: '6px', borderRadius: '50%', background: '#68d391', display: 'inline-block', marginRight: '4px' },
  navBtn: {
    background: 'none', border: 'none', color: 'rgba(255,255,255,0.75)', cursor: 'pointer',
    fontSize: '10px', padding: '6px 12px', letterSpacing: '1.5px', fontWeight: '600',
    textTransform: 'uppercase', borderRadius: '2px', transition: 'all 0.15s',
  },
  searchWrap: { position: 'relative' },
  searchInput: {
    background: 'rgba(255,255,255,0.08)', border: '1px solid rgba(255,255,255,0.12)', borderRadius: '3px',
    color: '#e2e8f0', padding: '5px 10px', fontSize: '11px', width: '200px',
    outline: 'none', transition: 'all 0.15s',
  },
  searchDropdown: {
    position: 'absolute', top: '100%', left: 0, right: 0, background: '#ffffff',
    border: '1px solid #e2e8f0', borderTop: 'none', zIndex: 100, maxHeight: '240px',
    overflow: 'auto', borderRadius: '0 0 4px 4px', boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
  },
  searchItem: {
    display: 'flex', alignItems: 'center', gap: '8px', padding: '6px 10px',
    borderBottom: '1px solid #f1f3f5', cursor: 'pointer', fontSize: '11px',
    transition: 'background 0.1s',
  },

  body: { display: 'grid', gridTemplateColumns: '1fr 320px', height: 'calc(100vh - 36px)' },

  mainCol: { overflow: 'auto', borderRight: '1px solid #e2e8f0' },

  statBar: {
    display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0',
  },
  stat: {
    flex: 1, padding: '8px 12px', borderRight: '1px solid #e2e8f0',
    display: 'flex', flexDirection: 'column', gap: '1px',
  },
  statRow: { display: 'flex', alignItems: 'center', gap: '6px' },
  statValue: { fontFamily: "'JetBrains Mono', 'Cascadia Code', monospace", fontSize: '18px', fontWeight: '600', color: '#1a202c' },
  statLabel: { fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px' },

  mapSection: { position: 'relative', borderBottom: '1px solid #e2e8f0' },
  mapOverlay: {
    position: 'absolute', top: '8px', left: '12px', zIndex: 10,
    background: 'rgba(255,255,255,0.92)', padding: '6px 10px', borderRadius: '3px',
    fontSize: '9px', color: '#4a5568', letterSpacing: '1px', textTransform: 'uppercase',
  },

  bottomGrid: { display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', borderBottom: '1px solid #e2e8f0' },

  panel: { borderRight: '1px solid #e2e8f0', overflow: 'hidden', display: 'flex', flexDirection: 'column' },
  panelHead: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '8px 12px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa',
  },
  panelTitle: { fontSize: '10px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600' },
  panelBody: { flex: 1, overflow: 'auto', maxHeight: '300px' },

  riskRow: {
    display: 'flex', alignItems: 'center', padding: '6px 12px',
    borderBottom: '1px solid #f1f3f5', cursor: 'pointer', gap: '8px',
    transition: 'background 0.1s',
  },
  riskCode: { fontFamily: 'monospace', fontSize: '12px', fontWeight: '700', color: '#1a202c', minWidth: '36px' },
  riskName: { fontSize: '12px', color: '#718096', flex: 1 },
  riskScore: { fontFamily: 'monospace', fontSize: '12px', fontWeight: '600', minWidth: '32px', textAlign: 'right' },
  riskBar: { width: '60px', height: '3px', background: '#f1f3f5', borderRadius: '1px', overflow: 'hidden' },

  sidebar: { display: 'flex', flexDirection: 'column', overflow: 'auto', background: '#f8f9fa' },
  sidePanel: { borderBottom: '1px solid #e2e8f0', display: 'flex', flexDirection: 'column' },
  sidePanelHead: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '8px 12px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa',
  },
  sidePanelBody: { flex: 1, overflow: 'auto' },

}

export default function App() {
  const navigate = useNavigate()
  const { logout } = useAuth()
  const [dashboard, setDashboard] = useState(null)
  const [alerts, setAlerts] = useState([])
  const [threats, setThreats] = useState([])
  const [heatmap, setHeatmap] = useState([])
  const [countries, setCountries] = useState([])
  const [lastUpdate, setLastUpdate] = useState(null)

  const [news, setNews] = useState([])
  const [conflicts, setConflicts] = useState([])
  const [timeline, setTimeline] = useState([])
  const [sparklines, setSparklines] = useState(null)
  const [categories, setCategories] = useState(null)
  const [situations, setSituations] = useState([])
  const [correlations, setCorrelations] = useState([])
  const [politicalOverview, setPoliticalOverview] = useState(null)
  const [compoundRisks, setCompoundRisks] = useState([])
  const [escalation, setEscalation] = useState([])
  const [timeRange, setTimeRange] = useState(7)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [searchOpen, setSearchOpen] = useState(false)
  const searchTimer = useRef(null)

  // Deduplicate situations by normalized title
  const dedupedSituations = useMemo(() => {
    const seen = new Set()
    return situations.filter(sit => {
      const normalized = (sit.name || '').toLowerCase().trim().replace(/\s+/g, ' ').replace(/[…\.\!\?]+$/, '')
      const prefix = normalized.slice(0, 60)
      if (seen.has(normalized) || seen.has(prefix)) return false
      seen.add(normalized)
      seen.add(prefix)
      return true
    })
  }, [situations])

  // Deduplicate news by normalized title
  const dedupedNews = useMemo(() => {
    const seen = new Set()
    return news.filter(n => {
      const normalized = (n.title || '').toLowerCase().trim().replace(/\s+/g, ' ').replace(/[…\.\!\?]+$/, '')
      const prefix = normalized.slice(0, 60)
      if (seen.has(normalized) || seen.has(prefix)) return false
      seen.add(normalized)
      seen.add(prefix)
      return true
    })
  }, [news])

  const fetchData = async () => {
    try {
      const [dRes, aRes, tRes, hRes, cRes, nRes, cfRes, tlRes] = await Promise.all([
        fetch('/api/dashboard'), fetch('/api/alerts?days=3&limit=30'),
        fetch('/api/cyber?days=3&limit=30'), fetch('/api/heatmap'),
        fetch('/api/countries'), fetch(`/api/news?days=${timeRange}&limit=30`),
        fetch('/api/conflicts?status=active_combat'),
        fetch(`/api/timeline?days=${timeRange}`),
      ])
      const ensureArray = v => Array.isArray(v) ? v : []
      setDashboard(await dRes.json().catch(() => null))
      setAlerts(ensureArray(await aRes.json().catch(() => [])))
      setThreats(ensureArray(await tRes.json().catch(() => [])))
      setHeatmap(ensureArray(await hRes.json().catch(() => [])))
      setCountries(ensureArray(await cRes.json().catch(() => [])))
      setNews(ensureArray(await nRes.json().catch(() => [])))
      setConflicts(ensureArray(await cfRes.json().catch(() => [])))
      setTimeline(ensureArray(await tlRes.json().catch(() => [])))
      setLastUpdate(new Date())
    } catch (e) { console.error(e) }
    try {
      const [spRes, catRes, sitRes] = await Promise.all([
        fetch('/api/stats/sparklines'),
        fetch('/api/explore/categories'),
        fetch('/api/explore/situations'),
      ])
      if (spRes.ok) setSparklines(await spRes.json())
      if (catRes.ok) setCategories(await catRes.json())
      if (sitRes.ok) setSituations(await sitRes.json())
    } catch (e) { /* graceful fallback */ }
    try {
      const [corrRes, polRes, crRes] = await Promise.all([
        fetch('/api/correlations?limit=20'),
        fetch('/api/political/overview'),
        fetch('/api/compound-risks'),
      ])
      if (corrRes.ok) setCorrelations(await corrRes.json())
      if (polRes.ok) setPoliticalOverview(await polRes.json())
      if (crRes.ok) setCompoundRisks(await crRes.json())
    } catch (e) { /* graceful fallback */ }
    try {
      const escRes = await fetch('/api/analysis/escalation-forecast')
      if (escRes.ok) setEscalation(await escRes.json())
    } catch (e) { /* graceful fallback */ }
  }

  const handleSearch = q => {
    setSearchQuery(q)
    if (searchTimer.current) clearTimeout(searchTimer.current)
    if (!q || q.length < 2) { setSearchResults([]); setSearchOpen(false); return }
    searchTimer.current = setTimeout(async () => {
      try {
        const r = await fetch(`/api/search?q=${encodeURIComponent(q)}`)
        const data = await r.json()
        setSearchResults(data)
        setSearchOpen(true)
      } catch (e) { console.error(e) }
    }, 400)
  }

  const handleSearchSelect = item => {
    setSearchOpen(false)
    setSearchQuery('')
    if (item.type === 'country') navigate(`/country/${item.id}`)
    else if (item.type === 'actor') navigate('/actors')
    else if (item.type === 'conflict') navigate('/conflicts')
    else if (item.type === 'entity') navigate('/intel')
  }

  useEffect(() => { fetchData(); const i = setInterval(fetchData, 60000); return () => clearInterval(i) }, [timeRange])

  const countryName = code => countries.find(c => c.code === code)?.name || code
  const stats = dashboard?.stats || {}
  const topRisk = dashboard?.top_risk_countries || []

  return (
    <div style={s.app}>
      {/* Top bar */}
      <div style={s.topBar}>
        <div style={s.brand}>
          <svg style={s.brandMark} viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">
            <path d="M6 22 L16 8 L26 22" fill="none" stroke="#63b3ed" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/>
            <circle cx="16" cy="15" r="3" fill="none" stroke="rgba(255,255,255,0.6)" strokeWidth="1.5"/>
            <circle cx="16" cy="15" r="1" fill="#63b3ed"/>
          </svg>
          <span style={s.brandName}>VANTAGE</span>
          <span style={s.brandSep} />
          <span style={s.brandSub}>GEOPOLITICAL INTELLIGENCE</span>
        </div>
        <div style={s.topNav}>
          <span style={s.brandSep} />
          <button style={s.navBtn} onClick={() => navigate('/explore')}>EXPLORE</button>
          <button style={s.navBtn} onClick={() => navigate('/actors')}>PEOPLE</button>
          <button style={s.navBtn} onClick={() => navigate('/cyber')}>CYBER</button>
          <button style={s.navBtn} onClick={() => navigate('/conflicts')}>CONFLICTS</button>
          <button style={s.navBtn} onClick={() => navigate('/markets')}>MARKETS</button>
          <button style={s.navBtn} onClick={() => navigate('/analysis')}>ANALYSIS</button>
          <button style={s.navBtn} onClick={() => navigate('/intel')}>INTEL</button>
        </div>
        <div style={s.topRight}>
          <div style={s.searchWrap}>
            <input
              style={s.searchInput}
              placeholder="Search intelligence..."
              value={searchQuery}
              onChange={e => handleSearch(e.target.value)}
              onBlur={() => setTimeout(() => setSearchOpen(false), 200)}
              onFocus={() => { if (searchResults.length) setSearchOpen(true) }}
            />
            {searchOpen && searchResults.length > 0 && (
              <div style={s.searchDropdown}>
                {searchResults.map((r, i) => (
                  <div key={i} style={s.searchItem}
                    onMouseDown={() => handleSearchSelect(r)}
                    onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                    onMouseOut={e => e.currentTarget.style.background = 'transparent'}>
                    <span style={{
                      fontSize: '8px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                      textTransform: 'uppercase', letterSpacing: '0.3px',
                      background: r.type === 'country' ? '#ebf8ff' : r.type === 'actor' ? '#faf5ff' : r.type === 'conflict' ? '#fff5f5' : '#f0fff4',
                      color: r.type === 'country' ? '#2c5282' : r.type === 'actor' ? '#6b46c1' : r.type === 'conflict' ? '#c53030' : '#276749',
                    }}>{r.type}</span>
                    <span style={{ color: '#1a202c', fontSize: '11px' }}>{r.name}</span>
                    {r.sub && <span style={{ color: '#4a5568', fontSize: '9px', marginLeft: 'auto' }}>{r.sub}</span>}
                  </div>
                ))}
              </div>
            )}
          </div>
          <span style={{ fontSize: '10px', fontWeight: '600', letterSpacing: '1px' }}><span style={s.statusDot} />LIVE</span>
          {lastUpdate && <span style={{ fontSize: '10px', opacity: 0.5 }}>{lastUpdate.toLocaleTimeString()}</span>}
          <span style={{ width: '1px', height: '16px', background: 'rgba(255,255,255,0.15)' }} />
          <button style={s.navBtn} onClick={() => navigate('/settings')}>SETTINGS</button>
          <button style={{ ...s.navBtn, color: 'rgba(255,255,255,0.5)' }} onClick={logout}>LOGOUT</button>
        </div>
      </div>

      <div style={s.body}>
        {/* Main column */}
        <div style={s.mainCol}>
          {/* Stat bar with sparklines */}
          <div style={s.statBar}>
            {[
              { key: 'news_articles_7d', label: 'Stories', spark: 'stories', color: '#2c5282', to: '/explore' },
              { key: 'cyber_threats_7d', label: 'Cyber Threats', spark: 'cyber_threats', color: '#6b46c1', to: '/cyber' },
              { key: 'active_conflicts', label: 'Conflicts', spark: 'conflicts', color: '#dd6b20', warn: true, to: '/conflicts' },
              { key: 'events_7d', label: 'Events', spark: 'events', color: '#4a5568', to: '/explore' },
              { key: 'tracked_actors', label: 'Leaders', color: '#2b6cb0', to: '/actors' },
              { key: 'active_correlations', label: 'Correlations', color: '#38a169', to: '/analysis' },
            ].map((item, idx, arr) => {
              const val = stats[item.key] || 0
              const sparkData = item.spark && sparklines?.[item.spark]
              return (
                <div key={item.key} style={{ ...s.stat, borderRight: idx === arr.length - 1 ? 'none' : '1px solid #e2e8f0', cursor: item.to ? 'pointer' : 'default', transition: 'background 0.15s' }}
                  onClick={() => item.to && navigate(item.to)}
                  onMouseEnter={e => { if (item.to) e.currentTarget.style.background = '#f1f3f5' }}
                  onMouseLeave={e => { e.currentTarget.style.background = '' }}>
                  <div style={s.statRow}>
                    <div style={{ ...s.statValue, color: item.warn && val > 0 ? item.color : '#1a202c', fontSize: '17px' }}>
                      {fmtNum(val)}
                    </div>
                    {sparkData && sparkData.length > 0 && (
                      <ResponsiveContainer width={56} height={20}>
                        <BarChart data={sparkData.map(v => ({ v }))} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
                          <Bar dataKey="v" fill={item.color} radius={[1, 1, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    )}
                  </div>
                  <div style={s.statLabel}>{item.label}</div>
                </div>
              )
            })}
            <div style={{ ...s.stat, borderRight: 'none', cursor: 'pointer', transition: 'background 0.15s' }}
              onClick={() => { const el = document.querySelector('[data-section="map"]'); if (el) el.scrollIntoView({ behavior: 'smooth' }) }}
              onMouseEnter={e => { e.currentTarget.style.background = '#f1f3f5' }}
              onMouseLeave={e => { e.currentTarget.style.background = '' }}>
              <div style={s.statRow}>
                <div style={{ ...s.statValue, fontSize: '17px' }}>{heatmap.length}</div>
              </div>
              <div style={s.statLabel}>Countries</div>
            </div>
          </div>

          {/* Category breakdown bar */}
          {categories && categories.categories && categories.categories.length > 0 && (
            <div style={{ padding: '6px 12px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                <span style={{ fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600' }}>
                  Stories by type
                </span>
                <span style={{ fontSize: '9px', color: '#a0aec0' }}>{categories.total} today</span>
              </div>
              <div style={{ display: 'flex', height: '6px', borderRadius: '3px', overflow: 'hidden', marginBottom: '5px' }}>
                {categories.categories.filter(c => c.count > 0).map(c => (
                  <div key={c.type} style={{
                    flex: c.count, background: c.color, minWidth: c.pct > 2 ? '4px' : '2px',
                  }} title={`${c.label}: ${c.count} (${c.pct}%)`} />
                ))}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                {categories.categories.filter(c => c.count > 0).map(c => (
                  <span key={c.type} style={{ display: 'flex', alignItems: 'center', gap: '3px', fontSize: '9px', color: '#718096' }}>
                    <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: c.color, flexShrink: 0 }} />
                    {c.label} <span style={{ color: '#4a5568', fontFamily: 'monospace' }}>{c.count}</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Map */}
          <div style={s.mapSection} data-section="map">
            <div style={s.mapOverlay}>Global Risk Assessment</div>
            <WorldMap data={heatmap} />
          </div>

          {/* Timeline Charts */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', borderBottom: '1px solid #e2e8f0' }}>
            <div style={{ borderRight: '1px solid #e2e8f0', padding: '0' }}>
              <div style={{ ...s.panelHead, justifyContent: 'space-between' }}>
                <span style={s.panelTitle}>Event Volume</span>
                <div style={{ display: 'flex', gap: '2px' }}>
                  {[1, 3, 7, 14, 30, 90, 365].map(d => (
                    <button key={d} onClick={() => setTimeRange(d)} style={{
                      background: timeRange === d ? '#ebf8ff' : 'transparent',
                      border: '1px solid ' + (timeRange === d ? '#2b6cb0' : '#e2e8f0'),
                      color: timeRange === d ? '#2c5282' : '#4a5568',
                      fontSize: '9px', padding: '1px 6px', borderRadius: '2px', cursor: 'pointer',
                      fontWeight: timeRange === d ? '700' : '400',
                    }}>{d >= 365 ? '1y' : d >= 90 ? '3m' : `${d}d`}</button>
                  ))}
                </div>
              </div>
              <div style={{ height: '140px', padding: '8px 4px 0 0' }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={timeline} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id="gConflict" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#e53e3e" stopOpacity={0.4} />
                        <stop offset="100%" stopColor="#e53e3e" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="gCyber" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#6b46c1" stopOpacity={0.4} />
                        <stop offset="100%" stopColor="#6b46c1" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="gEcon" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#975a16" stopOpacity={0.4} />
                        <stop offset="100%" stopColor="#975a16" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="gDiplo" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#2c5282" stopOpacity={0.4} />
                        <stop offset="100%" stopColor="#2c5282" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#718096' }} tickFormatter={v => v.slice(5)} stroke="#e2e8f0" />
                    <YAxis tick={{ fontSize: 9, fill: '#718096' }} stroke="#e2e8f0" width={30} />
                    <RTooltip contentStyle={{ background: '#f8f9fa', border: '1px solid #e2e8f0', fontSize: '10px', color: '#4a5568' }} />
                    <Area type="monotone" dataKey={d => d.types?.conflict || 0} name="Conflict" stackId="1" stroke="#e53e3e" fill="url(#gConflict)" />
                    <Area type="monotone" dataKey={d => (d.types?.cyber_attack || 0) + (d.types?.cyber || 0)} name="Cyber" stackId="1" stroke="#6b46c1" fill="url(#gCyber)" />
                    <Area type="monotone" dataKey={d => (d.types?.economic_crisis || 0) + (d.types?.economic || 0)} name="Economic" stackId="1" stroke="#975a16" fill="url(#gEcon)" />
                    <Area type="monotone" dataKey={d => (d.types?.diplomatic || 0) + (d.types?.cooperation || 0)} name="Diplomatic" stackId="1" stroke="#2c5282" fill="url(#gDiplo)" />
                    <Area type="monotone" dataKey={d => (d.types?.protest || 0) + (d.types?.terrorism || 0)} name="Unrest" stackId="1" stroke="#c53030" fill="url(#gConflict)" />
                    <Area type="monotone" dataKey={d => (d.types?.policy || 0) + (d.types?.election || 0) + (d.types?.natural_disaster || 0)} name="Policy/Other" stackId="1" stroke="#718096" fillOpacity={0.3} fill="#718096" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div style={{ padding: '0' }}>
              <div style={s.panelHead}>
                <span style={s.panelTitle}>Sentiment Trend</span>
                <span style={{ fontSize: '9px', color: '#4a5568' }}>{timeRange}d range</span>
              </div>
              <div style={{ height: '140px', padding: '8px 4px 0 0' }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={timeline} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#718096' }} tickFormatter={v => v.slice(5)} stroke="#e2e8f0" />
                    <YAxis domain={[-1, 1]} tick={{ fontSize: 9, fill: '#718096' }} stroke="#e2e8f0" width={30} />
                    <RTooltip contentStyle={{ background: '#f8f9fa', border: '1px solid #e2e8f0', fontSize: '10px', color: '#4a5568' }}
                      formatter={v => [v?.toFixed(3), 'Sentiment']} />
                    <Line type="monotone" dataKey="avg_sentiment" name="Sentiment" stroke="#48bb78" strokeWidth={2} dot={{ r: 3, fill: '#48bb78' }} />
                    <Line type="monotone" dataKey={() => 0} stroke="#4a5568" strokeDasharray="5 5" strokeWidth={1} dot={false} name="Neutral" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Trending Situations */}
          {dedupedSituations.length > 0 && (
            <div style={{ borderBottom: '1px solid #e2e8f0' }}>
              <div style={s.panelHead}>
                <span style={s.panelTitle}>Trending Situations</span>
                <span style={{ fontSize: '9px', color: '#4a5568' }}>{dedupedSituations.length} active</span>
              </div>
              <div style={{ display: 'flex', gap: '0', overflowX: 'auto', background: '#f8f9fa' }}>
                {dedupedSituations.slice(0, 12).map((sit, i) => {
                  const ec = evtColorMap[sit.type] || { bg: '#ebf8ff', fg: '#2b6cb0' }
                  const sitArticles = Array.isArray(sit.articles) ? sit.articles : []
                  return (
                    <div key={`sit-${sit.id || i}-${i}`} style={{
                      minWidth: '220px', maxWidth: '280px', padding: '8px 12px',
                      borderRight: '1px solid #e2e8f0',
                      borderLeft: `2px solid ${ec.fg}`,
                      display: 'flex', flexDirection: 'column', gap: '4px',
                      cursor: 'pointer', transition: 'background 0.1s',
                    }}
                      onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                      onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                      onClick={() => navigate(`/explore?tab=situations&q=${encodeURIComponent(sit.name)}`)}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <span style={{
                          fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                          textTransform: 'uppercase', letterSpacing: '0.3px',
                          background: ec.bg, color: ec.fg,
                        }}>Situation</span>
                        {sit.is_new && (
                          <span style={{
                            fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '700',
                            background: '#f0fff4', color: '#48bb78',
                          }}>NEW</span>
                        )}
                        {sit.velocity > 1.5 && (
                          <span style={{
                            fontSize: '8px', fontWeight: '700', color: '#48bb78', fontFamily: 'monospace',
                          }}>↗ {sit.velocity.toFixed(1)}x</span>
                        )}
                      </div>
                      <div style={{
                        fontSize: '11px', color: '#1a202c', fontWeight: '600',
                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                      }}>{sit.name}</div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '9px', color: '#4a5568' }}>
                        <span>{sit.article_count} stories</span>
                        {sit.countries && sit.countries.length > 0 && (
                          <span style={{ fontFamily: 'monospace', color: '#2c5282' }}>{sit.countries.slice(0, 3).join(', ')}</span>
                        )}
                      </div>
                      {sitArticles.length > 0 && (
                        <div style={{ marginTop: '2px', borderTop: '1px solid #e2e8f0', paddingTop: '4px' }}>
                          {sitArticles.slice(0, 2).map((art, j) => (
                            <a key={j} href={art.url} target="_blank" rel="noopener noreferrer"
                              onClick={e => e.stopPropagation()}
                              style={{
                                display: 'block', fontSize: '9px', color: '#2c5282', textDecoration: 'none',
                                padding: '2px 0', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                              }}
                              onMouseOver={e => e.target.style.textDecoration = 'underline'}
                              onMouseOut={e => e.target.style.textDecoration = 'none'}>
                              {art.title || 'Article'}
                            </a>
                          ))}
                          {sitArticles.length > 2 && (
                            <span style={{ fontSize: '8px', color: '#718096' }}>+{sitArticles.length - 2} more</span>
                          )}
                        </div>
                      )}
                      {sit.sentiment_bar && (
                        <div style={{ display: 'flex', height: '3px', borderRadius: '2px', overflow: 'hidden' }}>
                          {sit.sentiment_bar.negative > 0 && <div style={{ flex: sit.sentiment_bar.negative, background: '#e53e3e' }} />}
                          {sit.sentiment_bar.neutral > 0 && <div style={{ flex: sit.sentiment_bar.neutral, background: '#d69e2e' }} />}
                          {sit.sentiment_bar.positive > 0 && <div style={{ flex: sit.sentiment_bar.positive, background: '#48bb78' }} />}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Bottom panels */}
          <div style={s.bottomGrid}>
            {/* Risk table */}
            <div style={s.panel}>
              <div style={s.panelHead}>
                <span style={s.panelTitle}>Risk Assessment</span>
                <span style={{ fontSize: '9px', color: '#4a5568' }}>{topRisk.length} countries</span>
              </div>
              <div style={s.panelBody}>
                {topRisk.map(c => (
                  <div key={c.code} style={s.riskRow}
                    onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                    onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                    onClick={() => navigate(`/country/${c.code}`)}>
                    <span style={s.riskCode}>{c.code}</span>
                    <span style={s.riskName}>{countryName(c.code)}</span>
                    <div style={s.riskBar}>
                      <div style={{ height: '100%', width: `${c.overall_risk}%`, background: riskColor(c.overall_risk), borderRadius: '1px' }} />
                    </div>
                    <span style={{ ...s.riskScore, color: riskColor(c.overall_risk) }}>
                      {(c.overall_risk || 0).toFixed(0)}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Intelligence Feed (News) — rich story cards */}
            <div style={s.panel}>
              <div style={s.panelHead}>
                <span style={s.panelTitle}>Intelligence Feed</span>
                <span style={{ fontSize: '9px', color: '#4a5568' }}>{dedupedNews.length} stories</span>
              </div>
              <div style={s.panelBody}>
                {dedupedNews.length === 0 && (
                  <div style={{ padding: '20px', textAlign: 'center', color: '#a0aec0', fontSize: '11px' }}>No recent articles</div>
                )}
                {dedupedNews.map((n, i) => {
                  const ec = evtColorMap[n.event_type] || { bg: '#ebf8ff', fg: '#2b6cb0' }
                  return (
                    <div key={`news-${n.id || i}-${i}`} style={{
                      padding: '6px 10px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
                      borderLeft: n.severity >= 0.7 ? '2px solid #e53e3e' : n.severity >= 0.4 ? '2px solid #dd6b20' : '2px solid transparent',
                      transition: 'background 0.1s',
                    }}
                      onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                      onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                      onClick={() => n.url && window.open(n.url, '_blank')}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px', marginBottom: '2px' }}>
                        <span style={{
                          width: '5px', height: '5px', borderRadius: '50%', flexShrink: 0,
                          background: sentColor(n.sentiment),
                        }} />
                        {n.event_type && (
                          <span style={{
                            fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                            textTransform: 'uppercase', letterSpacing: '0.3px', whiteSpace: 'nowrap',
                            background: ec.bg, color: ec.fg,
                          }}>{(n.event_type || '').replace(/_/g, ' ')}</span>
                        )}
                        {n.country_codes && n.country_codes.length > 0 && (
                          <span style={{ display: 'flex', gap: '3px' }}>
                            {n.country_codes.slice(0, 2).map(cc => (
                              <span key={cc} style={{ fontSize: '8px', fontFamily: 'monospace', color: '#2c5282', cursor: 'pointer' }}
                                onClick={e => { e.stopPropagation(); navigate(`/country/${cc}`) }}>{cc}</span>
                            ))}
                          </span>
                        )}
                        <span style={{ marginLeft: 'auto', fontSize: '8px', color: '#a0aec0', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                          {timeAgo(n.date)}
                        </span>
                      </div>
                      <div style={{
                        fontSize: '11px', color: '#1a202c', fontWeight: '500', lineHeight: '1.3',
                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                      }} title={n.title}>{n.title}</div>
                      <div style={{ fontSize: '8px', color: '#4a5568', marginTop: '1px' }}>
                        {n.source}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Active Conflicts */}
            <div style={s.panel}>
              <div style={s.panelHead}>
                <span style={s.panelTitle}>Active Conflicts</span>
                <span style={{ fontSize: '9px', color: '#4a5568' }}>{conflicts.length}</span>
              </div>
              <div style={s.panelBody}>
                {conflicts.length === 0 && (
                  <div style={{ padding: '20px', textAlign: 'center', color: '#a0aec0', fontSize: '11px' }}>No active conflicts</div>
                )}
                {conflicts.map((c, i) => {
                  const statusColors = {
                    active_combat: { bg: '#fff5f5', fg: '#c53030' },
                    escalating: { bg: '#fffff0', fg: '#975a16' },
                    ceasefire: { bg: '#fffff0', fg: '#d69e2e' },
                    frozen: { bg: '#ebf8ff', fg: '#2c5282' },
                    resolved: { bg: '#f0fff4', fg: '#276749' },
                  }
                  const sc = statusColors[c.status] || { bg: '#ebf8ff', fg: '#2b6cb0' }
                  const trendMap = { escalating: { arrow: '↑', color: '#e53e3e' }, stable: { arrow: '→', color: '#d69e2e' }, 'de-escalating': { arrow: '↓', color: '#38a169' } }
                  const tr = trendMap[c.trend] || { arrow: '-', color: '#4a5568' }
                  const fmtNum = v => { if (!v) return '-'; if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`; if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`; return String(v) }
                  return (
                    <div key={`conflict-${c.id || i}-${i}`} style={{
                      display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 12px',
                      borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
                      transition: 'background 0.1s',
                    }}
                      onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                      onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                      onClick={() => navigate('/conflicts')}>
                      <span style={{
                        fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                        textTransform: 'uppercase', letterSpacing: '0.3px', whiteSpace: 'nowrap',
                        background: sc.bg, color: sc.fg,
                      }}>{(c.status || '').replace(/_/g, ' ')}</span>
                      <span style={{
                        fontSize: '10px', color: '#1a202c', fontWeight: '600', flex: 1,
                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                      }}>{c.name}</span>
                      <span style={{ fontFamily: 'monospace', fontSize: '9px', color: '#e53e3e' }}>{fmtNum(c.fatalities)}</span>
                      <span style={{ fontSize: '12px', color: tr.color, fontWeight: '700' }}>{tr.arrow}</span>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Cyber */}
            <div style={{ ...s.panel, borderRight: 'none' }}>
              <div style={s.panelHead}>
                <span style={s.panelTitle}>Cyber Threat Feed</span>
                <span style={{ fontSize: '9px', color: '#4a5568' }}>{threats.length}</span>
              </div>
              <div style={s.panelBody}>
                <ThreatFeed threats={threats} />
              </div>
            </div>
          </div>
        </div>

        {/* Right sidebar */}
        <div style={s.sidebar}>
          {/* Intelligence Briefing */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}>
              <span style={s.panelTitle}>Intelligence Briefing</span>
              <span style={{ fontSize: '9px', color: '#4a5568' }}>{dedupedNews.length} stories</span>
            </div>
            {dedupedNews.length > 0 && (
              <div style={{ padding: '4px 12px', borderBottom: '1px solid #f1f3f5' }}>
                <div style={{ display: 'flex', height: '3px', borderRadius: '2px', overflow: 'hidden' }}>
                  <div style={{ flex: dedupedNews.filter(n => (n.severity || 0) >= 0.7).length || 1, background: '#e53e3e' }} />
                  <div style={{ flex: dedupedNews.filter(n => (n.severity || 0) >= 0.4 && (n.severity || 0) < 0.7).length || 1, background: '#dd6b20' }} />
                  <div style={{ flex: dedupedNews.filter(n => (n.severity || 0) < 0.4).length || 1, background: '#38a169' }} />
                </div>
                <div style={{ display: 'flex', gap: '8px', marginTop: '3px', fontSize: '8px', color: '#4a5568' }}>
                  <span>Critical {dedupedNews.filter(n => (n.severity || 0) >= 0.7).length}</span>
                  <span>Elevated {dedupedNews.filter(n => (n.severity || 0) >= 0.4 && (n.severity || 0) < 0.7).length}</span>
                  <span>Low {dedupedNews.filter(n => (n.severity || 0) < 0.4).length}</span>
                </div>
              </div>
            )}
            <div style={{ overflow: 'auto', maxHeight: '220px' }}>
              {dedupedNews.slice(0, 8).map((n, i) => {
                const ec = evtColorMap[n.event_type] || { bg: '#ebf8ff', fg: '#2b6cb0' }
                return (
                  <div key={`brief-${n.id || i}-${i}`} style={{
                    padding: '5px 10px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
                    borderLeft: (n.severity || 0) >= 0.7 ? '2px solid #e53e3e' : (n.severity || 0) >= 0.4 ? '2px solid #dd6b20' : '2px solid transparent',
                    transition: 'background 0.1s',
                  }}
                    onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                    onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                    onClick={() => n.url && window.open(n.url, '_blank')}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '2px' }}>
                      <span style={{ width: '5px', height: '5px', borderRadius: '50%', background: sentColor(n.sentiment), flexShrink: 0 }} />
                      {n.event_type && <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600', textTransform: 'uppercase', background: ec.bg, color: ec.fg }}>{(n.event_type || '').replace(/_/g, ' ')}</span>}
                      {n.country_codes && n.country_codes.length > 0 && n.country_codes.slice(0, 2).map(cc => (
                        <span key={cc} style={{ fontSize: '8px', fontFamily: 'monospace', color: '#2c5282', cursor: 'pointer' }}
                          onClick={e => { e.stopPropagation(); navigate(`/country/${cc}`) }}>{cc}</span>
                      ))}
                      <span style={{ marginLeft: 'auto', fontSize: '8px', color: '#a0aec0', fontFamily: 'monospace' }}>{timeAgo(n.date)}</span>
                    </div>
                    <div style={{ fontSize: '10px', color: '#1a202c', fontWeight: '500', lineHeight: '1.3', overflow: 'hidden', textOverflow: 'ellipsis', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' }}>{n.title}</div>
                    <div style={{ fontSize: '8px', color: '#4a5568', marginTop: '1px' }}>{n.source}</div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Compound Risk Monitor */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}>
              <span style={s.panelTitle}>Compound Risk Monitor</span>
              <span style={{ fontSize: '9px', color: '#e53e3e' }}>{topRisk.filter(c => (c.overall_risk || 0) >= 50).length} elevated</span>
            </div>
            <div style={{ overflow: 'auto', maxHeight: '260px' }}>
              {topRisk.slice(0, 8).map(c => (
                <div key={c.code} style={{
                  padding: '6px 10px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
                  transition: 'background 0.1s',
                }}
                  onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                  onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                  onClick={() => navigate(`/country/${c.code}`)}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                    <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '700', color: '#1a202c', minWidth: '28px' }}>{c.code}</span>
                    <span style={{ fontSize: '11px', color: '#718096', flex: 1 }}>{countryName(c.code)}</span>
                    <span style={{ fontFamily: 'monospace', fontSize: '13px', fontWeight: '700', color: riskColor(c.overall_risk || 0) }}>
                      {(c.overall_risk || 0).toFixed(0)}
                    </span>
                  </div>
                  <div style={{ display: 'flex', gap: '2px', marginBottom: '3px' }}>
                    <div style={{ flex: 1, height: '3px', background: '#f1f3f5', borderRadius: '1px', overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${c.overall_risk || 0}%`, background: riskColor(c.overall_risk || 0), borderRadius: '1px' }} />
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '6px', fontSize: '8px' }}>
                    {[
                      { label: 'CON', val: c.conflict_risk, color: '#c53030' },
                      { label: 'CYB', val: c.cyber_risk, color: '#6b46c1' },
                      { label: 'ECO', val: c.economic_risk, color: '#975a16' },
                      { label: 'POL', val: c.political_risk, color: '#2c5282' },
                    ].map(d => (
                      <span key={d.label} style={{ color: (d.val || 0) >= 50 ? d.color : '#a0aec0' }}>
                        {d.label} <span style={{ fontFamily: 'monospace', fontWeight: '600' }}>{(d.val || 0).toFixed(0)}</span>
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* ML Correlations — compact preview */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}>
              <span style={s.panelTitle}>ML Correlations</span>
              <button style={{ background: 'none', border: 'none', fontSize: '9px', color: '#2c5282', cursor: 'pointer', fontWeight: '600' }}
                onClick={() => navigate('/analysis')}>VIEW ALL</button>
            </div>
            <div style={{ overflow: 'auto', maxHeight: '300px' }}>
              {correlations.length === 0 && (
                <div style={{ padding: '12px', fontSize: '10px', color: '#a0aec0', textAlign: 'center' }}>
                  Relationship analysis running...
                </div>
              )}
              {correlations.slice(0, 8).map((c, i) => {
                const domainColors = {
                  cyber: '#6b46c1', economic: '#975a16', geopolitical: '#c53030',
                  financial: '#2c5282', conflict: '#e53e3e', sanctions: '#dd6b20',
                  media: '#38a169', trade: '#2b6cb0', political: '#805ad5',
                }
                return (
                  <div key={`corr-${c.id || i}-${i}`} style={{
                    padding: '5px 10px', borderBottom: '1px solid #f1f3f5',
                    borderLeft: `2px solid ${domainColors[c.domain_a] || '#4a5568'}`,
                    cursor: 'pointer',
                  }}
                    onClick={() => {
                      const params = new URLSearchParams({ tab: 'intelligence' })
                      if (c.country_code) params.set('country', c.country_code)
                      if (c.correlation_type) params.set('type', c.correlation_type)
                      navigate(`/analysis?${params}`)
                    }}>
                    <div style={{ display: 'flex', gap: '4px', marginBottom: '2px', alignItems: 'center' }}>
                      <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                        textTransform: 'uppercase', background: '#ebf8ff', color: domainColors[c.domain_a] || '#2b6cb0'
                      }}>{c.domain_a}</span>
                      <span style={{ fontSize: '8px', color: '#a0aec0' }}>&harr;</span>
                      <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                        textTransform: 'uppercase', background: '#ebf8ff', color: domainColors[c.domain_b] || '#2b6cb0'
                      }}>{c.domain_b}</span>
                      {c.country_code && <span style={{ fontSize: '8px', fontFamily: 'monospace', color: '#2c5282', marginLeft: 'auto' }}>{c.country_code}</span>}
                    </div>
                    <div style={{ fontSize: '9px', color: '#1a202c', lineHeight: '1.3' }}>{c.description}</div>
                    <div style={{ display: 'flex', gap: '8px', marginTop: '2px', fontSize: '8px', color: '#a0aec0' }}>
                      <span>Strength: <span style={{ fontFamily: 'monospace', color: (c.strength || 0) >= 0.7 ? '#e53e3e' : '#718096' }}>{((c.strength || 0) * 100).toFixed(0)}%</span></span>
                      <span>Confidence: <span style={{ fontFamily: 'monospace' }}>{((c.confidence || 0) * 100).toFixed(0)}%</span></span>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Political Intelligence */}
          {politicalOverview && (
            <div style={s.sidePanel}>
              <div style={s.sidePanelHead}>
                <span style={s.panelTitle}>Political Intelligence</span>
                <button style={{ background: 'none', border: 'none', fontSize: '9px', color: '#2c5282', cursor: 'pointer' }}
                  onClick={() => navigate('/actors')}>VIEW ALL</button>
              </div>
              <div style={{ padding: '8px 12px' }}>
                {[
                  { label: 'Leaders Tracked', val: politicalOverview.leaders_tracked || 0, color: '#2c5282' },
                  { label: 'Upcoming Elections', val: politicalOverview.upcoming_elections || 0, color: '#d69e2e' },
                  { label: 'Political Events (7d)', val: politicalOverview.recent_political_events || 0, color: '#c53030' },
                  { label: 'Active Conflicts', val: conflicts.length, color: '#e53e3e' },
                  { label: 'Active Sanctions', val: stats.active_sanctions || 0, color: '#975a16' },
                ].map(d => (
                  <div key={d.label} style={{
                    display: 'flex', alignItems: 'center', gap: '8px', padding: '3px 0',
                    borderBottom: '1px solid #f1f3f5',
                  }}>
                    <span style={{ fontSize: '10px', color: '#718096', flex: 1 }}>{d.label}</span>
                    <span style={{ fontFamily: 'monospace', fontSize: '12px', fontWeight: '600', color: d.color }}>
                      {fmtNum(d.val)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Compound Risk Hotspots */}
          {compoundRisks.length > 0 && (
            <div style={s.sidePanel}>
              <div style={s.sidePanelHead}>
                <span style={s.panelTitle}>Compound Risk Hotspots</span>
                <span style={{ fontSize: '9px', color: '#e53e3e' }}>{compoundRisks.length} countries</span>
              </div>
              <div style={{ overflow: 'auto', maxHeight: '200px' }}>
                {compoundRisks.slice(0, 8).map(cr => (
                  <div key={cr.code} style={{
                    padding: '5px 10px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
                    borderLeft: cr.compound_count >= 4 ? '2px solid #e53e3e' : cr.compound_count >= 3 ? '2px solid #dd6b20' : '2px solid #d69e2e',
                  }}
                    onClick={() => navigate(`/country/${cr.code}`)}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '2px' }}>
                      <span style={{ fontFamily: 'monospace', fontSize: '10px', fontWeight: '700', color: '#1a202c' }}>{cr.code}</span>
                      <span style={{ fontSize: '10px', color: '#718096', flex: 1 }}>{cr.name}</span>
                      <span style={{ fontSize: '8px', padding: '1px 4px', borderRadius: '2px', fontWeight: '700',
                        background: cr.compound_count >= 4 ? '#fff5f5' : '#fffff0',
                        color: cr.compound_count >= 4 ? '#c53030' : '#975a16',
                      }}>{cr.assessment?.split(' — ')[0] || 'ELEVATED'}</span>
                    </div>
                    <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                      {(cr.risk_factors || []).map(f => (
                        <span key={f.type} style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px',
                          fontWeight: '600', textTransform: 'uppercase',
                          background: f.score >= 70 ? '#fff5f5' : '#ebf8ff',
                          color: f.score >= 70 ? '#c53030' : '#2c5282',
                        }}>{f.type} {f.score?.toFixed(0)}</span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Escalation Forecast */}
          {escalation.length > 0 && (
            <div style={s.sidePanel}>
              <div style={s.sidePanelHead}>
                <span style={s.panelTitle}>Escalation Forecast</span>
                <button style={{ background: 'none', border: 'none', fontSize: '9px', color: '#2c5282', cursor: 'pointer' }}
                  onClick={() => navigate('/analysis')}>FULL VIEW</button>
              </div>
              <div style={{ overflow: 'auto', maxHeight: '220px' }}>
                {escalation.slice(0, 10).map(e => {
                  const riskPct = Math.round((e.risk_score || 0) * 100)
                  const color = riskPct >= 60 ? '#c53030' : riskPct >= 40 ? '#dd6b20' : riskPct >= 25 ? '#d69e2e' : '#38a169'
                  return (
                    <div key={e.country_code} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '4px 10px', borderBottom: '1px solid #f7fafc', cursor: 'pointer' }}
                      onClick={() => navigate(`/country/${e.country_code}`)}>
                      <span style={{ fontFamily: 'monospace', fontSize: '10px', fontWeight: '700', color: '#2c5282', width: '28px' }}>{e.country_code}</span>
                      <div style={{ flex: 1, height: '4px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                        <div style={{ height: '100%', width: `${riskPct}%`, background: color, borderRadius: '2px' }} />
                      </div>
                      <span style={{ fontFamily: 'monospace', fontSize: '9px', fontWeight: '700', color, width: '22px', textAlign: 'right' }}>{riskPct}</span>
                      <span style={{
                        fontSize: '7px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px', textTransform: 'uppercase',
                        background: e.trend === 'escalating' ? '#fff5f5' : e.trend === 'elevated' ? '#fffff0' : '#f0fff4',
                        color: e.trend === 'escalating' ? '#c53030' : e.trend === 'elevated' ? '#975a16' : '#276749',
                      }}>{e.trend}</span>
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Country Watch */}
          <div style={{ ...s.sidePanel, flex: 1 }}>
            <div style={s.sidePanelHead}>
              <span style={s.panelTitle}>Country Watch</span>
              <span style={{ fontSize: '9px', color: '#4a5568' }}>{heatmap.length} monitored</span>
            </div>
            <div style={{ overflow: 'auto', flex: 1 }}>
              {[...heatmap].sort((a, b) => (b.overall_risk || 0) - (a.overall_risk || 0)).slice(0, 20).map(h => (
                <div key={h.code} style={{ ...s.riskRow, padding: '3px 12px' }}
                  onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                  onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                  onClick={() => navigate(`/country/${h.code}`)}>
                  <span style={{ ...s.riskCode, fontSize: '10px' }}>{h.code}</span>
                  <span style={{ ...s.riskName, fontSize: '10px' }}>{countryName(h.code)}</span>
                  <div style={{ width: '40px', height: '3px', background: '#f1f3f5', borderRadius: '1px', overflow: 'hidden' }}>
                    <div style={{ height: '100%', width: `${h.overall_risk || 0}%`, background: riskColor(h.overall_risk || 0) }} />
                  </div>
                  <span style={{ ...s.riskScore, fontSize: '9px', color: riskColor(h.overall_risk || 0) }}>
                    {(h.overall_risk || 0).toFixed(0)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
