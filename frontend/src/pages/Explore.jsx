import React, { useState, useEffect, useCallback, useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { riskColor, fmtNum, timeAgo, sentimentColor } from '../utils'

const TYPE_COLORS = {
  conflict:    { bg: '#fff5f5', fg: '#c53030', bar: '#e53e3e' },
  cyber_attack:{ bg: '#faf5ff', fg: '#6b46c1', bar: '#9f7aea' },
  economic:    { bg: '#fffff0', fg: '#975a16', bar: '#d69e2e' },
  economic_crisis: { bg: '#fffff0', fg: '#975a16', bar: '#d69e2e' },
  diplomatic:  { bg: '#ebf8ff', fg: '#2c5282', bar: '#4299e1' },
  cooperation: { bg: '#f0fff4', fg: '#276749', bar: '#48bb78' },
  policy:      { bg: '#ebf8ff', fg: '#2b6cb0', bar: '#3182ce' },
  protest:     { bg: '#fffff0', fg: '#d69e2e', bar: '#dd6b20' },
  election:    { bg: '#faf5ff', fg: '#6b46c1', bar: '#805ad5' },
  terrorism:   { bg: '#fff5f5', fg: '#c53030', bar: '#c53030' },
  natural_disaster: { bg: '#f0fff4', fg: '#276749', bar: '#38a169' },
  crime:       { bg: '#fff5f5', fg: '#c53030', bar: '#e53e3e' },
  technology:  { bg: '#faf5ff', fg: '#6b46c1', bar: '#805ad5' },
  health:      { bg: '#f0fff4', fg: '#276749', bar: '#38a169' },
  unknown:     { bg: '#f1f3f5', fg: '#718096', bar: '#4a5568' },
}
const typeColor = t => TYPE_COLORS[t] || TYPE_COLORS.unknown

const STATUS_COLORS = {
  active_combat: { bg: '#fff5f5', fg: '#c53030' },
  escalating:    { bg: '#fffff0', fg: '#975a16' },
  ceasefire:     { bg: '#fffff0', fg: '#d69e2e' },
  frozen:        { bg: '#ebf8ff', fg: '#2c5282' },
  resolved:      { bg: '#f0fff4', fg: '#276749' },
}

const sentColor = v => sentimentColor(v)

const s = {
  page: {
    minHeight: '100vh', height: '100vh', background: '#ffffff',
    color: '#4a5568', fontFamily: "'Inter', -apple-system, sans-serif",
    fontSize: '13px', display: 'flex', flexDirection: 'column', overflow: 'hidden',
  },
  topBar: {
    display: 'flex', alignItems: 'center', gap: '12px',
    height: '36px', padding: '0 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', fontSize: '11px', flexShrink: 0,
  },
  backBtn: {
    background: 'none', border: 'none', color: '#4a5568',
    cursor: 'pointer', fontSize: '11px', padding: '0',
    fontFamily: "'Inter', -apple-system, sans-serif",
  },
  title: {
    fontWeight: '700', color: '#1a202c', fontSize: '16px',
    letterSpacing: '1px',
  },
  liveTag: {
    marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '6px',
    fontSize: '10px', color: '#4a5568',
  },
  liveDot: {
    width: '6px', height: '6px', borderRadius: '50%',
    background: '#48bb78', display: 'inline-block',
  },

  searchRow: {
    display: 'flex', alignItems: 'center', gap: '12px',
    padding: '12px 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', flexShrink: 0,
  },
  searchInput: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', borderRadius: '3px',
    color: '#4a5568', padding: '8px 14px', fontSize: '13px', flex: 1,
    outline: 'none', fontFamily: "'Inter', -apple-system, sans-serif",
  },
  searchBtn: {
    background: '#ebf8ff', border: 'none', color: '#2c5282',
    padding: '8px 20px', borderRadius: '3px', cursor: 'pointer',
    fontSize: '12px', fontWeight: '600', letterSpacing: '0.5px',
  },

  tabsBar: {
    display: 'flex', borderBottom: '1px solid #e2e8f0',
    background: '#f8f9fa', flexShrink: 0,
  },
  tabBtn: active => ({
    background: active ? '#f1f3f5' : 'transparent',
    color: active ? '#2b6cb0' : '#4a5568',
    fontSize: '11px', padding: '8px 16px', border: 'none', cursor: 'pointer',
    textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600',
    borderBottom: active ? '2px solid #2b6cb0' : '2px solid transparent',
    transition: 'all 0.15s',
  }),

  filterBar: {
    display: 'flex', alignItems: 'center', gap: '8px',
    padding: '6px 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', flexShrink: 0, flexWrap: 'wrap',
  },
  filterPill: active => ({
    background: active ? '#f1f3f5' : 'transparent',
    border: '1px solid ' + (active ? '#2b6cb0' : '#e2e8f0'),
    color: active ? '#2c5282' : '#4a5568',
    fontSize: '10px', padding: '3px 10px', borderRadius: '12px', cursor: 'pointer',
    fontWeight: active ? '600' : '400', transition: 'all 0.15s',
  }),
  filterSelect: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', borderRadius: '3px',
    color: '#4a5568', padding: '4px 8px', fontSize: '10px', outline: 'none',
  },
  filterLabel: {
    fontSize: '9px', color: '#4a5568', textTransform: 'uppercase',
    letterSpacing: '1px', fontWeight: '600',
  },

  body: { flex: 1, overflow: 'hidden', display: 'flex' },
  mainCol: { flex: 1, overflow: 'auto', borderRight: '1px solid #e2e8f0' },
  sideCol: { width: '360px', overflow: 'auto', background: '#f8f9fa', flexShrink: 0 },

  categoryBar: {
    display: 'flex', height: '6px', borderRadius: '3px', overflow: 'hidden',
    margin: '0 16px',
  },
  categoryLegend: {
    display: 'flex', flexWrap: 'wrap', gap: '8px', padding: '6px 16px 10px',
    borderBottom: '1px solid #e2e8f0',
  },
  categoryItem: {
    display: 'flex', alignItems: 'center', gap: '4px', fontSize: '10px', color: '#718096',
  },
  categoryDot: color => ({
    width: '8px', height: '8px', borderRadius: '2px', background: color, flexShrink: 0,
  }),

  sortRow: {
    display: 'flex', alignItems: 'center', gap: '8px',
    padding: '8px 16px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa',
  },
  sortLabel: {
    fontSize: '12px', color: '#1a202c', fontWeight: '600',
    fontFamily: "'JetBrains Mono', monospace",
  },
  sortBtn: active => ({
    background: active ? '#f1f3f5' : 'transparent',
    border: 'none', color: active ? '#2b6cb0' : '#4a5568',
    fontSize: '10px', padding: '3px 8px', cursor: 'pointer',
    fontWeight: active ? '600' : '400', borderRadius: '2px',
  }),

  storyCard: hovered => ({
    padding: '12px 16px', borderBottom: '1px solid #e2e8f0',
    background: hovered ? '#f1f3f5' : 'transparent', cursor: 'pointer',
    transition: 'background 0.1s',
  }),
  storyTitle: {
    fontSize: '14px', color: '#1a202c', fontWeight: '600', lineHeight: '1.3',
    marginBottom: '6px',
  },
  storyMeta: {
    display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', marginBottom: '6px',
  },
  badge: (bg, fg) => ({
    fontSize: '8px', padding: '2px 6px', borderRadius: '2px',
    fontWeight: '600', textTransform: 'uppercase', background: bg, color: fg,
    letterSpacing: '0.3px', whiteSpace: 'nowrap',
  }),
  storyMetaText: {
    fontSize: '10px', color: '#4a5568',
  },
  storyMetaMono: {
    fontSize: '10px', color: '#4a5568', fontFamily: "'JetBrains Mono', monospace",
  },
  entityChips: {
    display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '4px',
  },
  entityChip: {
    fontSize: '9px', padding: '1px 6px', borderRadius: '2px',
    background: '#f1f3f5', color: '#2b6cb0', border: '1px solid #e2e8f0',
  },
  sourceChip: {
    fontSize: '9px', padding: '1px 6px', borderRadius: '2px',
    background: '#f8f9fa', color: '#4a5568', border: '1px solid #e2e8f0',
  },
  sentimentBar: (val) => {
    const pct = ((val + 1) / 2) * 100
    const col = val > 0.2 ? '#38a169' : val < -0.2 ? '#e53e3e' : '#d69e2e'
    return {
      height: '3px', borderRadius: '1px', background: '#e2e8f0', marginTop: '6px',
      position: 'relative', overflow: 'hidden',
      width: '100%',
    }
  },

  eventCard: hovered => ({
    padding: '10px 16px', borderBottom: '1px solid #e2e8f0',
    background: hovered ? '#f1f3f5' : 'transparent', cursor: 'pointer',
    transition: 'background 0.1s', display: 'flex', alignItems: 'flex-start', gap: '12px',
  }),
  eventIcon: (bg) => ({
    width: '32px', height: '32px', borderRadius: '4px', background: bg,
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    fontSize: '14px', flexShrink: 0, marginTop: '2px',
  }),
  eventTitle: {
    fontSize: '13px', color: '#1a202c', fontWeight: '600', marginBottom: '3px',
  },
  eventDesc: {
    fontSize: '11px', color: '#718096', lineHeight: '1.4',
  },
  prominenceBar: {
    width: '60px', height: '4px', background: '#e2e8f0', borderRadius: '2px',
    overflow: 'hidden', marginTop: '4px',
  },

  countryCard: hovered => ({
    display: 'flex', alignItems: 'center', gap: '12px',
    padding: '10px 16px', borderBottom: '1px solid #e2e8f0',
    background: hovered ? '#f1f3f5' : 'transparent', cursor: 'pointer',
    transition: 'background 0.1s',
  }),
  countryCode: {
    fontFamily: "'JetBrains Mono', monospace", fontSize: '14px',
    fontWeight: '700', color: '#1a202c', minWidth: '36px',
  },
  countryName: { fontSize: '13px', color: '#4a5568', flex: 1 },

  situationCard: hovered => ({
    padding: '12px 16px', borderBottom: '1px solid #e2e8f0',
    background: hovered ? '#f1f3f5' : 'transparent', cursor: 'pointer',
    transition: 'background 0.1s',
  }),

  sidePanel: { borderBottom: '1px solid #e2e8f0' },
  sidePanelHead: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '8px 12px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0',
  },
  sidePanelTitle: {
    fontSize: '10px', color: '#4a5568', textTransform: 'uppercase',
    letterSpacing: '1px', fontWeight: '600',
  },
  sidePanelBody: { padding: '0' },

  mapPlaceholder: {
    height: '200px', background: '#f8f9fa', display: 'flex',
    alignItems: 'center', justifyContent: 'center',
    color: '#a0aec0', fontSize: '11px', borderBottom: '1px solid #e2e8f0',
  },

  loading: { padding: '40px', color: '#4a5568', textAlign: 'center', fontSize: '12px' },
  empty: { padding: '40px', color: '#a0aec0', textAlign: 'center', fontSize: '12px' },
  mono: { fontFamily: "'JetBrains Mono', monospace" },
}

