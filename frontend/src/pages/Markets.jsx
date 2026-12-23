import React, { useState, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer,
  BarChart, Bar, LineChart, Line,
} from 'recharts'

const fmtPrice = v => {
  if (v == null) return '-'
  if (v >= 10000) return v.toLocaleString('en-US', { maximumFractionDigits: 0 })
  return v.toLocaleString('en-US', { maximumFractionDigits: 2 })
}
const pctColor = v => {
  if (v == null) return '#718096'
  return v > 0 ? '#38a169' : v < 0 ? '#e53e3e' : '#718096'
}
const pctStr = v => {
  if (v == null) return '-'
  return `${v > 0 ? '+' : ''}${v.toFixed(2)}%`
}

const REGION_MAP = {
  'S&P 500': 'Americas', 'TSX': 'Americas', 'Bovespa': 'Americas', 'MERVAL': 'Americas', 'IPC Mexico': 'Americas',
  'FTSE 100': 'Europe', 'DAX': 'Europe', 'CAC 40': 'Europe', 'IBEX 35': 'Europe', 'FTSE MIB': 'Europe',
  'AEX': 'Europe', 'SMI': 'Europe', 'BIST 100': 'Europe',
  'Nikkei 225': 'Asia-Pacific', 'Hang Seng': 'Asia-Pacific', 'SSE Composite': 'Asia-Pacific',
  'KOSPI': 'Asia-Pacific', 'BSE Sensex': 'Asia-Pacific', 'ASX 200': 'Asia-Pacific',
  'Jakarta Composite': 'Asia-Pacific', 'TAIEX': 'Asia-Pacific', 'STI': 'Asia-Pacific',
  'JSE Top 40': 'Africa & ME', 'TA-125': 'Africa & ME',
}

const tooltipStyle = { background: '#f1f3f5', border: '1px solid #e2e8f0', color: '#4a5568', fontSize: '11px' }
const tickStyle = { fill: '#718096', fontSize: 9 }

