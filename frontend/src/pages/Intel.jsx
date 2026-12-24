import React, { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { sentimentColor } from '../utils'
const EVENT_COLORS = {
  conflict:    { bg: '#fff5f5', fg: '#c53030' },
  cooperation: { bg: '#f0fff4', fg: '#276749' },
  economic:    { bg: '#fffff0', fg: '#975a16' },
  cyber:       { bg: '#faf5ff', fg: '#6b46c1' },
  diplomatic:  { bg: '#ebf8ff', fg: '#2c5282' },
}
const eventColor = type => EVENT_COLORS[type] || { bg: '#ebf8ff', fg: '#2b6cb0' }

const SENTIMENT_DOT = {
  positive: '#38a169',
  negative: '#e53e3e',
  neutral:  '#d69e2e',
  mixed:    '#805ad5',
}

const ENTITY_TYPE_COLORS = {
  person:       { bg: '#faf5ff', fg: '#6b46c1' },
  organization: { bg: '#ebf8ff', fg: '#4299e1' },
  location:     { bg: '#f0fff4', fg: '#38a169' },
  event:        { bg: '#fff5f5', fg: '#e53e3e' },
}
const entityColor = type => ENTITY_TYPE_COLORS[type] || { bg: '#ebf8ff', fg: '#2b6cb0' }

const fmtDate = d => {
  if (!d) return ''
  const dt = new Date(d)
  const mo = String(dt.getMonth() + 1).padStart(2, '0')
  const dy = String(dt.getDate()).padStart(2, '0')
  const hr = String(dt.getHours()).padStart(2, '0')
  const mn = String(dt.getMinutes()).padStart(2, '0')
  return `${mo}-${dy} ${hr}:${mn}`
}

const truncate = (str, len) => {
  if (!str) return ''
  return str.length > len ? str.slice(0, len) + '...' : str
}

const s = {
  page: {
    minHeight: '100vh', background: '#ffffff', color: '#4a5568',
    fontFamily: "'Inter', -apple-system, sans-serif", fontSize: '13px',
  },
  topBar: {
    display: 'flex', alignItems: 'center', gap: '12px',
    height: '36px', padding: '0 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', fontSize: '11px',
  },
  backBtn: {
    background: 'none', border: 'none', color: '#4a5568',
    cursor: 'pointer', fontSize: '11px', padding: '0',
  },
  sep: { color: '#1a202c' },
  title: { fontWeight: '700', color: '#1a202c', fontSize: '12px', letterSpacing: '1px' },
  refreshInd: { marginLeft: 'auto', color: '#a0aec0', fontSize: '9px', fontFamily: 'monospace' },

  body: { display: 'grid', gridTemplateColumns: '1fr 320px', height: 'calc(100vh - 36px)' },
  mainCol: { overflow: 'auto', borderRight: '1px solid #e2e8f0' },
  sidebar: { overflow: 'auto', background: '#f8f9fa' },

  tabsBar: {
    display: 'flex', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa',
  },
  tabBtn: active => ({
    background: active ? '#f1f3f5' : 'transparent',
    color: active ? '#2b6cb0' : '#4a5568',
    fontSize: '10px', padding: '6px 12px', border: 'none', cursor: 'pointer',
    textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600',
  }),

  filterRow: {
    display: 'flex', gap: '8px', padding: '6px 12px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', alignItems: 'center',
  },
  filterInput: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', color: '#4a5568',
    padding: '4px 8px', fontSize: '10px', fontFamily: 'monospace', borderRadius: '2px',
    outline: 'none', width: '100px',
  },
  filterSelect: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', color: '#4a5568',
    padding: '4px 8px', fontSize: '10px', borderRadius: '2px', outline: 'none',
  },
  filterLabel: {
    fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px',
  },

  newsRow: hovered => ({
    padding: '6px 12px', borderBottom: '1px solid #f1f3f5',
    display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer',
    background: hovered ? '#f1f3f5' : 'transparent', transition: 'background 0.1s',
  }),
  sentimentDot: color => ({
    width: '6px', height: '6px', borderRadius: '50%', background: color, flexShrink: 0,
  }),
  badge: (bg, fg) => ({
    fontSize: '8px', padding: '1px 5px', borderRadius: '2px',
    fontWeight: '600', textTransform: 'uppercase', background: bg, color: fg,
    flexShrink: 0, whiteSpace: 'nowrap',
  }),
  newsTitle: {
    fontSize: '12px', color: '#4a5568', flex: 1,
    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
  },
  newsMeta: { fontSize: '9px', color: '#4a5568', flexShrink: 0 },
  newsDate: { fontSize: '9px', color: '#a0aec0', fontFamily: 'monospace', flexShrink: 0 },
  newsCountry: { fontSize: '10px', color: '#2b6cb0', fontFamily: 'monospace', flexShrink: 0 },

  clusterRow: (hovered, expanded) => ({
    padding: '8px 12px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
    background: hovered ? '#f1f3f5' : 'transparent', transition: 'background 0.1s',
  }),
  clusterLabel: { fontSize: '13px', color: '#1a202c', fontWeight: '600' },
  clusterMeta: {
    display: 'flex', gap: '8px', alignItems: 'center', marginTop: '4px', flexWrap: 'wrap',
  },
  clusterExpanded: {
    padding: '6px 12px 10px', fontSize: '10px', color: '#4a5568', fontFamily: 'monospace',
    background: '#f8f9fa', borderBottom: '1px solid #e2e8f0',
  },

  entitySearchRow: {
    display: 'flex', gap: '8px', padding: '8px 12px', borderBottom: '1px solid #e2e8f0',
    alignItems: 'center',
  },
  entitySearchInput: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', color: '#4a5568',
    padding: '6px 12px', fontSize: '12px', width: '100%', outline: 'none',
    borderRadius: '2px',
  },
  entityFilterSelect: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', color: '#4a5568',
    padding: '6px 8px', fontSize: '10px', borderRadius: '2px', outline: 'none',
    flexShrink: 0,
  },
  entityRow: hovered => ({
    display: 'flex', alignItems: 'center', gap: '8px', padding: '6px 12px',
    borderBottom: '1px solid #f1f3f5', cursor: 'default',
    background: hovered ? '#f1f3f5' : 'transparent', transition: 'background 0.1s',
  }),
  entityName: { fontSize: '12px', color: '#1a202c', flex: 1 },
  entityDesc: {
    fontSize: '10px', color: '#718096', maxWidth: '200px',
    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
  },

  panel: { borderBottom: '1px solid #e2e8f0' },
  panelHead: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '8px 12px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0',
  },
  panelTitle: {
    fontSize: '10px', color: '#4a5568', textTransform: 'uppercase',
    letterSpacing: '1px', fontWeight: '600',
  },
  panelBody: { padding: '8px 12px' },

  trendRow: hovered => ({
    display: 'flex', alignItems: 'center', gap: '8px', padding: '5px 0',
    borderBottom: '1px solid #f1f3f5',
    background: hovered ? '#f1f3f5' : 'transparent', transition: 'background 0.1s',
  }),
  trendRank: {
    fontFamily: 'monospace', fontSize: '10px', color: '#a0aec0', width: '18px',
    textAlign: 'right', flexShrink: 0,
  },
  trendLabel: { fontSize: '11px', color: '#4a5568', flex: 1 },
  trendIndicator: up => ({
    fontSize: '10px', fontFamily: 'monospace', flexShrink: 0,
    color: up ? '#38a169' : '#e53e3e',
  }),

  newEntityRow: {
    display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 0',
    borderBottom: '1px solid #f1f3f5', fontSize: '11px',
  },
  newEntityName: { color: '#4a5568', flex: 1 },
  newEntityDate: { fontSize: '9px', color: '#a0aec0', fontFamily: 'monospace', flexShrink: 0 },

  sideClusterRow: hovered => ({
    padding: '5px 0', borderBottom: '1px solid #f1f3f5',
    background: hovered ? '#f1f3f5' : 'transparent', transition: 'background 0.1s',
  }),
  sideClusterLabel: {
    fontSize: '11px', color: '#4a5568',
    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
  },
  sideClusterMeta: {
    display: 'flex', gap: '6px', alignItems: 'center', marginTop: '2px',
  },

  loading: { padding: '40px', color: '#4a5568', textAlign: 'center', fontSize: '12px' },
  empty: { padding: '40px', color: '#a0aec0', textAlign: 'center', fontSize: '12px' },

  mono: { fontFamily: "'JetBrains Mono', monospace" },
}