const EVENT_ICONS = {
  conflict: '💥', cyber_attack: '🔒', economic: '📈', diplomatic: '🏛',
  policy: '📋', protest: '✊', election: '🗳', terrorism: '⚠',
  natural_disaster: '🌊', cooperation: '🤝', crime: '🔍',
  economic_crisis: '📉', technology: '💻', health: '🏥', unknown: '📰',
}

function PeopleTab({ navigate, loading: parentLoading, search }) {
  const [leaders, setLeaders] = useState([])
  const [loadingLeaders, setLoadingLeaders] = useState(true)
  const [hoveredLeader, setHoveredLeader] = useState(null)

  useEffect(() => {
    fetch('/api/political/leaders')
      .then(r => r.json())
      .then(d => { setLeaders(Array.isArray(d) ? d : []); setLoadingLeaders(false) })
      .catch(() => setLoadingLeaders(false))
  }, [])

  const approvalColor = pct => pct > 60 ? '#48bb78' : pct >= 40 ? '#d69e2e' : '#e53e3e'

  const filtered = useMemo(() => {
    if (!search) return leaders
    const tokens = search.toLowerCase().split(/[\s\-,]+/).filter(Boolean)
    const scored = leaders.map(l => {
      const hay = [l.name, l.country, l.country_code, l.party, l.title].join(' ').toLowerCase()
      const hits = tokens.filter(t => hay.includes(t)).length
      return { l, hits }
    }).filter(x => x.hits > 0)
    scored.sort((a, b) => b.hits - a.hits)
    return scored.map(x => x.l)
  }, [leaders, search])

  if (loadingLeaders) return <div style={{ padding: '40px', color: '#4a5568', textAlign: 'center', fontSize: '12px' }}>Loading leaders...</div>
  if (filtered.length === 0) return <div style={{ padding: '40px', color: '#a0aec0', textAlign: 'center', fontSize: '12px' }}>{search ? `No leaders matching "${search}"` : 'No political leaders found'}</div>

  return (
    <>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '8px 16px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa' }}>
        <span style={{ fontSize: '12px', color: '#1a202c', fontWeight: '600', fontFamily: "'JetBrains Mono', monospace" }}>{filtered.length} Political Leaders{search ? ` matching "${search}"` : ''}</span>
        <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#2b6cb0', cursor: 'pointer' }} onClick={() => navigate('/actors')}>
          View All in People & Power →
        </span>
      </div>
      {[...filtered].sort((a, b) => (a.country_code || '').localeCompare(b.country_code || '')).map((l, i) => (
        <div key={l.id || i}
          style={{
            padding: '10px 16px', borderBottom: '1px solid #e2e8f0',
            background: hoveredLeader === i ? '#f1f3f5' : 'transparent', cursor: 'pointer',
            transition: 'background 0.1s', display: 'flex', alignItems: 'flex-start', gap: '12px',
          }}
          onMouseEnter={() => setHoveredLeader(i)}
          onMouseLeave={() => setHoveredLeader(null)}
          onClick={() => navigate(`/leader/${l.id}`)}>
          <div style={{
            width: '32px', height: '32px', borderRadius: '4px', background: '#ebf8ff',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: '11px', fontWeight: '700', fontFamily: "'JetBrains Mono', monospace",
            color: '#2c5282', flexShrink: 0,
          }}>{l.country_code || '??'}</div>
          <div style={{ flex: 1 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '2px' }}>
              <span style={{ fontSize: '14px', color: '#1a202c', fontWeight: '700' }}>{l.name}</span>
              {l.ideology && (
                <span style={{ fontSize: '8px', padding: '1px 6px', borderRadius: '2px', fontWeight: '600', background: '#ebf8ff', color: '#2c5282', textTransform: 'uppercase' }}>{l.ideology}</span>
              )}
            </div>
            <div style={{ fontSize: '11px', color: '#4a5568' }}>{l.title}{l.party ? ` · ${l.party}` : ''}</div>
            {l.approval_rating != null && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginTop: '4px' }}>
                <div style={{ width: '80px', height: '3px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
                  <div style={{ width: `${Math.min(l.approval_rating, 100)}%`, height: '100%', background: approvalColor(l.approval_rating), borderRadius: '2px' }} />
                </div>
                <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', color: approvalColor(l.approval_rating), fontWeight: '600' }}>{l.approval_rating}%</span>
              </div>
            )}
          </div>
        </div>
      ))}
    </>
  )
}