export default function MarketsPage() {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [regionFilter, setRegionFilter] = useState('All')
  const [sortBy, setSortBy] = useState('name')

  useEffect(() => {
    fetch('/api/markets').then(r => r.json()).then(setData).catch(console.error)
  }, [])

  useEffect(() => {
    if (!selected) { setDetail(null); return }
    fetch(`/api/markets/${encodeURIComponent(selected)}?days=365`)
      .then(r => r.json()).then(setDetail).catch(console.error)
  }, [selected])

  const regions = useMemo(() => {
    if (!data?.indices) return ['All']
    const r = new Set(data.indices.map(i => REGION_MAP[i.name] || 'Other'))
    return ['All', ...Array.from(r).sort()]
  }, [data])

  const indices = useMemo(() => {
    if (!data?.indices) return []
    let list = data.indices
    if (regionFilter !== 'All') {
      list = list.filter(i => (REGION_MAP[i.name] || 'Other') === regionFilter)
    }
    if (sortBy === 'name') list = [...list].sort((a, b) => a.name.localeCompare(b.name))
    else if (sortBy === 'change_1d') list = [...list].sort((a, b) => (b.change_1d || 0) - (a.change_1d || 0))
    else if (sortBy === 'change_7d') list = [...list].sort((a, b) => (b.change_7d || 0) - (a.change_7d || 0))
    else if (sortBy === 'change_30d') list = [...list].sort((a, b) => (b.change_30d || 0) - (a.change_30d || 0))
    else if (sortBy === 'price') list = [...list].sort((a, b) => (b.latest_close || 0) - (a.latest_close || 0))
    return list
  }, [data, regionFilter, sortBy])

  const globalStats = useMemo(() => {
    if (!data?.indices?.length) return {}
    const up1d = data.indices.filter(i => (i.change_1d || 0) > 0).length
    const dn1d = data.indices.filter(i => (i.change_1d || 0) < 0).length
    const avg1d = data.indices.reduce((s, i) => s + (i.change_1d || 0), 0) / data.indices.length
    const avg7d = data.indices.reduce((s, i) => s + (i.change_7d || 0), 0) / data.indices.length
    const avg30d = data.indices.reduce((s, i) => s + (i.change_30d || 0), 0) / data.indices.length
    const best = data.indices.reduce((b, i) => (i.change_1d || 0) > (b.change_1d || 0) ? i : b, data.indices[0])
    const worst = data.indices.reduce((w, i) => (i.change_1d || 0) < (w.change_1d || 0) ? i : w, data.indices[0])
    return { up1d, dn1d, avg1d, avg7d, avg30d, best, worst, total: data.indices.length }
  }, [data])

  if (!data) return (
    <div style={s.page}><div style={{ padding: '40px 16px', color: '#4a5568' }}>Loading markets...</div></div>
  )

  return (
    <div style={s.page}>
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>&larr; DASHBOARD</button>
        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.title}>GLOBAL MARKETS</span>
        <span style={{ fontSize: '10px', color: '#718096', marginLeft: '8px' }}>
          {data.indices?.length || 0} indices tracked
        </span>
        <div style={{ marginLeft: 'auto', display: 'flex', gap: '4px', alignItems: 'center' }}>
          {regions.map(r => (
            <button key={r} style={{
              ...s.filterBtn,
              background: regionFilter === r ? '#2b6cb0' : 'transparent',
              color: regionFilter === r ? '#fff' : '#4a5568',
            }} onClick={() => setRegionFilter(r)}>{r}</button>
          ))}
          <span style={{ width: '1px', height: '14px', background: '#e2e8f0', margin: '0 4px' }} />
          <select style={s.sortSelect} value={sortBy} onChange={e => setSortBy(e.target.value)}>
            <option value="name">Name</option>
            <option value="change_1d">1D Change</option>
            <option value="change_7d">7D Change</option>
            <option value="change_30d">30D Change</option>
            <option value="price">Price</option>
          </select>
        </div>
      </div>

      {/* Global stats strip */}
      <div style={s.statsBar}>
        <div style={s.stat}>
          <div style={{ ...s.statVal, color: '#1a202c' }}>{globalStats.total}</div>
          <div style={s.statLbl}>Indices</div>
        </div>
        <div style={s.stat}>
          <div style={{ ...s.statVal, color: '#38a169' }}>{globalStats.up1d}</div>
          <div style={s.statLbl}>Advancing</div>
        </div>
        <div style={s.stat}>
          <div style={{ ...s.statVal, color: '#e53e3e' }}>{globalStats.dn1d}</div>
          <div style={s.statLbl}>Declining</div>
        </div>
        <div style={s.stat}>
          <div style={{ ...s.statVal, color: pctColor(globalStats.avg1d) }}>{pctStr(globalStats.avg1d)}</div>
          <div style={s.statLbl}>Avg 1D</div>
        </div>
        <div style={s.stat}>
          <div style={{ ...s.statVal, color: pctColor(globalStats.avg7d) }}>{pctStr(globalStats.avg7d)}</div>
          <div style={s.statLbl}>Avg 7D</div>
        </div>
        <div style={s.stat}>
          <div style={{ ...s.statVal, color: pctColor(globalStats.avg30d) }}>{pctStr(globalStats.avg30d)}</div>
          <div style={s.statLbl}>Avg 30D</div>
        </div>
        {globalStats.best && (
          <div style={s.stat}>
            <div style={{ ...s.statVal, color: '#38a169', fontSize: '11px' }}>{globalStats.best.name}</div>
            <div style={s.statLbl}>Best 1D ({pctStr(globalStats.best.change_1d)})</div>
          </div>
        )}
        {globalStats.worst && (
          <div style={s.stat}>
            <div style={{ ...s.statVal, color: '#e53e3e', fontSize: '11px' }}>{globalStats.worst.name}</div>
            <div style={s.statLbl}>Worst 1D ({pctStr(globalStats.worst.change_1d)})</div>
          </div>
        )}
      </div>

      <div style={s.body}>
        {/* Index grid */}
        <div style={s.mainCol}>
          <div style={s.grid}>
            {indices.map(idx => {
              const sparkData = (idx.data || []).slice(-30).map(d => ({ close: d.close }))
              const isUp = (idx.change_1d || 0) >= 0
              return (
                <div key={idx.name} style={{
                  ...s.card,
                  borderLeft: `3px solid ${isUp ? '#38a169' : '#e53e3e'}`,
                  background: selected === idx.name ? '#f7fafc' : '#fff',
                }} onClick={() => setSelected(idx.name === selected ? null : idx.name)}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '4px' }}>
                    <div>
                      <div style={s.cardName}>{idx.name}</div>
                      <div style={s.cardCountry}>
                        {idx.country_code && (
                          <span style={{ cursor: 'pointer', color: '#2b6cb0' }}
                            onClick={e => { e.stopPropagation(); navigate(`/country/${idx.country_code}`) }}>
                            {idx.country_code}
                          </span>
                        )}
                        {REGION_MAP[idx.name] && <span style={{ color: '#a0aec0' }}> {REGION_MAP[idx.name]}</span>}
                      </div>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '16px', fontWeight: '700', color: '#1a202c' }}>
                        {fmtPrice(idx.latest_close)}
                      </div>
                      <div style={{ fontSize: '9px', color: '#a0aec0' }}>{idx.latest_date}</div>
                    </div>
                  </div>

                  {/* Mini sparkline */}
                  <div style={{ height: '40px', margin: '4px 0' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={sparkData}>
                        <defs>
                          <linearGradient id={`spark-${idx.name.replace(/[^a-z0-9]/gi, '')}`} x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor={isUp ? '#38a169' : '#e53e3e'} stopOpacity={0.3} />
                            <stop offset="95%" stopColor={isUp ? '#38a169' : '#e53e3e'} stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <Area type="monotone" dataKey="close"
                          stroke={isUp ? '#38a169' : '#e53e3e'} strokeWidth={1.5}
                          fill={`url(#spark-${idx.name.replace(/[^a-z0-9]/gi, '')})`} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>

                  <div style={{ display: 'flex', gap: '8px', justifyContent: 'space-between' }}>
                    <div style={{ textAlign: 'center' }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '600', color: pctColor(idx.change_1d) }}>
                        {pctStr(idx.change_1d)}
                      </div>
                      <div style={s.changeLbl}>1D</div>
                    </div>
                    <div style={{ textAlign: 'center' }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '600', color: pctColor(idx.change_7d) }}>
                        {pctStr(idx.change_7d)}
                      </div>
                      <div style={s.changeLbl}>7D</div>
                    </div>
                    <div style={{ textAlign: 'center' }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '600', color: pctColor(idx.change_30d) }}>
                        {pctStr(idx.change_30d)}
                      </div>
                      <div style={s.changeLbl}>30D</div>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Detail panel */}
        <div style={s.sidebar}>
          {!selected && (
            <div style={{ padding: '40px 16px', textAlign: 'center', color: '#a0aec0', fontSize: '12px' }}>
              Select an index to view details
            </div>
          )}
          {selected && !detail && (
            <div style={{ padding: '40px 16px', textAlign: 'center', color: '#a0aec0', fontSize: '12px' }}>
              Loading...
            </div>
          )}
          {selected && detail && !detail.error && (() => {
            const pts = detail.data || []
            const chartData = pts.map(d => ({
              date: new Date(d.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
              close: d.close,
              volume: d.volume,
            }))
            const dailyReturns = pts.filter(d => d.change_pct != null).map(d => ({
              date: new Date(d.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
              change: d.change_pct,
            }))
            const latestIdx = data?.indices?.find(i => i.name === selected)
            const high52 = pts.length ? Math.max(...pts.map(d => d.high || d.close || 0)) : null
            const low52 = pts.length ? Math.min(...pts.filter(d => (d.low || d.close) > 0).map(d => d.low || d.close)) : null
            const avgVol = pts.filter(d => d.volume).length ? Math.round(pts.filter(d => d.volume).reduce((s, d) => s + d.volume, 0) / pts.filter(d => d.volume).length) : null

            return (
              <>
                <div style={s.detailHead}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div>
                      <div style={{ fontSize: '14px', fontWeight: '700', color: '#1a202c' }}>{detail.name}</div>
                      {detail.country_code && (
                        <div style={{ fontSize: '10px', color: '#2b6cb0', cursor: 'pointer', marginTop: '2px' }}
                          onClick={() => navigate(`/country/${detail.country_code}`)}>
                          View country profile &rarr;
                        </div>
                      )}
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '22px', fontWeight: '700', color: '#1a202c' }}>
                        {fmtPrice(detail.latest?.close)}
                      </div>
                      <div style={{ fontFamily: 'monospace', fontSize: '12px', fontWeight: '600',
                        color: pctColor(latestIdx?.change_1d) }}>
                        {pctStr(latestIdx?.change_1d)}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Key stats */}
                <div style={s.detailStats}>
                  <div style={s.detailStat}>
                    <div style={s.detailStatVal}>{high52 != null ? fmtPrice(high52) : '-'}</div>
                    <div style={s.detailStatLbl}>52W High</div>
                  </div>
                  <div style={s.detailStat}>
                    <div style={s.detailStatVal}>{low52 != null ? fmtPrice(low52) : '-'}</div>
                    <div style={s.detailStatLbl}>52W Low</div>
                  </div>
                  <div style={s.detailStat}>
                    <div style={s.detailStatVal}>{detail.total_points}</div>
                    <div style={s.detailStatLbl}>Data Points</div>
                  </div>
                  {avgVol && (
                    <div style={s.detailStat}>
                      <div style={s.detailStatVal}>{avgVol >= 1e9 ? `${(avgVol/1e9).toFixed(1)}B` : avgVol >= 1e6 ? `${(avgVol/1e6).toFixed(0)}M` : avgVol >= 1e3 ? `${(avgVol/1e3).toFixed(0)}K` : avgVol}</div>
                      <div style={s.detailStatLbl}>Avg Volume</div>
                    </div>
                  )}
                </div>

                {/* Price chart */}
                <div style={s.detailPanel}>
                  <div style={s.detailPanelHead}>Price — 1 Year</div>
                  <div style={{ padding: '8px 12px' }}>
                    <ResponsiveContainer width="100%" height={200}>
                      <AreaChart data={chartData}>
                        <defs>
                          <linearGradient id="priceGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#2b6cb0" stopOpacity={0.3} />
                            <stop offset="95%" stopColor="#2b6cb0" stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <XAxis dataKey="date" tick={tickStyle} interval="preserveStartEnd" />
                        <YAxis tick={tickStyle} domain={['auto', 'auto']} width={55} />
                        <Tooltip contentStyle={tooltipStyle} />
                        <Area type="monotone" dataKey="close" stroke="#4299e1" strokeWidth={1.5} fill="url(#priceGrad)" />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Daily returns */}
                {dailyReturns.length > 0 && (
                  <div style={s.detailPanel}>
                    <div style={s.detailPanelHead}>Daily Returns %</div>
                    <div style={{ padding: '8px 12px' }}>
                      <ResponsiveContainer width="100%" height={120}>
                        <BarChart data={dailyReturns.slice(-60)}>
                          <XAxis dataKey="date" tick={tickStyle} interval="preserveStartEnd" />
                          <YAxis tick={tickStyle} width={35} />
                          <Tooltip contentStyle={tooltipStyle} />
                          <Bar dataKey="change" fill="#2b6cb0" radius={[1, 1, 0, 0]}
                            fillOpacity={0.8}
                            isAnimationActive={false}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {/* Change summary */}
                <div style={s.detailPanel}>
                  <div style={s.detailPanelHead}>Performance</div>
                  <div style={{ padding: '8px 12px' }}>
                    {[
                      { label: '1 Day', val: latestIdx?.change_1d },
                      { label: '7 Days', val: latestIdx?.change_7d },
                      { label: '30 Days', val: latestIdx?.change_30d },
                    ].map(p => (
                      <div key={p.label} style={{ display: 'flex', justifyContent: 'space-between', padding: '4px 0', borderBottom: '1px solid #f1f3f5' }}>
                        <span style={{ fontSize: '11px', color: '#4a5568' }}>{p.label}</span>
                        <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '600', color: pctColor(p.val) }}>
                          {pctStr(p.val)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )
          })()}
        </div>
      </div>
    </div>
  )
}