export default function IntelPage() {
  const navigate = useNavigate()

  const [tab, setTab] = useState('news')
  const [articles, setArticles] = useState([])
  const [clusters, setClusters] = useState([])
  const [trends, setTrends] = useState({ trending: [], new_entities: [] })
  const [entities, setEntities] = useState([])

  const [loadingNews, setLoadingNews] = useState(true)
  const [loadingClusters, setLoadingClusters] = useState(true)
  const [loadingTrends, setLoadingTrends] = useState(true)
  const [loadingEntities, setLoadingEntities] = useState(false)

  const [hoveredNews, setHoveredNews] = useState(null)
  const [hoveredCluster, setHoveredCluster] = useState(null)
  const [expandedCluster, setExpandedCluster] = useState(null)
  const [hoveredEntity, setHoveredEntity] = useState(null)
  const [hoveredTrend, setHoveredTrend] = useState(null)
  const [hoveredSideCluster, setHoveredSideCluster] = useState(null)

  const [countryFilter, setCountryFilter] = useState('')
  const [eventTypeFilter, setEventTypeFilter] = useState('')
  const [entitySearch, setEntitySearch] = useState('')
  const [entityTypeFilter, setEntityTypeFilter] = useState('')

  const [lastRefresh, setLastRefresh] = useState(null)

  // --- Fetch news ---
  const fetchNews = useCallback(() => {
    setLoadingNews(true)
    const params = new URLSearchParams({ days: '3', limit: '50' })
    if (countryFilter) params.set('country', countryFilter.toUpperCase())
    if (eventTypeFilter) params.set('event_type', eventTypeFilter)
    fetch(`/api/news?${params}`)
      .then(r => r.ok ? r.json() : Promise.reject(r))
      .then(data => { setArticles(Array.isArray(data) ? data : []); setLastRefresh(new Date()) })
      .catch(() => setArticles([]))
      .finally(() => setLoadingNews(false))
  }, [countryFilter, eventTypeFilter])

  // --- Fetch clusters ---
  const fetchClusters = useCallback(() => {
    setLoadingClusters(true)
    fetch('/api/news/clusters?days=3')
      .then(r => r.ok ? r.json() : Promise.reject(r))
      .then(data => setClusters(Array.isArray(data) ? data : []))
      .catch(() => setClusters([]))
      .finally(() => setLoadingClusters(false))
  }, [])

  // --- Fetch trends ---
  const fetchTrends = useCallback(() => {
    setLoadingTrends(true)
    fetch('/api/intelligence/trends?days=7')
      .then(r => r.ok ? r.json() : Promise.reject(r))
      .then(data => setTrends({
        trending: Array.isArray(data?.trending) ? data.trending : [],
        new_entities: Array.isArray(data?.new_entities) ? data.new_entities : [],
      }))
      .catch(() => setTrends({ trending: [], new_entities: [] }))
      .finally(() => setLoadingTrends(false))
  }, [])

  // --- Fetch entities (debounced) ---
  const fetchEntities = useCallback((search, typeFilter) => {
    setLoadingEntities(true)
    const params = new URLSearchParams()
    if (search) params.set('search', search)
    if (typeFilter) params.set('entity_type', typeFilter)
    fetch(`/api/entities?${params}`)
      .then(r => r.ok ? r.json() : Promise.reject(r))
      .then(data => setEntities(Array.isArray(data) ? data : []))
      .catch(() => setEntities([]))
      .finally(() => setLoadingEntities(false))
  }, [])

  // Initial data load
  useEffect(() => {
    fetchNews()
    fetchClusters()
    fetchTrends()
  }, [fetchNews, fetchClusters, fetchTrends])

  // Debounced entity search
  useEffect(() => {
    if (tab !== 'entities') return
    const timer = setTimeout(() => {
      fetchEntities(entitySearch, entityTypeFilter)
    }, 500)
    return () => clearTimeout(timer)
  }, [entitySearch, entityTypeFilter, tab, fetchEntities])

  // Fetch entities immediately when switching to entities tab
  useEffect(() => {
    if (tab === 'entities') {
      fetchEntities(entitySearch, entityTypeFilter)
    }
  }, [tab]) // eslint-disable-line react-hooks/exhaustive-deps

  // --- Severity left border ---
  const severityBorder = severity => {
    if (severity >= 0.8) return { borderLeft: '2px solid #e53e3e' }
    if (severity >= 0.5) return { borderLeft: '2px solid #dd6b20' }
    return {}
  }

  // --- Top clusters for sidebar ---
  const topClusters = (() => {
    const seen = new Set()
    return [...clusters]
      .sort((a, b) => (b.significance || 0) - (a.significance || 0))
      .filter(c => {
        const key = (c.label || '').toLowerCase().trim().slice(0, 60)
        if (!key || seen.has(key)) return false
        seen.add(key)
        return true
      })
      .slice(0, 5)
  })()

  return (
    <div style={s.page}>
      {/* ===== TOP BAR ===== */}
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>
          {'< DASHBOARD'}
        </button>
        <span style={s.sep}>|</span>
        <span style={s.title}>INTELLIGENCE FEED</span>
        <span style={s.refreshInd}>
          {lastRefresh
            ? `UPDATED ${lastRefresh.toLocaleTimeString('en-US', { hour12: false })}`
            : 'LOADING...'}
        </span>
      </div>

      {/* ===== BODY ===== */}
      <div style={s.body}>
        {/* --- LEFT COLUMN --- */}
        <div style={s.mainCol}>
          {/* Tabs */}
          <div style={s.tabsBar}>
            <button style={s.tabBtn(tab === 'news')} onClick={() => setTab('news')}>
              News Feed
            </button>
            <button style={s.tabBtn(tab === 'clusters')} onClick={() => setTab('clusters')}>
              Clusters
            </button>
            <button style={s.tabBtn(tab === 'entities')} onClick={() => setTab('entities')}>
              Entities
            </button>
          </div>

          {/* Filter row (news tab only) */}
          {tab === 'news' && (
            <div style={s.filterRow}>
              <span style={s.filterLabel}>COUNTRY</span>
              <input
                style={s.filterInput}
                placeholder="Country code..."
                value={countryFilter}
                onChange={e => setCountryFilter(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter') fetchNews() }}
              />
              <span style={s.filterLabel}>EVENT TYPE</span>
              <select
                style={s.filterSelect}
                value={eventTypeFilter}
                onChange={e => { setEventTypeFilter(e.target.value); }}
              >
                <option value="">All</option>
                <option value="conflict">Conflict</option>
                <option value="cooperation">Cooperation</option>
                <option value="economic">Economic</option>
                <option value="cyber">Cyber</option>
                <option value="diplomatic">Diplomatic</option>
              </select>
              <button
                style={{
                  ...s.badge('#ebf8ff', '#2b6cb0'),
                  fontSize: '9px', padding: '3px 8px', cursor: 'pointer',
                  border: 'none',
                }}
                onClick={fetchNews}
              >
                APPLY
              </button>
            </div>
          )}

          {/* ===== TAB: NEWS FEED ===== */}
          {tab === 'news' && (
            loadingNews ? (
              <div style={s.loading}>Loading...</div>
            ) : articles.length === 0 ? (
              <div style={s.empty}>No articles found for the current filters.</div>
            ) : (
              articles.map((a, i) => {
                const ec = eventColor(a.event_type)
                const dotColor = SENTIMENT_DOT[a.sentiment] || '#4a5568'
                const country = a.country || (a.countries && a.countries[0]) || ''
                return (
                  <div
                    key={a.id || i}
                    style={{
                      ...s.newsRow(hoveredNews === i),
                      ...severityBorder(a.severity),
                    }}
                    onMouseEnter={() => setHoveredNews(i)}
                    onMouseLeave={() => setHoveredNews(null)}
                    onClick={() => a.url && window.open(a.url, '_blank')}
                  >
                    <div style={s.sentimentDot(dotColor)} />
                    {a.event_type && (
                      <span style={s.badge(ec.bg, ec.fg)}>{a.event_type}</span>
                    )}
                    <span style={s.newsTitle}>{a.title}</span>
                    {a.source && <span style={s.newsMeta}>{a.source}</span>}
                    {a.date && <span style={s.newsDate}>{fmtDate(a.date)}</span>}
                    {country && <span style={{ ...s.newsCountry, cursor: 'pointer' }}
                      onClick={e => { e.stopPropagation(); navigate(`/country/${country}`) }}>{country}</span>}
                  </div>
                )
              })
            )
          )}

          {/* ===== TAB: CLUSTERS ===== */}
          {tab === 'clusters' && (
            loadingClusters ? (
              <div style={s.loading}>Loading...</div>
            ) : clusters.length === 0 ? (
              <div style={s.empty}>No story clusters available.</div>
            ) : (
              clusters.map((c, i) => {
                const catColor = eventColor(c.category)
                const isExpanded = expandedCluster === i
                return (
                  <React.Fragment key={c.id || i}>
                    <div
                      style={s.clusterRow(hoveredCluster === i, isExpanded)}
                      onMouseEnter={() => setHoveredCluster(i)}
                      onMouseLeave={() => setHoveredCluster(null)}
                      onClick={() => setExpandedCluster(isExpanded ? null : i)}
                    >
                      <div style={s.clusterLabel}>{c.label}</div>
                      <div style={s.clusterMeta}>
                        <span style={s.badge(catColor.bg, catColor.fg)}>
                          {c.category || 'general'}
                        </span>
                        <span style={{
                          ...s.badge('#ebf8ff', '#2b6cb0'),
                          fontFamily: 'monospace', fontSize: '10px',
                        }}>
                          {c.articles ? (Array.isArray(c.articles) ? c.articles.length : c.articles) : 0} articles
                        </span>
                        {c.developing && (
                          <span style={s.badge('#fffff0', '#975a16')}>DEVELOPING</span>
                        )}
                        {c.countries && c.countries.length > 0 && (
                          <span style={{ fontSize: '10px', fontFamily: 'monospace', display: 'flex', gap: '3px' }}>
                            {c.countries.map(cc => (
                              <span key={cc} style={{ color: '#2b6cb0', cursor: 'pointer', textDecoration: 'none' }}
                                onClick={e => { e.stopPropagation(); navigate(`/country/${cc}`) }}
                                onMouseEnter={e => e.currentTarget.style.textDecoration = 'underline'}
                                onMouseLeave={e => e.currentTarget.style.textDecoration = 'none'}>
                                {cc}
                              </span>
                            ))}
                          </span>
                        )}
                        <span style={{
                          fontSize: '10px', color: sentimentColor(c.sentiment),
                        }}>
                          {typeof c.sentiment === 'string' ? c.sentiment : ''}
                        </span>
                        <span style={{
                          fontFamily: 'monospace', fontSize: '10px', color: '#4a5568',
                          marginLeft: 'auto',
                        }}>
                          {c.significance != null ? c.significance.toFixed(2) : ''}
                        </span>
                      </div>
                    </div>
                    {isExpanded && (
                      <div style={s.clusterExpanded}>
                        <span>FIRST SEEN: {fmtDate(c.first_seen)}</span>
                        <span style={{ marginLeft: '24px' }}>LATEST: {fmtDate(c.latest)}</span>
                      </div>
                    )}
                  </React.Fragment>
                )
              })
            )
          )}

          {/* ===== TAB: ENTITIES ===== */}
          {tab === 'entities' && (
            <>
              <div style={s.entitySearchRow}>
                <input
                  style={s.entitySearchInput}
                  placeholder="Search entities..."
                  value={entitySearch}
                  onChange={e => setEntitySearch(e.target.value)}
                />
                <select
                  style={s.entityFilterSelect}
                  value={entityTypeFilter}
                  onChange={e => setEntityTypeFilter(e.target.value)}
                >
                  <option value="">All</option>
                  <option value="person">Person</option>
                  <option value="organization">Organization</option>
                  <option value="location">Location</option>
                  <option value="event">Event</option>
                </select>
              </div>
              {loadingEntities ? (
                <div style={s.loading}>Loading...</div>
              ) : entities.length === 0 ? (
                <div style={s.empty}>No entities found.</div>
              ) : (
                entities.map((ent, i) => {
                  const tc = entityColor(ent.type)
                  return (
                    <div
                      key={ent.id || i}
                      style={{ ...s.entityRow(hoveredEntity === i), cursor: 'pointer' }}
                      onMouseEnter={() => setHoveredEntity(i)}
                      onMouseLeave={() => setHoveredEntity(null)}
                      onClick={() => {
                        if (ent.country) navigate(`/country/${ent.country}`)
                        else if (ent.type === 'person') navigate(`/actors`)
                        else navigate(`/explore?q=${encodeURIComponent(ent.name)}`)
                      }}
                    >
                      {ent.type && (
                        <span style={s.badge(tc.bg, tc.fg)}>{ent.type}</span>
                      )}
                      <span style={s.entityName}>{ent.name}</span>
                      {ent.country && (
                        <span style={{ fontSize: '10px', color: '#2b6cb0', fontFamily: 'monospace' }}>
                          {ent.country}
                        </span>
                      )}
                      {ent.confidence != null && (
                        <span style={{ fontSize: '10px', color: '#4a5568', fontFamily: 'monospace' }}>
                          {typeof ent.confidence === 'number' ? ent.confidence.toFixed(2) : ent.confidence}
                        </span>
                      )}
                      {ent.description && (
                        <span style={s.entityDesc}>{truncate(ent.description, 60)}</span>
                      )}
                    </div>
                  )
                })
              )}
            </>
          )}
        </div>

        {/* --- RIGHT SIDEBAR --- */}
        <div style={s.sidebar}>
          {/* Panel 1: Trending Intelligence */}
          <div style={s.panel}>
            <div style={s.panelHead}>
              <span style={s.panelTitle}>Trending Intelligence</span>
            </div>
            <div style={s.panelBody}>
              {loadingTrends ? (
                <div style={{ ...s.loading, padding: '16px' }}>Loading...</div>
              ) : trends.trending.length === 0 ? (
                <div style={{ ...s.empty, padding: '16px' }}>No trending data.</div>
              ) : (
                trends.trending.map((t, i) => (
                  <div
                    key={i}
                    style={{ ...s.trendRow(hoveredTrend === i), cursor: 'pointer' }}
                    onMouseEnter={() => setHoveredTrend(i)}
                    onMouseLeave={() => setHoveredTrend(null)}
                    onClick={() => navigate(`/explore?q=${encodeURIComponent(t.label || t.name || t.topic || '')}`)}
                  >
                    <span style={s.trendRank}>{i + 1}</span>
                    <span style={s.trendLabel}>{t.label || t.name || t.topic || ''}</span>
                    <span style={s.trendIndicator(t.direction === 'up' || t.change > 0)}>
                      {t.direction === 'up' || t.change > 0 ? '▲' : '▼'}
                      {t.change != null ? ` ${Math.abs(t.change)}` : ''}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Panel 2: New Entities */}
          <div style={s.panel}>
            <div style={s.panelHead}>
              <span style={s.panelTitle}>New Entities</span>
            </div>
            <div style={s.panelBody}>
              {loadingTrends ? (
                <div style={{ ...s.loading, padding: '16px' }}>Loading...</div>
              ) : trends.new_entities.length === 0 ? (
                <div style={{ ...s.empty, padding: '16px' }}>No new entities.</div>
              ) : (
                trends.new_entities.map((ne, i) => {
                  const tc = entityColor(ne.type)
                  return (
                    <div key={i} style={s.newEntityRow}>
                      {ne.type && (
                        <span style={s.badge(tc.bg, tc.fg)}>{ne.type}</span>
                      )}
                      <span style={s.newEntityName}>{ne.name}</span>
                      {ne.first_seen && (
                        <span style={s.newEntityDate}>{fmtDate(ne.first_seen)}</span>
                      )}
                    </div>
                  )
                })
              )}
            </div>
          </div>

          {/* Panel 3: Story Clusters */}
          <div style={s.panel}>
            <div style={s.panelHead}>
              <span style={s.panelTitle}>Story Clusters</span>
            </div>
            <div style={s.panelBody}>
              {loadingClusters ? (
                <div style={{ ...s.loading, padding: '16px' }}>Loading...</div>
              ) : topClusters.length === 0 ? (
                <div style={{ ...s.empty, padding: '16px' }}>No clusters.</div>
              ) : (
                topClusters.map((c, i) => (
                  <div
                    key={c.id || i}
                    style={s.sideClusterRow(hoveredSideCluster === i)}
                    onMouseEnter={() => setHoveredSideCluster(i)}
                    onMouseLeave={() => setHoveredSideCluster(null)}
                  >
                    <div style={s.sideClusterLabel}>{c.label}</div>
                    <div style={s.sideClusterMeta}>
                      <span style={{
                        fontSize: '9px', color: '#4a5568', fontFamily: 'monospace',
                      }}>
                        {c.articles ? (Array.isArray(c.articles) ? c.articles.length : c.articles) : 0} articles
                      </span>
                      {c.developing && (
                        <span style={s.badge('#fffff0', '#975a16')}>DEVELOPING</span>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