export default function ExplorePage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [tab, setTab] = useState(searchParams.get('tab') || 'stories')
  const [searchQuery, setSearchQuery] = useState(searchParams.get('q') || '')
  const [dateRange, setDateRange] = useState(searchParams.get('days') || (searchParams.get('q') ? '30' : '1'))
  const [typeFilter, setTypeFilter] = useState(searchParams.get('type') || '')
  const [placeFilter, setPlaceFilter] = useState('')
  const [sort, setSort] = useState('newest')
  const initDays = searchParams.get('days')

  const [articles, setArticles] = useState([])
  const [clusters, setClusters] = useState([])
  const [countries, setCountries] = useState([])
  const [heatmap, setHeatmap] = useState([])
  const [conflicts, setConflicts] = useState([])
  const [actors, setActors] = useState([])
  const [loading, setLoading] = useState(true)
  const [hoveredStory, setHoveredStory] = useState(null)
  const [hoveredEvent, setHoveredEvent] = useState(null)
  const [hoveredCountry, setHoveredCountry] = useState(null)
  const [hoveredSituation, setHoveredSituation] = useState(null)
  const [expandedStory, setExpandedStory] = useState(null)
  const [expandedSituation, setExpandedSituation] = useState(searchParams.get('tab') === 'situations' && searchParams.get('q') ? 0 : null)

  const [activeSearch, setActiveSearch] = useState(searchParams.get('q') || '')

  const fetchAll = useCallback(async (sq) => {
    setLoading(true)
    const search = sq !== undefined ? sq : activeSearch
    try {
      const newsUrl = search
        ? `/api/news?days=365&limit=500&q=${encodeURIComponent(search)}`
        : `/api/news?days=${dateRange}&limit=200`
      const [nRes, clRes, cRes, hRes, cfRes, aRes, sitRes] = await Promise.all([
        fetch(newsUrl),
        fetch('/api/news/clusters?days=3'),
        fetch('/api/countries'),
        fetch('/api/heatmap'),
        fetch('/api/conflicts'),
        fetch('/api/cyber/actors'),
        fetch('/api/explore/situations'),
      ])
      const safeArr = async (res) => { const d = await res.json().catch(() => []); return Array.isArray(d) ? d : [] }
      setArticles(await safeArr(nRes))
      setClusters(await safeArr(clRes))
      const sitData = await safeArr(sitRes)
      if (sitData.length > 0) setClusters(sitData)
      setCountries(await safeArr(cRes))
      setHeatmap(await safeArr(hRes))
      setConflicts(await safeArr(cfRes))
      setActors(await safeArr(aRes))
    } catch (e) { console.error(e) }
    setLoading(false)
  }, [dateRange, activeSearch])

  useEffect(() => { fetchAll() }, [fetchAll])

  const handleSearch = useCallback(() => {
    setActiveSearch(searchQuery)
    fetchAll(searchQuery)
  }, [searchQuery, fetchAll])

  const filteredArticles = useMemo(() => {
    let list = [...articles]
    if (typeFilter) list = list.filter(a => a.event_type === typeFilter)
    if (placeFilter) {
      const p = placeFilter.toUpperCase()
      list = list.filter(a => {
        if (a.country === p) return true
        if (Array.isArray(a.countries) && a.countries.includes(p)) return true
        return false
      })
    }
    if (!activeSearch) {
      if (sort === 'newest') list.sort((a, b) => new Date(b.date || 0) - new Date(a.date || 0))
      else if (sort === 'severity') list.sort((a, b) => (b.severity || 0) - (a.severity || 0))
    }
    return list
  }, [articles, activeSearch, typeFilter, placeFilter, sort])

  const categoryBreakdown = useMemo(() => {
    const counts = {}
    articles.forEach(a => {
      const t = a.event_type || 'unknown'
      counts[t] = (counts[t] || 0) + 1
    })
    const sorted = Object.entries(counts).sort((a, b) => b[1] - a[1])
    const total = articles.length || 1
    return sorted.map(([type, count]) => ({
      type, count, pct: (count / total) * 100, color: typeColor(type),
    }))
  }, [articles])

  const eventTypes = useMemo(() => {
    return [...new Set(articles.map(a => a.event_type).filter(Boolean))].sort()
  }, [articles])

  const situations = useMemo(() => {
    const seen = new Set()
    let list = clusters
      .map(c => {
        const articleCount = Array.isArray(c.articles) ? c.articles.length : (c.articles || 0)
        return { ...c, articleCount }
      })
      .filter(c => {
        const key = (c.label || '').toLowerCase().trim().slice(0, 60)
        if (!key || seen.has(key)) return false
        seen.add(key)
        return true
      })
      .sort((a, b) => (b.significance || 0) - (a.significance || 0))
    if (activeSearch) {
      const tokens = activeSearch.toLowerCase().split(/[\s\-,]+/).filter(Boolean)
      const scored = list.map(s => {
        const artTitles = Array.isArray(s.articles) ? s.articles.map(a => (a && a.title) || '') : []
        const hay = [(s.label || ''), (s.name || ''), (s.category || ''), (s.summary || ''), ...(s.countries || []),
          ...artTitles].join(' ').toLowerCase()
        const hits = tokens.filter(t => hay.includes(t)).length
        return { s, hits }
      }).filter(x => x.hits > 0)
      scored.sort((a, b) => b.hits - a.hits)
      if (scored.length > 0) list = scored.map(x => x.s)
    }
    return list
  }, [clusters, activeSearch])

  const countryProfiles = useMemo(() => {
    let list = heatmap
      .map(h => {
        const info = countries.find(c => c.code === h.code)
        const newsCount = articles.filter(a => a.country === h.code || (Array.isArray(a.countries) && a.countries.includes(h.code))).length
        return { ...h, name: info?.name || h.code, region: info?.region || '', newsCount }
      })
      .sort((a, b) => (b.overall_risk || 0) - (a.overall_risk || 0))
    if (activeSearch) {
      const tokens = activeSearch.toLowerCase().split(/[\s\-,]+/).filter(Boolean)
      const matched = list.filter(c => {
        const hay = [c.name, c.code, c.region].join(' ').toLowerCase()
        return tokens.some(t => hay.includes(t))
      })
      if (matched.length > 0) list = matched
    }
    return list
  }, [heatmap, countries, articles, activeSearch])

  const countryName = code => countries.find(c => c.code === code)?.name || code

  return (
    <div style={s.page}>
      {/* Top bar */}
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>&larr; DASHBOARD</button>
        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.title}>Explore</span>
        <span style={s.liveTag}>
          <span style={s.liveDot} />
          <span style={{ color: '#48bb78', fontWeight: '600' }}>Live</span>
          <span>Worldwide</span>
        </span>
      </div>

      {/* Search bar */}
      <div style={s.searchRow}>
        <input
          style={s.searchInput}
          placeholder="A company, person, place, facility or topic"
          value={searchQuery}
          onChange={e => setSearchQuery(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') handleSearch() }}
        />
        <button style={s.searchBtn} onClick={handleSearch}>Search</button>
        {activeSearch && (
          <button style={{ ...s.searchBtn, background: '#e53e3e', marginLeft: '4px' }}
            onClick={() => { setSearchQuery(''); setActiveSearch(''); fetchAll('') }}>Clear</button>
        )}
      </div>
      {activeSearch && !loading && (
        <div style={{ padding: '4px 16px', fontSize: '11px', color: '#4a5568', background: '#f7fafc', borderBottom: '1px solid #e2e8f0' }}>
          Showing {filteredArticles.length} results for "<strong>{activeSearch}</strong>" — sorted by relevance
        </div>
      )}

      {/* Tabs */}
      <div style={s.tabsBar}>
        {['stories', 'events', 'situations', 'people', 'countries'].map(t => (
          <button key={t} style={s.tabBtn(tab === t)} onClick={() => setTab(t)}>
            {t === 'people' ? 'People & Orgs' : t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {/* Filter bar */}
      <div style={s.filterBar}>
        <span style={s.filterLabel}>Period</span>
        <select style={s.filterSelect} value={dateRange} onChange={e => setDateRange(e.target.value)}>
          <option value="1">Latest day</option>
          <option value="3">3 days</option>
          <option value="7">7 days</option>
          <option value="14">14 days</option>
          <option value="30">30 days</option>
        </select>

        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.filterLabel}>Place</span>
        <input
          style={{ ...s.filterSelect, width: '80px' }}
          placeholder="Country..."
          value={placeFilter}
          onChange={e => setPlaceFilter(e.target.value)}
        />

        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.filterLabel}>Type</span>
        <select style={s.filterSelect} value={typeFilter} onChange={e => setTypeFilter(e.target.value)}>
          <option value="">All</option>
          {eventTypes.map(t => <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>)}
        </select>

        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.filterLabel}>More filters</span>
      </div>

      {/* Body */}
      <div style={s.body}>
        <div style={s.mainCol}>

          {/* ============ STORIES TAB ============ */}
          {tab === 'stories' && (
            <>
              {/* Category breakdown bar */}
              {categoryBreakdown.length > 0 && (
                <>
                  <div style={{ padding: '10px 16px 4px', fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600' }}>
                    Stories by Type
                  </div>
                  <div style={s.categoryBar}>
                    {categoryBreakdown.map(c => (
                      <div key={c.type} style={{ width: `${c.pct}%`, background: c.color.bar, minWidth: '2px' }}
                        title={`${c.type}: ${c.count}`} />
                    ))}
                  </div>
                  <div style={s.categoryLegend}>
                    {categoryBreakdown.map(c => (
                      <div key={c.type} style={s.categoryItem}>
                        <div style={s.categoryDot(c.color.bar)} />
                        <span>{c.type.replace(/_/g, ' ')}</span>
                        <span style={{ ...s.mono, color: '#1a202c', fontWeight: '600', fontSize: '10px' }}>{fmtNum(c.count)}</span>
                      </div>
                    ))}
                  </div>
                </>
              )}

              {/* Sort + count */}
              <div style={s.sortRow}>
                <span style={s.sortLabel}>{fmtNum(filteredArticles.length)} stories</span>
                <span style={{ flex: 1 }} />
                {['newest', 'severity'].map(so => (
                  <button key={so} style={s.sortBtn(sort === so)} onClick={() => setSort(so)}>
                    {so === 'newest' ? 'Newest' : so === 'severity' ? 'Most Severe' : so}
                  </button>
                ))}
              </div>

              {/* Story cards */}
              {loading ? <div style={s.loading}>Loading intelligence...</div> :
                filteredArticles.length === 0 ? <div style={s.empty}>No stories match filters</div> :
                filteredArticles.map((a, i) => {
                  const tc = typeColor(a.event_type)
                  const country = a.country || (Array.isArray(a.countries) ? a.countries[0] : '')
                  const countryCodes = Array.isArray(a.countries) ? a.countries : (country ? [country] : [])
                  const entities = Array.isArray(a.entities) ? a.entities : []
                  return (
                    <div key={a.id || i}
                      style={s.storyCard(hoveredStory === i)}
                      onMouseEnter={() => setHoveredStory(i)}
                      onMouseLeave={() => setHoveredStory(null)}
                      onClick={() => setExpandedStory(expandedStory === i ? null : i)}>

                      <div style={s.storyTitle}>{a.title}</div>

                      <div style={s.storyMeta}>
                        {a.event_type && <span style={s.badge(tc.bg, tc.fg)}>{a.event_type.replace(/_/g, ' ')}</span>}
                        {countryCodes.map(cc => (
                          <span key={cc} style={{ ...s.badge('#ebf8ff', '#2c5282'), cursor: 'pointer' }}
                            onClick={e => { e.stopPropagation(); navigate(`/country/${cc}`) }}>{cc}</span>
                        ))}
                        <span style={s.storyMetaText}>{a.source}</span>
                        <span style={s.storyMetaMono}>{timeAgo(a.date)}</span>
                        {a.severity != null && a.severity >= 0.5 && (
                          <span style={s.badge('#fff5f5', '#c53030')}>
                            Severity {(a.severity * 10).toFixed(0)}
                          </span>
                        )}
                      </div>

                      {/* Sentiment indicator bar */}
                      {a.sentiment != null && (
                        <div style={{ height: '3px', borderRadius: '1px', background: '#e2e8f0', overflow: 'hidden', marginTop: '2px' }}>
                          <div style={{
                            height: '100%', borderRadius: '1px',
                            width: `${Math.abs(a.sentiment) * 100}%`,
                            background: sentColor(a.sentiment),
                            marginLeft: a.sentiment < 0 ? 0 : 'auto',
                          }} />
                        </div>
                      )}

                      {/* Entity + source chips */}
                      {(entities.length > 0 || a.source) && (
                        <div style={s.entityChips}>
                          {entities.slice(0, 5).map((e, j) => (
                            <span key={j} style={s.entityChip}>{typeof e === 'string' ? e : e.name || ''}</span>
                          ))}
                          {a.source && <span style={s.sourceChip}>{a.source}</span>}
                        </div>
                      )}

                      {/* Expanded detail */}
                      {expandedStory === i && (
                        <div style={{ marginTop: '8px', padding: '8px 0', borderTop: '1px solid #e2e8f0' }}>
                          {a.summary && (
                            <div style={{ fontSize: '12px', color: '#4a5568', lineHeight: '1.5', marginBottom: '8px' }}>
                              {a.summary}
                            </div>
                          )}
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', alignItems: 'center' }}>
                            {countryCodes.map(cc => (
                              <button key={cc} onClick={e => { e.stopPropagation(); navigate(`/country/${cc}`) }}
                                style={{ padding: '3px 8px', fontSize: '10px', background: '#ebf8ff', color: '#2c5282', border: '1px solid #bee3f8', borderRadius: '3px', cursor: 'pointer', fontWeight: '600' }}>
                                View {countryName(cc)}
                              </button>
                            ))}
                            {a.url && (
                              <button onClick={e => { e.stopPropagation(); window.open(a.url, '_blank') }}
                                style={{ padding: '3px 8px', fontSize: '10px', background: '#f0fff4', color: '#276749', border: '1px solid #c6f6d5', borderRadius: '3px', cursor: 'pointer', fontWeight: '600' }}>
                                Read Source
                              </button>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  )
                })
              }
            </>
          )}

          {/* ============ EVENTS TAB ============ */}
          {tab === 'events' && (
            <>
              <div style={s.sortRow}>
                <span style={s.sortLabel}>Events</span>
                <span style={{ flex: 1 }} />
                {['prominent', 'severe', 'newest'].map(so => (
                  <button key={so} style={s.sortBtn(sort === so)} onClick={() => setSort(so)}>
                    {so.charAt(0).toUpperCase() + so.slice(1)}
                  </button>
                ))}
              </div>
              {loading ? <div style={s.loading}>Loading events...</div> :
                filteredArticles.length === 0 ? <div style={s.empty}>No events found</div> :
                filteredArticles.map((a, i) => {
                  const tc = typeColor(a.event_type)
                  const prominence = a.severity || 0
                  const srcDomain = a.url ? (() => { try { return new URL(a.url).hostname.replace('www.', '') } catch { return '' } })() : ''
                  return (
                    <div key={a.id || i}
                      style={s.eventCard(hoveredEvent === i)}
                      onMouseEnter={() => setHoveredEvent(i)}
                      onMouseLeave={() => setHoveredEvent(null)}>

                      <div style={s.eventIcon(tc.bg)}>
                        <span>{EVENT_ICONS[a.event_type] || EVENT_ICONS.unknown}</span>
                      </div>

                      <div style={{ flex: 1 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '2px' }}>
                          <span style={s.badge(tc.bg, tc.fg)}>{(a.event_type || 'unknown').replace(/_/g, ' ')}</span>
                          <span style={{ ...s.mono, fontSize: '11px', color: prominence >= 0.5 ? '#c53030' : '#1a202c', fontWeight: '600' }}>
                            {prominence.toFixed(2)}
                          </span>
                          <span style={{ fontSize: '10px', color: '#718096' }}>{timeAgo(a.date)}</span>
                        </div>
                        {a.url ? (
                          <a href={a.url} target="_blank" rel="noopener noreferrer"
                            style={{ ...s.eventTitle, color: '#2c5282', textDecoration: 'none', display: 'block' }}
                            onMouseOver={e => e.target.style.textDecoration = 'underline'}
                            onMouseOut={e => e.target.style.textDecoration = 'none'}>
                            {a.title}
                          </a>
                        ) : (
                          <div style={s.eventTitle}>{a.title}</div>
                        )}
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '4px', flexWrap: 'wrap' }}>
                          {a.country && (
                            <span style={{ fontSize: '10px', color: '#2b6cb0', fontFamily: "'JetBrains Mono', monospace", cursor: 'pointer' }}
                              onClick={() => navigate(`/country/${a.country}`)}>
                              {a.country} {countryName(a.country)}
                            </span>
                          )}
                          {a.source && (
                            <span style={{ fontSize: '9px', color: '#a0aec0' }}>{a.source}</span>
                          )}
                          {!a.source && srcDomain && (
                            <span style={{ fontSize: '9px', color: '#a0aec0' }}>{srcDomain}</span>
                          )}
                          <div style={{ ...s.prominenceBar, flex: '0 0 60px' }}>
                            <div style={{ height: '100%', width: `${prominence * 100}%`, background: tc.bar, borderRadius: '2px' }} />
                          </div>
                        </div>
                      </div>
                    </div>
                  )
                })
              }
            </>
          )}

          {/* ============ SITUATIONS TAB ============ */}
          {tab === 'situations' && (
            <>
              <div style={s.sortRow}>
                <span style={s.sortLabel}>{situations.length} Situations</span>
                <span style={{ flex: 1 }} />
                <span style={s.filterPill(true)}>Rising</span>
              </div>
              {loading ? <div style={s.loading}>Loading situations...</div> :
                situations.length === 0 ? <div style={s.empty}>No situations detected</div> :
                situations.map((sit, i) => {
                  const tc = typeColor(sit.category)
                  const multiplier = sit.significance ? (sit.significance * 5).toFixed(1) : '1.0'
                  const isNew = sit.developing
                  const sitArticles = Array.isArray(sit.articles) ? sit.articles : []
                  return (
                    <div key={sit.id || i}
                      style={s.situationCard(hoveredSituation === i)}
                      onMouseEnter={() => setHoveredSituation(i)}
                      onMouseLeave={() => setHoveredSituation(null)}>

                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '12px' }}>
                        <div style={{ ...s.eventIcon(tc.bg), width: '40px', height: '40px', fontSize: '18px' }}>
                          <span>{EVENT_ICONS[sit.category] || '\u{1F4F0}'}</span>
                        </div>
                        <div style={{ flex: 1 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                            <span style={s.badge('#ebf8ff', '#2c5282')}>Situation</span>
                            {isNew && <span style={s.badge('#f0fff4', '#276749')}>Developing</span>}
                            {sit.category && <span style={s.badge(tc.bg, tc.fg)}>{sit.category}</span>}
                            <span style={{ ...s.mono, fontSize: '11px', color: '#48bb78', fontWeight: '700' }}>
                              {multiplier}x
                            </span>
                          </div>
                          <div style={{ fontSize: '14px', color: '#1a202c', fontWeight: '600', marginBottom: '4px' }}>
                            {sit.label}
                          </div>
                          <div style={{ display: 'flex', gap: '16px', fontSize: '10px', color: '#4a5568', marginBottom: '4px' }}>
                            <span>{sit.articleCount || 0} articles</span>
                            {sit.countries && sit.countries.length > 0 && (
                              <span style={{ color: '#2b6cb0', fontFamily: "'JetBrains Mono', monospace" }}>
                                {sit.countries.join(', ')}
                              </span>
                            )}
                          </div>

                          {/* Articles — always visible, titles are clickable links */}
                          {sitArticles.length > 0 && (
                            <div style={{ marginTop: '6px', borderTop: '1px solid #e2e8f0', paddingTop: '6px' }}>
                              {sitArticles.slice(0, 5).map((art, j) => {
                                const artObj = typeof art === 'object' ? art : { title: art }
                                const artDate = artObj.date ? new Date(artObj.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''
                                return (
                                  <div key={j} style={{ display: 'flex', alignItems: 'baseline', gap: '8px', padding: '4px 0', borderBottom: j < Math.min(sitArticles.length, 5) - 1 ? '1px solid #f7fafc' : 'none' }}>
                                    <span style={{ color: '#a0aec0', fontSize: '8px', flexShrink: 0 }}>&#9679;</span>
                                    {artObj.url ? (
                                      <a href={artObj.url} target="_blank" rel="noopener noreferrer"
                                        style={{ fontSize: '12px', color: '#2c5282', textDecoration: 'none', fontWeight: '500', lineHeight: '1.4', flex: 1 }}
                                        onMouseOver={e => e.target.style.textDecoration = 'underline'}
                                        onMouseOut={e => e.target.style.textDecoration = 'none'}>
                                        {artObj.title || 'Article'}
                                      </a>
                                    ) : (
                                      <span style={{ fontSize: '12px', color: '#1a202c', fontWeight: '500', lineHeight: '1.4', flex: 1 }}>
                                        {artObj.title || 'Article'}
                                      </span>
                                    )}
                                    <span style={{ fontSize: '9px', color: '#a0aec0', whiteSpace: 'nowrap', flexShrink: 0 }}>
                                      {artObj.source || ''}{artDate ? ` · ${artDate}` : ''}
                                    </span>
                                  </div>
                                )
                              })}
                              {sitArticles.length > 5 && (
                                <div style={{ fontSize: '10px', color: '#718096', padding: '4px 0', cursor: 'pointer' }}
                                  onClick={() => { setSearchQuery(sit.label); setTab('stories') }}>
                                  +{sitArticles.length - 5} more articles
                                </div>
                              )}
                            </div>
                          )}
                          {sitArticles.length === 0 && (
                            <div style={{ marginTop: '6px' }}>
                              <button onClick={() => { setSearchQuery(sit.label); setTab('stories') }}
                                style={{ padding: '3px 8px', fontSize: '10px', background: '#f7fafc', color: '#4a5568', border: '1px solid #e2e8f0', borderRadius: '3px', cursor: 'pointer' }}>
                                Search related stories
                              </button>
                            </div>
                          )}

                          {/* Country links */}
                          {sit.countries && sit.countries.length > 0 && (
                            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginTop: '8px' }}>
                              {sit.countries.map(cc => (
                                <button key={cc} onClick={() => navigate(`/country/${cc}`)}
                                  style={{ padding: '2px 8px', fontSize: '10px', background: '#ebf8ff', color: '#2c5282', border: '1px solid #bee3f8', borderRadius: '3px', cursor: 'pointer', fontWeight: '600' }}>
                                  {countryName(cc)}
                                </button>
                              ))}
                            </div>
                          )}

                          {/* Sentiment tone bar */}
                          {sit.sentiment != null && (
                            <div style={{ display: 'flex', gap: '4px', marginTop: '6px', height: '4px' }}>
                              {typeof sit.sentiment === 'number' ? (
                                <div style={{
                                  height: '100%', flex: 1, borderRadius: '2px', background: '#e2e8f0', overflow: 'hidden',
                                }}>
                                  <div style={{
                                    height: '100%', width: `${((sit.sentiment + 1) / 2) * 100}%`,
                                    background: sentColor(sit.sentiment), borderRadius: '2px',
                                  }} />
                                </div>
                              ) : (
                                <div style={{ height: '100%', flex: 1, borderRadius: '2px', background: sentColor(sit.sentiment) }} />
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )
                })
              }
            </>
          )}

          {/* ============ PEOPLE & ORGS TAB ============ */}
          {tab === 'people' && (
            <PeopleTab navigate={navigate} loading={loading} search={activeSearch} />
          )}

          {/* ============ COUNTRIES TAB ============ */}
          {tab === 'countries' && (
            <>
              <div style={s.sortRow}>
                <span style={s.sortLabel}>{countryProfiles.length} Countries</span>
                <span style={{ flex: 1 }} />
                {['risk', 'news', 'name'].map(so => (
                  <button key={so} style={s.sortBtn(sort === so)} onClick={() => setSort(so)}>
                    {so === 'risk' ? 'Most Risk' : so === 'news' ? 'Most Stories' : 'A-Z'}
                  </button>
                ))}
              </div>
              {loading ? <div style={s.loading}>Loading countries...</div> :
                countryProfiles.length === 0 ? <div style={s.empty}>No country data</div> :
                [...countryProfiles]
                  .sort((a, b) => {
                    if (sort === 'news') return (b.newsCount || 0) - (a.newsCount || 0)
                    if (sort === 'name') return (a.name || '').localeCompare(b.name || '')
                    return (b.overall_risk || 0) - (a.overall_risk || 0)
                  })
                  .map((c, i) => {
                    const risk = c.overall_risk || 0
                    const posture = risk >= 50 ? 'Elevated' : risk >= 30 ? 'Moderate' : 'Subdued'
                    const postureColor = risk >= 50 ? '#e53e3e' : risk >= 30 ? '#d69e2e' : '#38a169'
                    return (
                      <div key={c.code}
                        style={s.countryCard(hoveredCountry === i)}
                        onMouseEnter={() => setHoveredCountry(i)}
                        onMouseLeave={() => setHoveredCountry(null)}
                        onClick={() => navigate(`/country/${c.code}`)}>

                        <span style={s.countryCode}>{c.code}</span>

                        <div style={{ flex: 1 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <span style={s.countryName}>{c.name}</span>
                            {c.newsCount > 0 && (
                              <span style={{ ...s.mono, fontSize: '10px', color: '#4a5568' }}>
                                {c.newsCount} stories
                              </span>
                            )}
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginTop: '3px' }}>
                            <span style={{ fontSize: '9px', color: '#4a5568' }}>Risk</span>
                            <span style={{ ...s.mono, fontSize: '12px', color: riskColor(risk), fontWeight: '700' }}>
                              {risk.toFixed(0)}
                            </span>
                            <span style={{ fontSize: '9px', color: '#4a5568' }}>Posture</span>
                            <span style={{ fontSize: '10px', color: postureColor, fontWeight: '600' }}>
                              {posture}
                            </span>
                            {/* Posture bar */}
                            <div style={{ width: '60px', height: '4px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
                              <div style={{ height: '100%', width: `${risk}%`, background: riskColor(risk), borderRadius: '2px' }} />
                            </div>
                            {c.region && <span style={{ fontSize: '9px', color: '#a0aec0' }}>{c.region}</span>}
                          </div>
                        </div>

                        <div style={{ textAlign: 'right', flexShrink: 0 }}>
                          <div style={{ ...s.mono, fontSize: '16px', color: riskColor(risk), fontWeight: '700' }}>
                            {risk.toFixed(0)}
                          </div>
                        </div>
                      </div>
                    )
                  })
              }
            </>
          )}
        </div>

        {/* ============ RIGHT SIDEBAR ============ */}
        <div style={s.sideCol}>
          {/* Stat summary */}
          <div style={{ padding: '12px', borderBottom: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: '24px', color: '#1a202c', fontWeight: '700', fontFamily: "'JetBrains Mono', monospace" }}>
              Today
            </div>
            <div style={{ fontSize: '11px', color: '#4a5568', marginTop: '2px' }}>
              {new Date().toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' })} UTC
            </div>
          </div>

          {/* Quick stats */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', borderBottom: '1px solid #e2e8f0' }}>
            {[
              { label: 'Stories', value: articles.length, color: '#1a202c' },
              { label: 'Countries', value: countryProfiles.length, color: '#2b6cb0' },
              { label: 'Conflicts', value: conflicts.length, color: '#e53e3e' },
              { label: 'Actors', value: actors.length, color: '#6b46c1' },
            ].map(st => (
              <div key={st.label} style={{ padding: '8px 12px', borderBottom: '1px solid #e2e8f0', borderRight: '1px solid #e2e8f0' }}>
                <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '700', color: st.color }}>
                  {fmtNum(st.value)}
                </div>
                <div style={{ fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px' }}>
                  {st.label}
                </div>
              </div>
            ))}
          </div>

          {/* Category breakdown panel */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}>
              <span style={s.sidePanelTitle}>Stories by Category</span>
            </div>
            <div style={{ padding: '8px 12px' }}>
              {categoryBreakdown.map(c => (
                <div key={c.type} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '3px 0' }}>
                  <div style={s.categoryDot(c.color.bar)} />
                  <span style={{ fontSize: '11px', color: '#4a5568', flex: 1 }}>{c.type.replace(/_/g, ' ')}</span>
                  <span style={{ ...s.mono, fontSize: '11px', color: '#1a202c', fontWeight: '600' }}>{c.count}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Top situations */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}>
              <span style={s.sidePanelTitle}>Rising Situations</span>
            </div>
            <div style={{ padding: '0' }}>
              {situations.slice(0, 5).map((sit, i) => {
                const tc = typeColor(sit.category)
                return (
                  <div key={sit.id || i} style={{ padding: '6px 12px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                    onClick={() => setTab('situations')}>
                    <div style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', marginBottom: '2px' }}>
                      {sit.label}
                    </div>
                    <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                      <span style={{ ...s.badge(tc.bg, tc.fg), fontSize: '7px' }}>{sit.category || 'general'}</span>
                      <span style={{ fontSize: '9px', color: '#4a5568' }}>{sit.articleCount} articles</span>
                      {sit.developing && <span style={{ ...s.badge('#fffff0', '#975a16'), fontSize: '7px' }}>DEVELOPING</span>}
                    </div>
                  </div>
                )
              })}
              {situations.length === 0 && <div style={s.empty}>No situations</div>}
            </div>
          </div>

          {/* Active conflicts */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}>
              <span style={s.sidePanelTitle}>Active Conflicts</span>
              <span style={{ fontSize: '9px', color: '#e53e3e', fontFamily: "'JetBrains Mono', monospace", fontWeight: '600' }}>
                {conflicts.filter(c => c.status === 'active_combat').length}
              </span>
            </div>
            <div style={{ padding: '0' }}>
              {conflicts.filter(c => c.status === 'active_combat').slice(0, 5).map((c, i) => (
                <div key={c.id || i} style={{ padding: '6px 12px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                  onClick={() => navigate('/conflicts')}>
                  <div style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600' }}>{c.name}</div>
                  <div style={{ display: 'flex', gap: '8px', fontSize: '9px', color: '#4a5568', marginTop: '2px' }}>
                    <span style={{ color: '#e53e3e' }}>{fmtNum(c.fatalities)} killed</span>
                    <span style={{ color: '#dd6b20' }}>{fmtNum(c.displaced)} displaced</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Top risk countries */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}>
              <span style={s.sidePanelTitle}>Top Risk Countries</span>
            </div>
            <div style={{ padding: '0' }}>
              {countryProfiles.slice(0, 8).map((c, i) => (
                <div key={c.code} style={{
                  display: 'flex', alignItems: 'center', gap: '8px',
                  padding: '4px 12px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
                }}
                  onClick={() => navigate(`/country/${c.code}`)}>
                  <span style={{ ...s.mono, fontSize: '11px', color: '#1a202c', fontWeight: '700', minWidth: '28px' }}>{c.code}</span>
                  <span style={{ fontSize: '11px', color: '#718096', flex: 1 }}>{c.name}</span>
                  <div style={{ width: '40px', height: '3px', background: '#e2e8f0', borderRadius: '1px', overflow: 'hidden' }}>
                    <div style={{ height: '100%', width: `${c.overall_risk || 0}%`, background: riskColor(c.overall_risk || 0), borderRadius: '1px' }} />
                  </div>
                  <span style={{ ...s.mono, fontSize: '11px', color: riskColor(c.overall_risk || 0), fontWeight: '600', minWidth: '24px', textAlign: 'right' }}>
                    {(c.overall_risk || 0).toFixed(0)}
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