const s = {
  page: { minHeight: '100vh', background: '#ffffff', color: '#4a5568', fontFamily: "'Inter', -apple-system, sans-serif", fontSize: '13px' },
  topBar: {
    display: 'flex', alignItems: 'center', gap: '12px',
    height: '36px', padding: '0 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', fontSize: '11px',
  },
  backBtn: { background: 'none', border: 'none', color: '#4a5568', cursor: 'pointer', fontSize: '11px', padding: '0' },
  title: { fontWeight: '700', color: '#1a202c', fontSize: '14px' },
  filterBtn: {
    background: 'none', border: '1px solid #e2e8f0', borderRadius: '2px',
    cursor: 'pointer', fontSize: '9px', padding: '2px 8px', fontWeight: '600',
    letterSpacing: '0.5px',
  },
  sortSelect: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', borderRadius: '2px',
    color: '#4a5568', fontSize: '10px', padding: '2px 4px', cursor: 'pointer',
  },

  statsBar: {
    display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0',
  },
  stat: {
    flex: 1, padding: '8px 12px', borderRight: '1px solid #e2e8f0',
    textAlign: 'center', minWidth: '80px',
  },
  statVal: { fontFamily: 'monospace', fontSize: '14px', fontWeight: '700' },
  statLbl: { fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', marginTop: '1px' },

  body: { display: 'grid', gridTemplateColumns: '1fr 380px', height: 'calc(100vh - 36px - 46px)' },
  mainCol: { overflow: 'auto', borderRight: '1px solid #e2e8f0' },
  sidebar: { overflow: 'auto', background: '#f8f9fa' },

  grid: {
    display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
    gap: '0', padding: '0',
  },
  card: {
    padding: '12px 16px', borderBottom: '1px solid #e2e8f0', borderRight: '1px solid #e2e8f0',
    cursor: 'pointer', transition: 'background 0.1s',
  },
  cardName: { fontSize: '12px', fontWeight: '700', color: '#1a202c' },
  cardCountry: { fontSize: '9px', marginTop: '1px' },
  changeLbl: { fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px' },

  detailHead: { padding: '12px 16px', borderBottom: '1px solid #e2e8f0', background: '#fff' },
  detailStats: { display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0' },
  detailStat: { flex: 1, padding: '8px 12px', borderRight: '1px solid #e2e8f0', textAlign: 'center' },
  detailStatVal: { fontFamily: 'monospace', fontSize: '13px', fontWeight: '700', color: '#1a202c' },
  detailStatLbl: { fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', marginTop: '1px' },

  detailPanel: { borderBottom: '1px solid #e2e8f0' },
  detailPanelHead: {
    padding: '6px 12px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0',
    fontSize: '10px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600',
  },
}
