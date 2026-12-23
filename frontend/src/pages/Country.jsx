import React, { useState, useEffect, useMemo } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  LineChart, Line, AreaChart, Area, PieChart, Pie, Cell,
} from 'recharts'
import { riskColor, fmtNum, fmtUsd } from '../utils'

const fmtPop = v => {
  if (!v) return '-'
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`
  if (v >= 1e3) return `${(v / 1e3).toFixed(0)}K`
  return String(Math.round(v))
}

const tooltipStyle = { background: '#f1f3f5', border: '1px solid #e2e8f0', color: '#4a5568', fontSize: '11px' }
const tickStyle = { fill: '#718096', fontSize: 10 }
const CHART_COLORS = ['#2b6cb0', '#2f855a', '#c05621', '#6b46c1', '#c53030', '#2c7a7b', '#975a16', '#553c9a']

const CATEGORY_ORDER = ['head_of_state', 'cabinet', 'military', 'intelligence', 'central_bank', 'business', 'tech_leader']
const CATEGORY_LABELS = {
  head_of_state: 'Head of State',
  cabinet: 'Cabinet',
  military: 'Defence & Military',
  intelligence: 'Intelligence',
  central_bank: 'Central Bank',
  business: 'Business Leaders',
  tech_leader: 'Technology',
}
const CATEGORY_COLORS = {
  head_of_state: { bg: '#ebf8ff', fg: '#2c5282' },
  cabinet: { bg: '#faf5ff', fg: '#6b46c1' },
  military: { bg: '#fff5f5', fg: '#c53030' },
  intelligence: { bg: '#fffff0', fg: '#975a16' },
  central_bank: { bg: '#f0fff4', fg: '#276749' },
  business: { bg: '#ebf8ff', fg: '#2b6cb0' },
  tech_leader: { bg: '#f0fff4', fg: '#38a169' },
}

const s = {
  page: { minHeight: '100vh', background: '#ffffff', color: '#4a5568', fontFamily: "'Inter', -apple-system, sans-serif", fontSize: '13px' },

  topBar: {
    display: 'flex', alignItems: 'center', gap: '12px',
    height: '36px', padding: '0 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', fontSize: '11px',
  },
  backBtn: { background: 'none', border: 'none', color: '#4a5568', cursor: 'pointer', fontSize: '11px', padding: '0' },
  countryName: { fontWeight: '700', color: '#1a202c', fontSize: '14px' },
  region: { color: '#4a5568', fontSize: '11px' },

  body: { display: 'grid', gridTemplateColumns: '1fr 320px', height: 'calc(100vh - 36px)' },
  mainCol: { overflow: 'auto', borderRight: '1px solid #e2e8f0' },
  sidebar: { overflow: 'auto', background: '#f8f9fa' },

  riskBar: { display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0' },
  riskItem: { flex: 1, padding: '10px 12px', borderRight: '1px solid #e2e8f0', textAlign: 'center' },
  riskVal: { fontFamily: 'monospace', fontSize: '20px', fontWeight: '700' },
  riskLbl: { fontSize: '8px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', marginTop: '2px' },

  panel: { borderBottom: '1px solid #e2e8f0' },
  panelHead: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '8px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0',
  },
  panelTitle: { fontSize: '10px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600' },
  panelBody: { padding: '12px 16px' },

  grid2: { display: 'grid', gridTemplateColumns: '1fr 1fr', borderBottom: '1px solid #e2e8f0' },
  grid3: { display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', borderBottom: '1px solid #e2e8f0' },

  assessment: {
    fontSize: '12px', lineHeight: '1.7', color: '#4a5568', padding: '12px 16px',
    borderLeft: '2px solid #ebf8ff', margin: '0 16px 12px', background: '#f8f9fa',
  },

  row: {
    display: 'flex', alignItems: 'center', padding: '4px 16px', gap: '8px',
    borderBottom: '1px solid #f1f3f5', fontSize: '11px',
  },
  mono: { fontFamily: 'monospace' },

  sidePanel: { borderBottom: '1px solid #e2e8f0' },
  sidePanelHead: { padding: '8px 12px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' },

  kpiRow: {
    display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0', flexWrap: 'wrap',
  },
  kpi: {
    flex: '1 1 100px', padding: '8px 12px', borderRight: '1px solid #e2e8f0',
    textAlign: 'center', minWidth: '80px',
  },
  kpiVal: { fontFamily: 'monospace', fontSize: '14px', fontWeight: '700', color: '#1a202c' },
  kpiLbl: { fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', marginTop: '1px' },
}

export default function CountryPage() {
  const { code } = useParams()
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [leaders, setLeaders] = useState([])
  const [elections, setElections] = useState([])
  const [trendingTopics, setTrendingTopics] = useState([])
  const [escalation, setEscalation] = useState(null)
  const [countryNarratives, setCountryNarratives] = useState([])
  const [strategic, setStrategic] = useState(null)
  const [policyData, setPolicyData] = useState(null)

  useEffect(() => {
    fetch(`/api/countries/${code}`).then(r => r.json()).then(setData).catch(console.error)
    fetch(`/api/country/${code}/strategic`).then(r => r.json()).then(setStrategic).catch(() => {})
    fetch(`/api/country/${code}/policy-landscape`).then(r => r.json()).then(setPolicyData).catch(() => {})
    fetch(`/api/political/leaders?country_code=${code}`).then(r => r.json()).then(d => {
      setLeaders(Array.isArray(d) ? d : [])
    }).catch(() => {})
    fetch(`/api/political/elections?country_code=${code}`).then(r => r.json()).then(d => {
      setElections(Array.isArray(d) ? d : [])
    }).catch(() => {})
    fetch('/api/analysis/trending-topics?limit=20').then(r => r.json()).then(d => {
      setTrendingTopics((Array.isArray(d) ? d : []).filter(t =>
        (t.countries || []).some(c => c.code === code)
      ))
    }).catch(() => {})
    fetch(`/api/analysis/escalation-forecast?countries=${code}`).then(r => r.json()).then(d => {
      const arr = Array.isArray(d) ? d : []
      setEscalation(arr[0] || null)
    }).catch(() => {})
    fetch(`/api/analysis/narratives?country=${code}`).then(r => r.json()).then(d => {
      setCountryNarratives(Array.isArray(d) ? d : [])
    }).catch(() => {})
  }, [code])

  const indicators = data?.economic_indicators
  const [chartYearFrom, setChartYearFrom] = useState(2015)
  const [chartYearTo, setChartYearTo] = useState(2026)

  const yearRange = useMemo(() => {
    if (!indicators?.length) return { min: 2015, max: 2026 }
    const years = indicators.map(i => i.year).filter(Boolean)
    return { min: Math.min(...years), max: Math.max(...years) }
  }, [indicators])

  const filterByYear = data => data.filter(d => d.year >= chartYearFrom && d.year <= chartYearTo)

  const latestByCode = useMemo(() => {
    const map = {}
    for (const i of (indicators || [])) {
      if (!map[i.code] || i.year > map[i.code].year) map[i.code] = i
    }
    return map
  }, [indicators])

  const gdpData = useMemo(() =>
    (indicators || []).filter(i => i.code === 'NY.GDP.MKTP.KD.ZG').sort((a, b) => a.year - b.year).map(i => ({ year: i.year, value: +i.value.toFixed(2) })),
    [indicators]
  )
  const debtData = useMemo(() =>
    (indicators || []).filter(i => i.code === 'GC.DOD.TOTL.GD.ZS').sort((a, b) => a.year - b.year).map(i => ({ year: i.year, value: +i.value.toFixed(1) })),
    [indicators]
  )
  const inflationData = useMemo(() =>
    (indicators || []).filter(i => i.code === 'FP.CPI.TOTL.ZG').sort((a, b) => a.year - b.year).map(i => ({ year: i.year, value: +i.value.toFixed(2) })),
    [indicators]
  )
  const unemploymentData = useMemo(() =>
    (indicators || []).filter(i => i.code === 'SL.UEM.TOTL.ZS').sort((a, b) => a.year - b.year).map(i => ({ year: i.year, value: +i.value.toFixed(2) })),
    [indicators]
  )
  const popData = useMemo(() =>
    (indicators || []).filter(i => i.code === 'SP.POP.TOTL').sort((a, b) => a.year - b.year).map(i => ({ year: i.year, value: i.value })),
    [indicators]
  )
  const milData = useMemo(() =>
    (indicators || []).filter(i => i.code === 'MS.MIL.XPND.GD.ZS').sort((a, b) => a.year - b.year).map(i => ({ year: i.year, value: +i.value.toFixed(2) })),
    [indicators]
  )

  const leadersByCategory = useMemo(() => {
    const map = {}
    for (const l of leaders) {
      const cat = l.category || 'head_of_state'
      if (!map[cat]) map[cat] = []
      map[cat].push(l)
    }
    return map
  }, [leaders])

  const tradePartners = data?.trade_partners
  const tradeByType = useMemo(() => {
    if (!tradePartners?.length) return []
    const totalExp = tradePartners.reduce((acc, t) => acc + (t.exports || 0), 0)
    const totalImp = tradePartners.reduce((acc, t) => acc + (t.imports || 0), 0)
    return [
      { name: 'Exports', value: totalExp },
      { name: 'Imports', value: totalImp },
    ]
  }, [tradePartners])

  if (!data?.country) return (
    <div style={s.page}><div style={{ padding: '40px 16px', color: '#4a5568' }}>Loading...</div></div>
  )

  const { country, profile, recent_events, relationships, economic_indicators, cyber_threats, market_data, trade_partners, cyber_attributions, conflict_zones, sanctions, news, political_events, energy_dependencies, supply_chains, alliances } = data

  const riskItems = profile ? [
    { label: 'Overall', value: profile.overall_risk },
    { label: 'Conflict', value: profile.conflict_risk },
    { label: 'Cyber', value: profile.cyber_risk },
    { label: 'Economic', value: profile.economic_risk },
    { label: 'Political', value: profile.political_risk },
    { label: 'Unrest', value: profile.civil_unrest_risk },
  ] : []

  const marketChart = market_data?.map(m => ({
    date: new Date(m.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
    close: m.close,
  })) || []

  const headOfState = leadersByCategory['head_of_state']?.[0]
  const cabinetMembers = leadersByCategory['cabinet'] || []

  const latestGdp = latestByCode['NY.GDP.MKTP.CD']
  const latestPop = latestByCode['SP.POP.TOTL']
  const latestInflation = latestByCode['FP.CPI.TOTL.ZG']
  const latestUnemp = latestByCode['SL.UEM.TOTL.ZS']
  const latestMil = latestByCode['MS.MIL.XPND.GD.ZS']
  const latestDebt = latestByCode['GC.DOD.TOTL.GD.ZS']

  return (
    <div style={s.page}>
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>&larr; DASHBOARD</button>
        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.countryName}>{country.name}</span>
        <span style={s.region}>{country.sub_region}</span>
        <span style={{ ...s.mono, marginLeft: 'auto', color: '#4a5568', fontSize: '10px' }}>{country.code}</span>
      </div>

      <div style={s.body}>
        <div style={s.mainCol}>
          {/* Risk scores */}
          <div style={s.riskBar}>
            {riskItems.map(r => (
              <div key={r.label} style={s.riskItem}>
                <div style={{ ...s.riskVal, color: riskColor(r.value || 0) }}>{(r.value || 0).toFixed(0)}</div>
                <div style={s.riskLbl}>{r.label}</div>
              </div>
            ))}
          </div>

          {/* Escalation Risk Assessment */}
          {escalation && (() => {
            const f = escalation.factors || {}
            const trendColors = { escalating: '#e53e3e', elevated: '#dd6b20', moderate: '#d69e2e', stable: '#38a169' }
            const trendBg = { escalating: '#fff5f5', elevated: '#fffff0', moderate: '#fffff0', stable: '#f0fff4' }
            const riskPct = Math.round(escalation.risk_score * 100)
            const factors = [
              { key: 'Country Risk Profile', val: f.profile_risk || 0, desc: 'Composite of conflict, political, unrest, economic, and cyber risk scores' },
              { key: 'News Sentiment', val: f.news_signal || 0, desc: 'Negative media coverage and conflict-related reporting from 50+ RSS feeds' },
              { key: 'Event Intelligence', val: f.gdelt_signal || 0, desc: 'Conflict event ratio and cooperation/hostility index' },
              { key: 'Active Conflict Zone', val: f.conflict_zone || 0, desc: 'Presence and intensity of tracked armed conflicts' },
              { key: 'Sanctions Pressure', val: f.sanctions_pressure || 0, desc: 'Volume of active sanctions indicating international isolation' },
              { key: 'Event Volume Spike', val: f.volume_spike || 0, desc: 'Recent surge in event reporting vs baseline frequency' },
              { key: 'Economic Stress', val: f.economic_stress || 0, desc: 'Composite of inflation, debt/GDP, unemployment, and GDP contraction' },
              { key: 'Dependency Risk', val: f.dependency_risk || 0, desc: 'Energy and trade concentration exposure to volatile partners' },
              { key: 'Pressure Signals', val: f.pressure_signal || 0, desc: 'Diversity and intensity of migration, fiscal, conflict, and sentiment pressures' },
              { key: 'Market Volatility', val: f.market_volatility || 0, desc: 'Stock market volatility and decline trends signalling instability' },
            ]
            return (
              <div style={s.panel}>
                <div style={s.panelHead}>
                  <span style={s.panelTitle}>Escalation Risk Assessment</span>
                  <span style={{
                    fontSize: '8px', padding: '2px 8px', borderRadius: '8px', fontWeight: '700',
                    textTransform: 'uppercase', letterSpacing: '0.5px',
                    background: trendBg[escalation.trend] || '#f0fff4',
                    color: trendColors[escalation.trend] || '#38a169',
                  }}>{escalation.trend}</span>
                </div>
                <div style={s.panelBody}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '16px', marginBottom: '12px' }}>
                    <div style={{ textAlign: 'center' }}>
                      <div style={{
                        fontFamily: 'monospace', fontSize: '32px', fontWeight: '700',
                        color: trendColors[escalation.trend] || '#38a169',
                      }}>{riskPct}</div>
                      <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Risk Score</div>
                    </div>
                    <div style={{ flex: 1 }}>
                      <div style={{
                        height: '8px', borderRadius: '4px', background: '#e2e8f0', overflow: 'hidden', marginBottom: '4px',
                      }}>
                        <div style={{
                          height: '100%', borderRadius: '4px', width: `${riskPct}%`,
                          background: `linear-gradient(90deg, ${trendColors.stable}, ${riskPct > 60 ? trendColors.escalating : riskPct > 40 ? trendColors.elevated : trendColors.moderate})`,
                          transition: 'width 0.5s',
                        }} />
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '8px', color: '#a0aec0' }}>
                        <span>Stable</span><span>Moderate</span><span>Elevated</span><span>Escalating</span>
                      </div>
                    </div>
                  </div>

                  <div style={{ fontSize: '11px', color: '#4a5568', marginBottom: '12px', lineHeight: '1.5',
                    padding: '8px 12px', background: '#f8f9fa', borderLeft: `3px solid ${trendColors[escalation.trend] || '#38a169'}`, borderRadius: '0 4px 4px 0',
                  }}>
                    {riskPct >= 60 ? `${country.name} shows significant escalation indicators across multiple data sources. ${escalation.has_active_conflict ? 'Active conflict zones are present. ' : ''}Multiple signals suggest active or imminent instability requiring close monitoring.`
                     : riskPct >= 40 ? `${country.name} is in an elevated risk state. ${escalation.has_active_conflict ? 'Active conflict zones contribute to risk. ' : ''}Several indicators across news, events, and risk profiles warrant close monitoring.`
                     : riskPct >= 20 ? `${country.name} shows moderate risk levels. While some indicators are slightly elevated, the overall situation remains relatively contained across data sources.`
                     : `${country.name} presents a stable risk profile. Current indicators across news sentiment, event data, and risk assessments do not suggest imminent escalation.`}
                    {f.avg_news_sentiment != null && (
                      <span> News sentiment: <strong style={{ fontFamily: 'monospace' }}>{f.avg_news_sentiment > 0 ? '+' : ''}{f.avg_news_sentiment.toFixed(2)}</strong>
                        {f.avg_news_sentiment < -0.3 ? ' (strongly negative)' : f.avg_news_sentiment < -0.1 ? ' (negative)' : f.avg_news_sentiment < 0.1 ? ' (neutral)' : ' (positive)'}.</span>
                    )}
                    {f.avg_goldstein != null && (
                      <span> Event tone: <strong style={{ fontFamily: 'monospace' }}>{f.avg_goldstein.toFixed(1)}</strong>
                        {f.avg_goldstein < -2 ? ' (hostile)' : f.avg_goldstein < 0 ? ' (tense)' : f.avg_goldstein < 2 ? ' (neutral)' : ' (cooperative)'}.</span>
                    )}
                  </div>

                  <div style={{ fontSize: '9px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600', marginBottom: '6px' }}>Risk Factor Breakdown</div>
                  {factors.map(ft => (
                    <div key={ft.key} style={{ marginBottom: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2px' }}>
                        <span style={{ fontSize: '11px', color: '#4a5568', fontWeight: '500' }}>{ft.key}</span>
                        <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '600',
                          color: ft.val > 0.6 ? '#e53e3e' : ft.val > 0.3 ? '#dd6b20' : '#38a169',
                        }}>{(ft.val * 100).toFixed(0)}%</span>
                      </div>
                      <div style={{ height: '4px', borderRadius: '2px', background: '#e2e8f0', overflow: 'hidden' }}>
                        <div style={{
                          height: '100%', borderRadius: '2px', width: `${Math.min(100, ft.val * 100)}%`,
                          background: ft.val > 0.6 ? '#e53e3e' : ft.val > 0.3 ? '#dd6b20' : '#38a169',
                        }} />
                      </div>
                      <div style={{ fontSize: '9px', color: '#a0aec0', marginTop: '1px' }}>{ft.desc}</div>
                    </div>
                  ))}

                  <div style={{ display: 'flex', gap: '12px', marginTop: '8px', padding: '8px 0', borderTop: '1px solid #e2e8f0' }}>
                    <div style={{ textAlign: 'center', flex: 1 }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '14px', fontWeight: '700', color: '#1a202c' }}>{escalation.event_count}</div>
                      <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase' }}>Events Monitored</div>
                    </div>
                    <div style={{ textAlign: 'center', flex: 1 }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '14px', fontWeight: '700', color: '#1a202c' }}>{escalation.news_count || 0}</div>
                      <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase' }}>News Articles</div>
                    </div>
                    <div style={{ textAlign: 'center', flex: 1 }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '14px', fontWeight: '700',
                        color: (f.gdelt_conflict_ratio || 0) > 0.4 ? '#e53e3e' : '#1a202c',
                      }}>{((f.gdelt_conflict_ratio || 0) * 100).toFixed(0)}%</div>
                      <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase' }}>Conflict Events</div>
                    </div>
                    <div style={{ textAlign: 'center', flex: 1 }}>
                      <div style={{ fontFamily: 'monospace', fontSize: '14px', fontWeight: '700',
                        color: escalation.has_active_conflict ? '#e53e3e' : '#38a169',
                      }}>{escalation.has_active_conflict ? 'YES' : 'NO'}</div>
                      <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase' }}>Active Conflict</div>
                    </div>
                  </div>
                </div>
              </div>
            )
          })()}

          {/* Key Indicators KPI strip */}
          <div style={s.kpiRow}>
            <div style={s.kpi}>
              <div style={s.kpiVal}>{latestGdp ? fmtUsd(latestGdp.value) : '-'}</div>
              <div style={s.kpiLbl}>GDP {latestGdp ? `(${latestGdp.year})` : ''}</div>
            </div>
            <div style={s.kpi}>
              <div style={s.kpiVal}>{latestPop ? fmtPop(latestPop.value) : '-'}</div>
              <div style={s.kpiLbl}>Population {latestPop ? `(${latestPop.year})` : ''}</div>
            </div>
            <div style={s.kpi}>
              <div style={{ ...s.kpiVal, color: latestInflation?.value > 5 ? '#e53e3e' : '#1a202c' }}>
                {latestInflation ? `${latestInflation.value.toFixed(1)}%` : '-'}
              </div>
              <div style={s.kpiLbl}>Inflation {latestInflation ? `(${latestInflation.year})` : ''}</div>
            </div>
            <div style={s.kpi}>
              <div style={{ ...s.kpiVal, color: latestUnemp?.value > 10 ? '#e53e3e' : '#1a202c' }}>
                {latestUnemp ? `${latestUnemp.value.toFixed(1)}%` : '-'}
              </div>
              <div style={s.kpiLbl}>Unemployment {latestUnemp ? `(${latestUnemp.year})` : ''}</div>
            </div>
            <div style={s.kpi}>
              <div style={s.kpiVal}>{latestMil ? `${latestMil.value.toFixed(1)}%` : '-'}</div>
              <div style={s.kpiLbl}>Military % GDP {latestMil ? `(${latestMil.year})` : ''}</div>
            </div>
            <div style={s.kpi}>
              <div style={{ ...s.kpiVal, color: latestDebt?.value > 100 ? '#e53e3e' : '#1a202c' }}>
                {latestDebt ? `${latestDebt.value.toFixed(0)}%` : '-'}
              </div>
              <div style={s.kpiLbl}>Debt/GDP {latestDebt ? `(${latestDebt.year})` : ''}</div>
            </div>
          </div>

          {/* Head of State + Cabinet */}
          {leaders.length > 0 && (
            <div style={s.panel}>
              <div style={s.panelHead}><span style={s.panelTitle}>Political Leadership</span></div>
              <div style={{ padding: '0' }}>
                {/* Head of State - prominent */}
                {headOfState && (
                  <div style={{
                    display: 'flex', alignItems: 'center', gap: '12px', padding: '12px 16px',
                    background: '#f8f9fa', borderBottom: '1px solid #e2e8f0', cursor: 'pointer',
                  }}
                    onClick={() => navigate(`/leader/${headOfState.id}`)}
                    onMouseOver={e => e.currentTarget.style.background = '#edf2f7'}
                    onMouseOut={e => e.currentTarget.style.background = '#f8f9fa'}>
                    <div style={{
                      width: '40px', height: '40px', borderRadius: '50%', background: '#2b6cb0',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      color: '#fff', fontWeight: '700', fontSize: '16px', flexShrink: 0,
                    }}>
                      {headOfState.name?.charAt(0)}
                    </div>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: '14px', fontWeight: '700', color: '#1a202c' }}>{headOfState.name}</div>
                      <div style={{ fontSize: '11px', color: '#4a5568' }}>
                        {headOfState.title}
                        {headOfState.party ? ` — ${headOfState.party}` : ''}
                      </div>
                      {headOfState.in_office_since && (
                        <div style={{ fontSize: '9px', color: '#718096', marginTop: '2px' }}>
                          In office since {new Date(headOfState.in_office_since).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })}
                        </div>
                      )}
                    </div>
                    {headOfState.approval_rating != null && (
                      <div style={{ textAlign: 'right', flexShrink: 0 }}>
                        <div style={{ fontFamily: 'monospace', fontSize: '18px', fontWeight: '700', color: headOfState.approval_rating > 50 ? '#38a169' : '#e53e3e' }}>
                          {headOfState.approval_rating}%
                        </div>
                        <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase' }}>Approval</div>
                      </div>
                    )}
                  </div>
                )}

                {/* Cabinet + other categories in grid */}
                {CATEGORY_ORDER.filter(cat => cat !== 'head_of_state' && leadersByCategory[cat]?.length > 0).map(cat => (
                  <div key={cat}>
                    <div style={{ padding: '4px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
                      <span style={{ fontSize: '9px', color: CATEGORY_COLORS[cat]?.fg || '#4a5568', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600' }}>
                        {CATEGORY_LABELS[cat] || cat}
                      </span>
                    </div>
                    <div style={{ display: 'flex', flexWrap: 'wrap' }}>
                      {leadersByCategory[cat].map((l, i) => (
                        <div key={l.id || i} style={{
                          flex: '1 1 200px', padding: '6px 16px', borderBottom: '1px solid #f1f3f5',
                          borderRight: '1px solid #f1f3f5', cursor: 'pointer', transition: 'background 0.1s',
                        }}
                          onClick={() => navigate(`/leader/${l.id}`)}
                          onMouseOver={e => e.currentTarget.style.background = '#f7fafc'}
                          onMouseOut={e => e.currentTarget.style.background = 'transparent'}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                            <div style={{
                              width: '22px', height: '22px', borderRadius: '50%',
                              background: CATEGORY_COLORS[cat]?.bg || '#ebf8ff',
                              color: CATEGORY_COLORS[cat]?.fg || '#2c5282',
                              display: 'flex', alignItems: 'center', justifyContent: 'center',
                              fontSize: '10px', fontWeight: '700', flexShrink: 0,
                            }}>
                              {l.name?.charAt(0)}
                            </div>
                            <div style={{ flex: 1, minWidth: 0 }}>
                              <div style={{ fontSize: '11px', fontWeight: '600', color: '#1a202c', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{l.name}</div>
                              <div style={{ fontSize: '9px', color: '#718096', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{l.title}</div>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Assessment */}
          {profile?.assessment && (
            <div style={s.panel}>
              <div style={s.panelHead}><span style={s.panelTitle}>Intelligence Assessment</span></div>
              <div style={{ padding: '12px 0' }}>
                <div style={s.assessment}>{profile.assessment}</div>
              </div>
            </div>
          )}

          {/* Market chart */}
          {marketChart.length > 0 && (
            <div style={s.panel}>
              <div style={s.panelHead}><span style={s.panelTitle}>Market Index — 90 Days</span></div>
              <div style={{ padding: '12px 16px' }}>
                <ResponsiveContainer width="100%" height={160}>
                  <AreaChart data={marketChart}>
                    <defs>
                      <linearGradient id="mg" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2b6cb0" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#2b6cb0" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="date" tick={tickStyle} interval="preserveStartEnd" />
                    <YAxis tick={tickStyle} domain={['auto', 'auto']} width={60} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Area type="monotone" dataKey="close" stroke="#4299e1" strokeWidth={1.5} fill="url(#mg)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Strategic Relations */}
          {strategic && (
            <div style={s.panel}>
              <div style={s.panelHead}><span style={s.panelTitle}>Strategic Relations</span></div>
              <div style={{ padding: '0' }}>
                {/* Sanctions exposure summary */}
                {strategic.sanctions_exposure?.total > 0 && (
                  <div style={{ padding: '10px 16px', borderBottom: '1px solid #e2e8f0', background: '#fffff0' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                      <span style={{ fontSize: '9px', fontWeight: '700', textTransform: 'uppercase', letterSpacing: '0.5px', color: '#975a16' }}>
                        Sanctions Exposure
                      </span>
                      <span style={{ fontFamily: 'monospace', fontSize: '14px', fontWeight: '700', color: '#c53030' }}>
                        {strategic.sanctions_exposure.total.toLocaleString()}
                      </span>
                      <span style={{ fontSize: '10px', color: '#718096' }}>active entries</span>
                    </div>
                    <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                      {Object.entries(strategic.sanctions_exposure.by_source || {}).map(([src, cnt]) => (
                        <span key={src} style={{
                          fontSize: '9px', padding: '2px 6px', borderRadius: '2px', fontWeight: '600',
                          background: '#fff5f5', color: '#c53030',
                        }}>{src}: {cnt.toLocaleString()}</span>
                      ))}
                    </div>
                    {strategic.sanctions_exposure.top_programs?.length > 0 && (
                      <div style={{ marginTop: '6px', display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                        {strategic.sanctions_exposure.top_programs.slice(0, 5).map(p => (
                          <span key={p.program} style={{
                            fontSize: '8px', padding: '1px 5px', borderRadius: '2px',
                            background: '#ebf8ff', color: '#2c5282', fontWeight: '600',
                          }}>{p.program} ({p.count})</span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Diplomatic alignment */}
                {strategic.diplomatic_relations?.length > 0 && (
                  <div style={{ borderBottom: '1px solid #e2e8f0' }}>
                    <div style={{ padding: '4px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
                      <span style={{ fontSize: '9px', color: '#2c5282', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600' }}>
                        Diplomatic Alignment (UNGA Voting)
                      </span>
                    </div>
                    <div style={{ maxHeight: '180px', overflow: 'auto' }}>
                      {strategic.diplomatic_relations.map((d, i) => (
                        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 16px', borderBottom: '1px solid #f1f3f5', fontSize: '11px' }}>
                          <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer', minWidth: '30px' }}
                            onClick={() => navigate(`/country/${d.partner}`)}>{d.partner}</span>
                          <span style={{ color: '#4a5568', flex: 1 }}>{d.partner_name}</span>
                          <div style={{ width: '60px', height: '4px', borderRadius: '2px', background: '#e2e8f0', overflow: 'hidden' }}>
                            <div style={{
                              height: '100%', borderRadius: '2px',
                              width: `${((d.alignment || 0) * 100)}%`,
                              background: (d.alignment || 0) > 0.7 ? '#38a169' : (d.alignment || 0) > 0.4 ? '#d69e2e' : '#e53e3e',
                            }} />
                          </div>
                          <span style={{ fontFamily: 'monospace', fontSize: '10px', fontWeight: '600', minWidth: '35px', textAlign: 'right',
                            color: (d.alignment || 0) > 0.7 ? '#38a169' : (d.alignment || 0) > 0.4 ? '#d69e2e' : '#e53e3e',
                          }}>{((d.alignment || 0) * 100).toFixed(0)}%</span>
                          {d.year && <span style={{ fontSize: '9px', color: '#a0aec0' }}>{d.year}</span>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Strategic alliances from strategic endpoint */}
                {strategic.alliances?.length > 0 && (
                  <div style={{ borderBottom: '1px solid #e2e8f0' }}>
                    <div style={{ padding: '4px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
                      <span style={{ fontSize: '9px', color: '#2c5282', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600' }}>
                        Military & Security Alliances ({strategic.alliances.length})
                      </span>
                    </div>
                    <div style={{ maxHeight: '180px', overflow: 'auto' }}>
                      {strategic.alliances.map((a, i) => (
                        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 16px', borderBottom: '1px solid #f1f3f5', fontSize: '11px' }}>
                          <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                            onClick={() => navigate(`/country/${a.partner}`)}>{a.partner}</span>
                          <span style={{ color: '#4a5568' }}>{a.partner_name}</span>
                          <span style={{ fontWeight: '600', color: '#2c5282' }}>{a.alliance}</span>
                          <span style={{ fontSize: '8px', fontWeight: '600', padding: '1px 4px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282', textTransform: 'uppercase' }}>
                            {(a.type || '').replace(/_/g, ' ')}
                          </span>
                          {a.article5 && <span style={{ fontSize: '8px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px', background: '#fff5f5', color: '#c53030' }}>ART.5</span>}
                          {a.year_established && <span style={{ marginLeft: 'auto', fontFamily: 'monospace', fontSize: '9px', color: '#a0aec0' }}>{a.year_established}</span>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Trade partners from strategic endpoint */}
                {strategic.trade_partners?.length > 0 && (
                  <div style={{ borderBottom: '1px solid #e2e8f0' }}>
                    <div style={{ padding: '4px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
                      <span style={{ fontSize: '9px', color: '#276749', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600' }}>
                        Top Trade Partners
                      </span>
                    </div>
                    <div style={{ maxHeight: '180px', overflow: 'auto' }}>
                      {strategic.trade_partners.map((t, i) => (
                        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 16px', borderBottom: '1px solid #f1f3f5', fontSize: '11px' }}>
                          <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer', minWidth: '30px' }}
                            onClick={() => navigate(`/country/${t.partner}`)}>{t.partner}</span>
                          <span style={{ color: '#4a5568', flex: 1 }}>{t.partner_name}</span>
                          <span style={{ color: '#38a169', fontSize: '10px' }}>Exp {t.exports ? `$${(t.exports / 1e9).toFixed(1)}B` : '-'}</span>
                          <span style={{ color: '#e53e3e', fontSize: '10px' }}>Imp {t.imports ? `$${(t.imports / 1e9).toFixed(1)}B` : '-'}</span>
                          <span style={{ fontFamily: 'monospace', fontSize: '10px', fontWeight: '600', color: '#1a202c' }}>
                            {t.total_trade ? `$${(t.total_trade / 1e9).toFixed(1)}B` : '-'}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Energy dependencies from strategic endpoint */}
                {strategic.energy_dependencies?.length > 0 && (
                  <div style={{ borderBottom: '1px solid #e2e8f0' }}>
                    <div style={{ padding: '4px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
                      <span style={{ fontSize: '9px', color: '#975a16', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600' }}>
                        Energy Dependencies ({strategic.energy_dependencies.length})
                      </span>
                    </div>
                    <div style={{ maxHeight: '150px', overflow: 'auto' }}>
                      {strategic.energy_dependencies.map((e, i) => (
                        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '4px 16px', borderBottom: '1px solid #f1f3f5', fontSize: '11px' }}>
                          <span style={{ fontSize: '8px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px',
                            background: e.direction === 'import' ? '#fff5f5' : '#f0fff4',
                            color: e.direction === 'import' ? '#c53030' : '#276749',
                            textTransform: 'uppercase' }}>{e.direction}</span>
                          <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                            onClick={() => navigate(`/country/${e.partner}`)}>{e.partner}</span>
                          <span style={{ color: '#4a5568' }}>{e.partner_name}</span>
                          <span style={{ fontWeight: '600', color: '#975a16' }}>{(e.commodity || '').replace(/_/g, ' ')}</span>
                          {e.pct_demand && <span style={{ marginLeft: 'auto', fontFamily: 'monospace', fontSize: '10px', color: '#c53030' }}>{(e.pct_demand * 100).toFixed(0)}% demand</span>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Supply chains from strategic endpoint */}
                {strategic.supply_chains?.length > 0 && (
                  <div>
                    <div style={{ padding: '4px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
                      <span style={{ fontSize: '9px', color: '#6b46c1', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600' }}>
                        Supply Chain Links ({strategic.supply_chains.length})
                      </span>
                    </div>
                    <div style={{ maxHeight: '150px', overflow: 'auto' }}>
                      {strategic.supply_chains.map((sc, i) => (
                        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '4px 16px', borderBottom: '1px solid #f1f3f5', fontSize: '11px' }}>
                          <span style={{ fontSize: '8px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px',
                            background: sc.direction === 'supplies' ? '#f0fff4' : '#fff5f5',
                            color: sc.direction === 'supplies' ? '#276749' : '#c53030',
                            textTransform: 'uppercase' }}>{sc.direction === 'supplies' ? 'exports' : 'imports'}</span>
                          <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                            onClick={() => navigate(`/country/${sc.partner}`)}>{sc.partner}</span>
                          <span style={{ color: '#4a5568' }}>{sc.partner_name}</span>
                          <span style={{ fontWeight: '600', color: '#6b46c1' }}>{sc.product || (sc.sector || '').replace(/_/g, ' ')}</span>
                          {sc.criticality && <span style={{ marginLeft: 'auto', fontFamily: 'monospace', fontSize: '10px',
                            color: sc.criticality > 0.7 ? '#c53030' : sc.criticality > 0.4 ? '#975a16' : '#718096',
                          }}>Crit: {(sc.criticality * 100).toFixed(0)}%</span>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Empty state */}
                {!strategic.alliances?.length && !strategic.diplomatic_relations?.length &&
                 !strategic.trade_partners?.length && !strategic.energy_dependencies?.length &&
                 !strategic.supply_chains?.length && !strategic.sanctions_exposure?.total && (
                  <div style={{ padding: '20px 16px', color: '#a0aec0', fontSize: '11px', textAlign: 'center' }}>
                    No strategic relations data available
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Economic charts — 2 rows of 3 */}
          {(gdpData.length > 0 || inflationData.length > 0) && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', padding: '8px 16px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
              <span style={{ ...s.panelTitle, margin: 0 }}>Economic Indicators</span>
              <span style={{ fontSize: '10px', color: '#718096' }}>{chartYearFrom} — {chartYearTo}</span>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginLeft: 'auto' }}>
                <span style={{ fontSize: '9px', color: '#718096' }}>From</span>
                <input type="range" min={yearRange.min} max={yearRange.max} value={chartYearFrom}
                  onChange={e => { const v = +e.target.value; setChartYearFrom(Math.min(v, chartYearTo)) }}
                  style={{ width: '80px', accentColor: '#2b6cb0' }} />
                <span style={{ fontFamily: 'monospace', fontSize: '10px', color: '#4a5568', minWidth: '30px' }}>{chartYearFrom}</span>
                <span style={{ fontSize: '9px', color: '#718096', marginLeft: '8px' }}>To</span>
                <input type="range" min={yearRange.min} max={yearRange.max} value={chartYearTo}
                  onChange={e => { const v = +e.target.value; setChartYearTo(Math.max(v, chartYearFrom)) }}
                  style={{ width: '80px', accentColor: '#2b6cb0' }} />
                <span style={{ fontFamily: 'monospace', fontSize: '10px', color: '#4a5568', minWidth: '30px' }}>{chartYearTo}</span>
              </div>
            </div>
          )}
          <div style={s.grid3}>
            <div style={{ borderRight: '1px solid #e2e8f0', padding: '8px 16px' }}>
              <div style={{ ...s.panelTitle, marginBottom: '8px' }}>GDP Growth %</div>
              {gdpData.length > 0 ? (
                <ResponsiveContainer width="100%" height={130}>
                  <BarChart data={filterByYear(gdpData)}>
                    <XAxis dataKey="year" tick={tickStyle} />
                    <YAxis tick={tickStyle} width={35} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="value" fill="#2b6cb0" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : <div style={{ color: '#a0aec0', textAlign: 'center', padding: '40px 0', fontSize: '11px' }}>No data</div>}
            </div>
            <div style={{ borderRight: '1px solid #e2e8f0', padding: '8px 16px' }}>
              <div style={{ ...s.panelTitle, marginBottom: '8px' }}>Inflation %</div>
              {inflationData.length > 0 ? (
                <ResponsiveContainer width="100%" height={130}>
                  <LineChart data={filterByYear(inflationData)}>
                    <XAxis dataKey="year" tick={tickStyle} />
                    <YAxis tick={tickStyle} width={35} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Line type="monotone" dataKey="value" stroke="#c05621" strokeWidth={1.5} dot={{ fill: '#c05621', r: 2 }} />
                  </LineChart>
                </ResponsiveContainer>
              ) : <div style={{ color: '#a0aec0', textAlign: 'center', padding: '40px 0', fontSize: '11px' }}>No data</div>}
            </div>
            <div style={{ padding: '8px 16px' }}>
              <div style={{ ...s.panelTitle, marginBottom: '8px' }}>Unemployment %</div>
              {unemploymentData.length > 0 ? (
                <ResponsiveContainer width="100%" height={130}>
                  <BarChart data={filterByYear(unemploymentData)}>
                    <XAxis dataKey="year" tick={tickStyle} />
                    <YAxis tick={tickStyle} width={35} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="value" fill="#6b46c1" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : <div style={{ color: '#a0aec0', textAlign: 'center', padding: '40px 0', fontSize: '11px' }}>No data</div>}
            </div>
          </div>
          <div style={s.grid3}>
            <div style={{ borderRight: '1px solid #e2e8f0', padding: '8px 16px' }}>
              <div style={{ ...s.panelTitle, marginBottom: '8px' }}>Debt to GDP %</div>
              {debtData.length > 0 ? (
                <ResponsiveContainer width="100%" height={130}>
                  <LineChart data={filterByYear(debtData)}>
                    <XAxis dataKey="year" tick={tickStyle} />
                    <YAxis tick={tickStyle} width={35} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Line type="monotone" dataKey="value" stroke="#dd6b20" strokeWidth={1.5} dot={{ fill: '#dd6b20', r: 2 }} />
                  </LineChart>
                </ResponsiveContainer>
              ) : <div style={{ color: '#a0aec0', textAlign: 'center', padding: '40px 0', fontSize: '11px' }}>No data</div>}
            </div>
            <div style={{ borderRight: '1px solid #e2e8f0', padding: '8px 16px' }}>
              <div style={{ ...s.panelTitle, marginBottom: '8px' }}>Military Expenditure % GDP</div>
              {milData.length > 0 ? (
                <ResponsiveContainer width="100%" height={130}>
                  <BarChart data={filterByYear(milData)}>
                    <XAxis dataKey="year" tick={tickStyle} />
                    <YAxis tick={tickStyle} width={35} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="value" fill="#c53030" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : <div style={{ color: '#a0aec0', textAlign: 'center', padding: '40px 0', fontSize: '11px' }}>No data</div>}
            </div>
            <div style={{ padding: '8px 16px' }}>
              <div style={{ ...s.panelTitle, marginBottom: '8px' }}>Population</div>
              {popData.length > 0 ? (
                <ResponsiveContainer width="100%" height={130}>
                  <AreaChart data={filterByYear(popData)}>
                    <defs>
                      <linearGradient id="popGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#38a169" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#38a169" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="year" tick={tickStyle} />
                    <YAxis tick={tickStyle} width={50} tickFormatter={v => fmtPop(v)} />
                    <Tooltip contentStyle={tooltipStyle} formatter={v => fmtPop(v)} />
                    <Area type="monotone" dataKey="value" stroke="#38a169" strokeWidth={1.5} fill="url(#popGrad)" />
                  </AreaChart>
                </ResponsiveContainer>
              ) : <div style={{ color: '#a0aec0', textAlign: 'center', padding: '40px 0', fontSize: '11px' }}>No data</div>}
            </div>
          </div>

          {/* Trade + Events side by side */}
          <div style={s.grid2}>
            <div style={{ borderRight: '1px solid #e2e8f0' }}>
              <div style={{ ...s.panelHead, padding: '6px 16px' }}><span style={s.panelTitle}>Trade Partners ({trade_partners?.length || 0})</span></div>
              {tradeByType.length > 0 && tradeByType[0].value > 0 && (
                <div style={{ display: 'flex', alignItems: 'center', gap: '16px', padding: '8px 16px', borderBottom: '1px solid #f1f3f5' }}>
                  <div style={{ width: '60px', height: '60px' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={tradeByType} dataKey="value" cx="50%" cy="50%" outerRadius={28} innerRadius={15}>
                          <Cell fill="#38a169" />
                          <Cell fill="#e53e3e" />
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div style={{ fontSize: '10px' }}>
                    <div style={{ color: '#38a169' }}>Exports: {fmtUsd(tradeByType[0].value)}</div>
                    <div style={{ color: '#e53e3e' }}>Imports: {fmtUsd(tradeByType[1].value)}</div>
                    <div style={{ color: '#1a202c', fontWeight: '600' }}>Balance: {fmtUsd(tradeByType[0].value - tradeByType[1].value)}</div>
                  </div>
                </div>
              )}
              <div style={{ maxHeight: '250px', overflow: 'auto' }}>
                {trade_partners?.map((t, i) => (
                  <div key={i} style={{ ...s.row, flexDirection: 'column', alignItems: 'stretch', gap: '2px', padding: '6px 16px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <span style={{ ...s.mono, fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                        onClick={() => navigate(`/country/${t.partner}`)}>{t.partner}</span>
                      <span style={{ fontSize: '10px', color: '#4a5568' }}>{t.partner_name}</span>
                      <span style={{ marginLeft: 'auto', ...s.mono, fontSize: '10px', color: '#718096' }}>Total {fmtUsd(t.total)}</span>
                    </div>
                    <div style={{ display: 'flex', gap: '12px', fontSize: '10px' }}>
                      <span style={{ color: '#38a169' }}>Export {fmtUsd(t.exports)}</span>
                      <span style={{ color: '#e53e3e' }}>Import {fmtUsd(t.imports)}</span>
                      {t.export_dep != null && <span style={{ color: '#975a16' }}>Exp Dep: {t.export_dep.toFixed(1)}%</span>}
                      {t.import_dep != null && <span style={{ color: '#d69e2e' }}>Imp Dep: {t.import_dep.toFixed(1)}%</span>}
                    </div>
                  </div>
                ))}
                {(!trade_partners || !trade_partners.length) && <div style={{ padding: '20px 16px', color: '#a0aec0', fontSize: '11px' }}>No trade data</div>}
              </div>

              {/* Energy Dependencies */}
              {energy_dependencies?.length > 0 && (
                <>
                  <div style={{ ...s.panelHead, padding: '6px 16px', borderTop: '1px solid #e2e8f0' }}><span style={s.panelTitle}>Energy Dependencies ({energy_dependencies.length})</span></div>
                  <div style={{ maxHeight: '200px', overflow: 'auto' }}>
                    {energy_dependencies.map((e, i) => (
                      <div key={i} style={{ ...s.row, gap: '8px' }}>
                        <span style={{ fontSize: '8px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px', background: e.direction === 'import' ? '#fff5f5' : '#f0fff4', color: e.direction === 'import' ? '#c53030' : '#276749', textTransform: 'uppercase' }}>{e.direction}</span>
                        <span style={{ ...s.mono, fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                          onClick={() => navigate(`/country/${e.partner}`)}>{e.partner}</span>
                        <span style={{ fontSize: '10px', color: '#4a5568' }}>{e.partner_name}</span>
                        <span style={{ fontSize: '10px', fontWeight: '600', color: '#975a16' }}>{e.commodity?.replace(/_/g, ' ')}</span>
                        {e.pct_demand && <span style={{ marginLeft: 'auto', ...s.mono, fontSize: '10px', color: '#c53030' }}>{(e.pct_demand * 100).toFixed(0)}% of demand</span>}
                      </div>
                    ))}
                  </div>
                </>
              )}

              {/* Supply Chain Dependencies */}
              {supply_chains?.length > 0 && (
                <>
                  <div style={{ ...s.panelHead, padding: '6px 16px', borderTop: '1px solid #e2e8f0' }}><span style={s.panelTitle}>Supply Chain ({supply_chains.length})</span></div>
                  <div style={{ maxHeight: '200px', overflow: 'auto' }}>
                    {supply_chains.map((sc, i) => (
                      <div key={i} style={{ ...s.row, flexDirection: 'column', alignItems: 'stretch', gap: '2px', padding: '6px 16px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <span style={{ fontSize: '8px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px', background: sc.direction === 'supplies' ? '#f0fff4' : '#fff5f5', color: sc.direction === 'supplies' ? '#276749' : '#c53030', textTransform: 'uppercase' }}>{sc.direction === 'supplies' ? 'exports to' : 'imports from'}</span>
                          <span style={{ ...s.mono, fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                            onClick={() => navigate(`/country/${sc.partner}`)}>{sc.partner}</span>
                          <span style={{ fontSize: '10px', color: '#4a5568' }}>{sc.partner_name}</span>
                        </div>
                        <div style={{ display: 'flex', gap: '8px', fontSize: '10px' }}>
                          <span style={{ fontWeight: '600', color: '#6b46c1' }}>{sc.product || sc.sector?.replace(/_/g, ' ')}</span>
                          {sc.global_market_share && <span style={{ color: '#975a16' }}>Market share: {(sc.global_market_share * 100).toFixed(0)}%</span>}
                          {sc.dependency && <span style={{ color: '#c53030' }}>Dependency: {(sc.dependency * 100).toFixed(0)}%</span>}
                          {sc.criticality && <span style={{ color: riskColor(sc.criticality * 100) }}>Criticality: {(sc.criticality * 100).toFixed(0)}%</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}

              {/* Alliances */}
              {alliances?.length > 0 && (
                <>
                  <div style={{ ...s.panelHead, padding: '6px 16px', borderTop: '1px solid #e2e8f0' }}><span style={s.panelTitle}>Alliances & Pacts ({alliances.length})</span></div>
                  <div style={{ maxHeight: '200px', overflow: 'auto' }}>
                    {alliances.map((a, i) => (
                      <div key={i} style={{ ...s.row, gap: '8px' }}>
                        <span style={{ ...s.mono, fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                          onClick={() => navigate(`/country/${a.partner}`)}>{a.partner}</span>
                        <span style={{ fontSize: '10px', color: '#4a5568' }}>{a.partner_name}</span>
                        <span style={{ fontSize: '10px', fontWeight: '600', color: '#2c5282' }}>{a.alliance}</span>
                        <span style={{ fontSize: '8px', fontWeight: '600', padding: '1px 4px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282', textTransform: 'uppercase' }}>{a.type?.replace(/_/g, ' ')}</span>
                        {a.article5 && <span style={{ fontSize: '8px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px', background: '#fff5f5', color: '#c53030' }}>ART.5</span>}
                        {a.year_established && <span style={{ marginLeft: 'auto', ...s.mono, fontSize: '9px', color: '#a0aec0' }}>{a.year_established}</span>}
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
            <div>
              <div style={{ ...s.panelHead, padding: '6px 16px' }}><span style={s.panelTitle}>Recent News ({news?.length || 0})</span></div>
              <div style={{ maxHeight: '300px', overflow: 'auto' }}>
                {news?.slice(0, 20).map((n, i) => {
                  const catColors = {
                    conflict: { bg: '#fff5f5', fg: '#c53030' }, terrorism: { bg: '#fff5f5', fg: '#c53030' },
                    cyber_attack: { bg: '#faf5ff', fg: '#6b46c1' }, diplomatic: { bg: '#ebf8ff', fg: '#2c5282' },
                    cooperation: { bg: '#f0fff4', fg: '#276749' }, economic_crisis: { bg: '#fffff0', fg: '#975a16' },
                    protest: { bg: '#fffff0', fg: '#dd6b20' }, policy: { bg: '#ebf8ff', fg: '#2b6cb0' },
                    election: { bg: '#faf5ff', fg: '#553c9a' },
                  }
                  const cc = catColors[n.event_type] || { bg: '#f7fafc', fg: '#718096' }
                  return (
                    <div key={n.id || i} style={{
                      padding: '6px 16px', borderBottom: '1px solid #f1f3f5',
                      cursor: n.url ? 'pointer' : 'default',
                    }}
                      onClick={() => n.url && window.open(n.url, '_blank')}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '2px' }}>
                        {n.event_type && (
                          <span style={{
                            fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                            textTransform: 'uppercase', background: cc.bg, color: cc.fg, whiteSpace: 'nowrap', flexShrink: 0,
                          }}>{(n.event_type || '').replace(/_/g, ' ')}</span>
                        )}
                        {n.sentiment != null && (
                          <span style={{
                            fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                            background: n.sentiment < -0.2 ? '#fff5f5' : n.sentiment > 0.2 ? '#f0fff4' : '#f7fafc',
                            color: n.sentiment < -0.2 ? '#c53030' : n.sentiment > 0.2 ? '#276749' : '#718096',
                          }}>{n.sentiment > 0 ? '+' : ''}{n.sentiment.toFixed(2)}</span>
                        )}
                        <span style={{ marginLeft: 'auto', fontFamily: 'monospace', fontSize: '9px', color: '#a0aec0', flexShrink: 0 }}>
                          {n.date ? new Date(n.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''}
                        </span>
                      </div>
                      <div style={{ fontSize: '11px', color: '#1a202c', fontWeight: '500', lineHeight: '1.3' }}>{n.title}</div>
                      <div style={{ fontSize: '9px', color: '#a0aec0', marginTop: '1px' }}>{n.source}</div>
                    </div>
                  )
                })}
                {(!news?.length) && <div style={{ padding: '20px 16px', color: '#a0aec0', fontSize: '11px' }}>No recent news</div>}
              </div>
            </div>
          </div>

          {/* Conflicts + Sanctions side by side */}
          <div style={s.grid2}>
            <div style={{ borderRight: '1px solid #e2e8f0' }}>
              <div style={{ ...s.panelHead, padding: '6px 16px' }}><span style={s.panelTitle}>Active Conflicts</span></div>
              <div style={{ maxHeight: '250px', overflow: 'auto' }}>
                {conflict_zones?.map((cz, i) => {
                  const statusColors = {
                    active_combat: { bg: '#fff5f5', fg: '#c53030' },
                    escalating: { bg: '#fffff0', fg: '#975a16' },
                    ceasefire: { bg: '#fffff0', fg: '#d69e2e' },
                    frozen: { bg: '#ebf8ff', fg: '#2c5282' },
                    resolved: { bg: '#f0fff4', fg: '#276749' },
                  }
                  const sc2 = statusColors[cz.status] || { bg: '#ebf8ff', fg: '#2b6cb0' }
                  return (
                    <div key={i} style={{ ...s.row, flexDirection: 'column', alignItems: 'stretch', gap: '4px', padding: '6px 16px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{
                          fontSize: '8px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                          textTransform: 'uppercase', background: sc2.bg, color: sc2.fg, whiteSpace: 'nowrap',
                        }}>{(cz.status || '').replace(/_/g, ' ')}</span>
                        <span style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', flex: 1 }}>{cz.name}</span>
                        {cz.type && <span style={{
                          fontSize: '8px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                          textTransform: 'uppercase', background: '#ebf8ff', color: '#2b6cb0',
                        }}>{cz.type}</span>}
                      </div>
                      <div style={{ display: 'flex', gap: '12px', fontSize: '10px', paddingLeft: '2px' }}>
                        {cz.fatalities != null && <span style={{ color: '#e53e3e' }}>Fatalities: <span style={{ fontFamily: 'monospace' }}>{fmtNum(cz.fatalities)}</span></span>}
                        {cz.displaced != null && <span style={{ color: '#dd6b20' }}>Displaced: <span style={{ fontFamily: 'monospace' }}>{fmtNum(cz.displaced)}</span></span>}
                      </div>
                    </div>
                  )
                })}
                {(!conflict_zones?.length) && <div style={{ padding: '20px 16px', color: '#a0aec0', fontSize: '11px' }}>No active conflicts</div>}
              </div>
            </div>
            <div>
              <div style={{ ...s.panelHead, padding: '6px 16px' }}><span style={s.panelTitle}>Sanctions ({sanctions?.length || 0})</span></div>
              <div style={{ maxHeight: '250px', overflow: 'auto' }}>
                {sanctions?.map((sn, i) => (
                  <div key={i} style={{ ...s.row, flexDirection: 'column', alignItems: 'stretch', gap: '3px', padding: '5px 16px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span style={{
                        fontSize: '8px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                        textTransform: 'uppercase', background: '#fffff0', color: '#975a16', whiteSpace: 'nowrap',
                      }}>{sn.source}</span>
                      {sn.program && <span style={{
                        fontSize: '8px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                        textTransform: 'uppercase', background: '#ebf8ff', color: '#2c5282', whiteSpace: 'nowrap',
                      }}>{sn.program}</span>}
                      <span style={{ marginLeft: 'auto', fontFamily: 'monospace', fontSize: '9px', color: '#a0aec0', whiteSpace: 'nowrap' }}>
                        {sn.date ? new Date(sn.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: '2-digit' }) : ''}
                      </span>
                    </div>
                    <div style={{ fontSize: '10px', color: '#4a5568', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{sn.name}</div>
                    {sn.type && <div style={{ fontSize: '9px', color: '#4a5568' }}>{sn.type}</div>}
                  </div>
                ))}
                {(!sanctions?.length) && <div style={{ padding: '20px 16px', color: '#a0aec0', fontSize: '11px' }}>No sanctions data</div>}
              </div>
            </div>
          </div>

          {/* Policy Landscape */}
          {policyData && (policyData.total_issued > 0 || policyData.total_affected_by > 0) && (
            <div style={s.panel}>
              <div style={s.panelHead}>
                <span style={s.panelTitle}>Policy Landscape</span>
                <span style={{ fontSize: '10px', color: '#718096' }}>
                  {policyData.total_issued} issued / {policyData.total_affected_by} affected by
                </span>
              </div>
              <div style={{ padding: '0' }}>
                {/* Policy type breakdown */}
                {Object.keys(policyData.type_breakdown || {}).length > 0 && (
                  <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap', padding: '8px 16px', borderBottom: '1px solid #f1f3f5' }}>
                    {Object.entries(policyData.type_breakdown).map(([type, count]) => {
                      const typeColors = {
                        trade_agreement: '#2b6cb0', legislation: '#6b46c1', regulation: '#975a16',
                        sanction: '#c53030', diplomatic: '#2c5282', treaty: '#276749',
                        executive_order: '#dd6b20', defense: '#c53030',
                      }
                      return (
                        <span key={type} style={{
                          fontSize: '9px', padding: '2px 6px', borderRadius: '2px', fontWeight: '600',
                          background: `${typeColors[type] || '#718096'}12`,
                          color: typeColors[type] || '#718096',
                          border: `1px solid ${typeColors[type] || '#718096'}30`,
                        }}>
                          {type.replace(/_/g, ' ')} ({count})
                        </span>
                      )
                    })}
                  </div>
                )}

                {/* Sector exposure */}
                {Object.keys(policyData.sector_breakdown || {}).length > 0 && (
                  <div style={{ padding: '6px 16px', borderBottom: '1px solid #f1f3f5' }}>
                    <div style={{ fontSize: '9px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600', marginBottom: '4px' }}>
                      Sector Exposure
                    </div>
                    <div style={{ display: 'flex', gap: '0' }}>
                      {Object.entries(policyData.sector_breakdown).map(([sector, count]) => {
                        const total = Object.values(policyData.sector_breakdown).reduce((s, v) => s + v, 0)
                        const pct = (count / total * 100).toFixed(0)
                        const sectorColors = {
                          trade: '#2b6cb0', technology: '#6b46c1', energy: '#d69e2e',
                          defense: '#c53030', finance: '#276749', environment: '#38a169',
                          healthcare: '#dd6b20', agriculture: '#975a16',
                        }
                        return (
                          <div key={sector} style={{
                            height: '16px', flex: `${pct} 0 0`,
                            background: sectorColors[sector] || '#718096',
                            opacity: 0.7, position: 'relative',
                          }} title={`${sector}: ${count} (${pct}%)`} />
                        )
                      })}
                    </div>
                    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginTop: '4px' }}>
                      {Object.entries(policyData.sector_breakdown).slice(0, 6).map(([sector, count]) => (
                        <span key={sector} style={{ fontSize: '9px', color: '#4a5568' }}>
                          {sector} ({count})
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Monthly timeline mini-chart */}
                {policyData.monthly_timeline?.length > 1 && (
                  <div style={{ padding: '6px 16px', borderBottom: '1px solid #f1f3f5' }}>
                    <div style={{ fontSize: '9px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600', marginBottom: '4px' }}>
                      Policy Activity Timeline
                    </div>
                    <ResponsiveContainer width="100%" height={80}>
                      <BarChart data={policyData.monthly_timeline}>
                        <XAxis dataKey="month" tick={tickStyle} interval="preserveStartEnd" />
                        <YAxis tick={tickStyle} width={25} />
                        <Tooltip contentStyle={tooltipStyle} />
                        <Bar dataKey="count" fill="#2b6cb0" radius={[2, 2, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {/* Recent issued policies */}
                <div style={{ maxHeight: '200px', overflow: 'auto' }}>
                  {policyData.issued_policies?.slice(0, 10).map((p, i) => {
                    const typeColors = {
                      trade_agreement: { bg: '#ebf8ff', fg: '#2b6cb0' },
                      legislation: { bg: '#faf5ff', fg: '#6b46c1' },
                      regulation: { bg: '#fffff0', fg: '#975a16' },
                      sanction: { bg: '#fff5f5', fg: '#c53030' },
                      diplomatic: { bg: '#ebf8ff', fg: '#2c5282' },
                      treaty: { bg: '#f0fff4', fg: '#276749' },
                      defense: { bg: '#fff5f5', fg: '#c53030' },
                    }
                    const tc = typeColors[p.type] || { bg: '#f7fafc', fg: '#718096' }
                    return (
                      <div key={p.id || i} style={{
                        padding: '6px 16px', borderBottom: '1px solid #f1f3f5',
                        cursor: p.url ? 'pointer' : 'default',
                      }}
                        onClick={() => p.url && window.open(p.url, '_blank')}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '2px' }}>
                          <span style={{
                            fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                            textTransform: 'uppercase', background: tc.bg, color: tc.fg,
                          }}>{(p.type || '').replace(/_/g, ' ')}</span>
                          {p.status && <span style={{
                            fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                            textTransform: 'uppercase',
                            background: p.status === 'enacted' ? '#f0fff4' : p.status === 'proposed' ? '#ebf8ff' : '#f7fafc',
                            color: p.status === 'enacted' ? '#276749' : p.status === 'proposed' ? '#2c5282' : '#718096',
                          }}>{p.status}</span>}
                          {p.body && <span style={{ fontSize: '9px', color: '#718096' }}>{p.body}</span>}
                          <span style={{ marginLeft: 'auto', fontSize: '9px', color: '#a0aec0', fontFamily: 'monospace' }}>
                            {p.date ? new Date(p.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''}
                          </span>
                        </div>
                        <div style={{ fontSize: '11px', color: '#1a202c', fontWeight: '500', lineHeight: '1.3' }}>
                          {p.title}
                        </div>
                        {p.sectors?.length > 0 && (
                          <div style={{ display: 'flex', gap: '3px', marginTop: '2px' }}>
                            {(Array.isArray(p.sectors) ? p.sectors : []).map((sec, j) => (
                              <span key={j} style={{ fontSize: '7px', padding: '0 3px', borderRadius: '2px', background: '#f1f3f5', color: '#4a5568' }}>
                                {sec}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>

                {/* Affected by external policies */}
                {policyData.affected_by_policies?.length > 0 && (
                  <>
                    <div style={{ ...s.panelHead, padding: '6px 16px', borderTop: '1px solid #e2e8f0' }}>
                      <span style={s.panelTitle}>Affected by External Policies ({policyData.total_affected_by})</span>
                    </div>
                    <div style={{ maxHeight: '150px', overflow: 'auto' }}>
                      {policyData.affected_by_policies.slice(0, 8).map((p, i) => (
                        <div key={p.id || i} style={{
                          padding: '5px 16px', borderBottom: '1px solid #f1f3f5',
                          cursor: p.url ? 'pointer' : 'default',
                        }}
                          onClick={() => p.url && window.open(p.url, '_blank')}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                            <span style={{
                              fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                              textTransform: 'uppercase', background: '#fffff0', color: '#975a16',
                            }}>{(p.type || '').replace(/_/g, ' ')}</span>
                            <span style={{ fontSize: '9px', fontWeight: '600', color: '#2c5282', cursor: 'pointer' }}
                              onClick={e => { e.stopPropagation(); navigate(`/country/${p.issuer}`) }}>
                              {p.issuer_name || p.issuer}
                            </span>
                            <span style={{ marginLeft: 'auto', fontSize: '9px', color: '#a0aec0', fontFamily: 'monospace' }}>
                              {p.date ? new Date(p.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''}
                            </span>
                          </div>
                          <div style={{ fontSize: '10px', color: '#4a5568', marginTop: '1px' }}>{p.title}</div>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            </div>
          )}

          {/* News Feed */}
          <div style={s.panel}>
            <div style={s.panelHead}><span style={s.panelTitle}>News Feed ({news?.length || 0})</span></div>
            <div style={{ maxHeight: '300px', overflow: 'auto' }}>
              {news?.map((n, i) => {
                const evtColors = {
                  conflict: { bg: '#fff5f5', fg: '#c53030' },
                  cooperation: { bg: '#f0fff4', fg: '#276749' },
                  economic: { bg: '#fffff0', fg: '#975a16' },
                  cyber: { bg: '#faf5ff', fg: '#6b46c1' },
                  diplomatic: { bg: '#ebf8ff', fg: '#2c5282' },
                }
                const ec = evtColors[n.event_type] || { bg: '#ebf8ff', fg: '#2b6cb0' }
                const sentColors = { positive: '#38a169', negative: '#e53e3e', neutral: '#d69e2e', mixed: '#805ad5' }
                return (
                  <div key={n.id || i} style={{
                    display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 16px',
                    borderBottom: '1px solid #f1f3f5', cursor: 'pointer', transition: 'background 0.1s',
                  }}
                    onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                    onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                    onClick={() => n.url && window.open(n.url, '_blank')}>
                    <span style={{
                      width: '5px', height: '5px', borderRadius: '50%', flexShrink: 0,
                      background: sentColors[n.sentiment] || '#4a5568',
                    }} />
                    {n.event_type && <span style={{
                      fontSize: '8px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                      textTransform: 'uppercase', letterSpacing: '0.3px', whiteSpace: 'nowrap',
                      background: ec.bg, color: ec.fg,
                    }}>{n.event_type}</span>}
                    <span style={{
                      fontSize: '11px', color: '#4a5568', flex: 1,
                      overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                    }} title={n.title}>{n.title}</span>
                    <span style={{ fontSize: '9px', color: '#4a5568', whiteSpace: 'nowrap' }}>{n.source}</span>
                    <span style={{ fontSize: '9px', color: '#a0aec0', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                      {n.date ? new Date(n.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''}
                    </span>
                  </div>
                )
              })}
              {(!news?.length) && <div style={{ padding: '20px 16px', color: '#a0aec0', fontSize: '11px' }}>No recent news</div>}
            </div>
          </div>
        </div>

        {/* Right sidebar */}
        <div style={s.sidebar}>
          {/* Relationships */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}><span style={s.panelTitle}>Relationships</span></div>
            <div style={{ maxHeight: '200px', overflow: 'auto' }}>
              {relationships?.map((r, i) => (
                <div key={i} style={{ ...s.row, padding: '4px 12px', cursor: 'pointer' }}
                  onClick={() => navigate(`/country/${r.partner}`)}>
                  <span style={{ ...s.mono, fontWeight: '700', color: '#1a202c', minWidth: '30px' }}>{r.partner}</span>
                  <span style={{
                    fontSize: '8px', padding: '1px 5px', borderRadius: '2px',
                    background: r.type === 'allied' ? '#f0fff4' : r.type === 'adversarial' ? '#fff5f5' : '#ebf8ff',
                    color: r.type === 'allied' ? '#276749' : r.type === 'adversarial' ? '#c53030' : '#2c5282',
                    fontWeight: '600', textTransform: 'uppercase',
                  }}>
                    {r.type}
                  </span>
                  <span style={{ ...s.mono, marginLeft: 'auto', fontSize: '10px', color: '#4a5568' }}>{r.net_score?.toFixed(1)}</span>
                </div>
              ))}
              {(!relationships?.length) && <div style={{ padding: '16px 12px', color: '#a0aec0', fontSize: '11px' }}>No data</div>}
            </div>
          </div>

          {/* Evolving Narratives */}
          {countryNarratives.length > 0 && (
            <div style={s.sidePanel}>
              <div style={s.sidePanelHead}><span style={s.panelTitle}>Evolving Narratives ({countryNarratives.length})</span></div>
              <div style={{ maxHeight: '280px', overflow: 'auto' }}>
                {countryNarratives.slice(0, 8).map((n, i) => {
                  const statusIcons = { growing: '\u25B2', declining: '\u25BC', stable: '\u25CF', new: '\u2605' }
                  const statusColors = { growing: '#e53e3e', declining: '#2c5282', stable: '#718096', new: '#d69e2e' }
                  return (
                    <div key={n.cluster_id || i} style={{
                      padding: '6px 12px', borderBottom: '1px solid #f1f3f5',
                      borderLeft: `2px solid ${statusColors[n.status] || '#718096'}`,
                      cursor: 'pointer', transition: 'background 0.1s',
                    }}
                      onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                      onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                      onClick={() => navigate(`/explore?tab=situations&q=${encodeURIComponent(n.narrative)}`)}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '2px' }}>
                        <span style={{ fontSize: '10px', color: statusColors[n.status] || '#718096' }}>
                          {statusIcons[n.status] || '\u25CF'}
                        </span>
                        <span style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', flex: 1,
                          overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                        }}>{n.narrative}</span>
                        <span style={{ fontSize: '9px', color: '#a0aec0', flexShrink: 0 }}>&rsaquo;</span>
                      </div>
                      <div style={{ display: 'flex', gap: '6px', fontSize: '9px', color: '#718096' }}>
                        <span>{n.article_count} articles</span>
                        {n.article_count_change !== 0 && (
                          <span style={{ color: n.article_count_change > 0 ? '#e53e3e' : '#2c5282' }}>
                            ({n.article_count_change > 0 ? '+' : ''}{n.article_count_change})
                          </span>
                        )}
                        {n.sentiment != null && (
                          <span style={{ color: n.sentiment < -0.1 ? '#e53e3e' : n.sentiment > 0.1 ? '#38a169' : '#718096' }}>
                            {n.sentiment > 0 ? '+' : ''}{n.sentiment.toFixed(2)} tone
                          </span>
                        )}
                      </div>
                      {n.category && (
                        <span style={{
                          fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                          textTransform: 'uppercase', background: '#ebf8ff', color: '#2c5282', marginTop: '2px', display: 'inline-block',
                        }}>{n.category}</span>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* APT Groups */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}><span style={s.panelTitle}>APT Groups ({cyber_attributions?.length || 0})</span></div>
            <div style={{ maxHeight: '280px', overflow: 'auto' }}>
              {cyber_attributions?.map((apt, i) => {
                const motColors = {
                  state_sponsored: { bg: '#fff5f5', fg: '#c53030' },
                  ransomware: { bg: '#fffff0', fg: '#975a16' },
                  hacktivist: { bg: '#fffff0', fg: '#d69e2e' },
                  criminal: { bg: '#faf5ff', fg: '#6b46c1' },
                }
                const mc = motColors[apt.motivation] || { bg: '#ebf8ff', fg: '#2c5282' }
                return (
                  <div key={apt.id || i} style={{
                    padding: '6px 12px', borderBottom: '1px solid #f1f3f5',
                    cursor: 'pointer', transition: 'background 0.1s',
                  }}
                    onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                    onMouseOut={e => e.currentTarget.style.background = 'transparent'}
                    onClick={() => navigate('/cyber')}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '3px' }}>
                      <span style={{
                        width: '5px', height: '5px', borderRadius: '50%',
                        background: apt.active ? '#48bb78' : '#4a5568', flexShrink: 0,
                      }} />
                      <span style={{ fontSize: '11px', color: '#1a202c', fontWeight: '700' }}>{apt.actor}</span>
                      <span style={{
                        fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '600',
                        textTransform: 'uppercase', background: mc.bg, color: mc.fg,
                      }}>{(apt.motivation || '').replace(/_/g, ' ')}</span>
                    </div>
                    <div style={{ display: 'flex', gap: '8px', fontSize: '9px', color: '#4a5568', paddingLeft: '11px' }}>
                      {apt.ttps && <span>TTPs: <span style={{ fontFamily: 'monospace', color: '#2b6cb0' }}>{Array.isArray(apt.ttps) ? apt.ttps.length : 0}</span></span>}
                      {apt.malware?.length > 0 && <span style={{ color: '#718096', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1 }}>
                        {apt.malware.join(', ')}
                      </span>}
                    </div>
                    {apt.sectors?.length > 0 && (
                      <div style={{ fontSize: '9px', color: '#4a5568', paddingLeft: '11px', marginTop: '2px' }}>
                        Targets: {apt.sectors.join(', ')}
                      </div>
                    )}
                  </div>
                )
              })}
              {(!cyber_attributions?.length) && <div style={{ padding: '16px 12px', color: '#a0aec0', fontSize: '11px' }}>No attributed APT groups</div>}
            </div>
          </div>

          {/* Political Events */}
          {political_events?.length > 0 && (
            <div style={s.sidePanel}>
              <div style={s.sidePanelHead}><span style={s.panelTitle}>Political Events ({political_events.length})</span></div>
              <div style={{ maxHeight: '220px', overflow: 'auto' }}>
                {political_events.map((ev, i) => {
                  const sevColor = (ev.severity || 0) > 0.7 ? '#c53030' : (ev.severity || 0) > 0.4 ? '#975a16' : '#2c5282'
                  return (
                    <div key={ev.id || i} style={{ padding: '6px 12px', borderBottom: '1px solid #f1f3f5', borderLeft: `2px solid ${sevColor}` }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '2px' }}>
                        <span style={{ fontSize: '8px', padding: '1px 5px', borderRadius: '2px', fontWeight: '600', textTransform: 'uppercase', background: '#faf5ff', color: '#6b46c1' }}>{ev.event_type}</span>
                        <span style={{ marginLeft: 'auto', fontFamily: 'monospace', fontSize: '9px', color: '#a0aec0' }}>{ev.event_date ? new Date(ev.event_date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''}</span>
                      </div>
                      <div style={{ fontSize: '11px', color: '#1a202c', fontWeight: '500' }}>{ev.title}</div>
                      {ev.description && <div style={{ fontSize: '9px', color: '#718096', marginTop: '1px', lineHeight: '1.3' }}>{ev.description}</div>}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Elections */}
          {elections?.length > 0 && (
            <div style={s.sidePanel}>
              <div style={s.sidePanelHead}><span style={s.panelTitle}>Elections ({elections.length})</span></div>
              <div style={{ maxHeight: '200px', overflow: 'auto' }}>
                {elections.map((el, i) => {
                  const st = (el.status || '').toLowerCase()
                  const statusC = st === 'upcoming' || st === 'scheduled' ? '#2c5282' : st === 'completed' ? '#276749' : '#975a16'
                  return (
                    <div key={el.id || i} style={{ padding: '6px 12px', borderBottom: '1px solid #f1f3f5' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        {el.election_type && <span style={{ fontSize: '8px', padding: '1px 5px', borderRadius: '2px', fontWeight: '600', textTransform: 'uppercase', background: '#ebf8ff', color: '#2c5282' }}>{el.election_type}</span>}
                        <span style={{ fontSize: '8px', padding: '1px 5px', borderRadius: '2px', fontWeight: '600', textTransform: 'uppercase', color: statusC, background: st === 'upcoming' || st === 'scheduled' ? '#ebf8ff' : '#f0fff4' }}>{el.status}</span>
                        <span style={{ marginLeft: 'auto', fontFamily: 'monospace', fontSize: '9px', color: '#4a5568' }}>{el.election_date ? new Date(el.election_date).toLocaleDateString('en-US', { year: 'numeric', month: 'short' }) : ''}</span>
                      </div>
                      {el.winner_name && <div style={{ fontSize: '11px', color: '#1a202c', fontWeight: '500', marginTop: '2px' }}>{el.winner_name}{el.winner_party ? ` (${el.winner_party})` : ''}</div>}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Cyber threats */}
          <div style={s.sidePanel}>
            <div style={s.sidePanelHead}><span style={s.panelTitle}>Cyber Threats</span></div>
            <div style={{ maxHeight: '200px', overflow: 'auto' }}>
              {cyber_threats?.map(t => (
                <div key={t.id} style={{ ...s.row, padding: '3px 12px', gap: '6px' }}>
                  <span style={{
                    fontSize: '8px', padding: '1px 4px', borderRadius: '2px',
                    background: '#faf5ff', color: '#6b46c1', fontWeight: '600', textTransform: 'uppercase',
                  }}>
                    {t.type}
                  </span>
                  <span style={{ flex: 1, color: '#4a5568', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: '10px' }}>
                    {t.name}
                  </span>
                </div>
              ))}
              {(!cyber_threats?.length) && <div style={{ padding: '16px 12px', color: '#a0aec0', fontSize: '11px' }}>No attributed threats</div>}
            </div>
          </div>

          {/* Trending Topics */}
          {trendingTopics.length > 0 && (
            <div style={s.sidePanel}>
              <div style={s.sidePanelHead}><span style={s.panelTitle}>Trending Topics ({trendingTopics.length})</span></div>
              <div style={{ maxHeight: '220px', overflow: 'auto' }}>
                {trendingTopics.map((t, i) => {
                  const momColors = { surging: '#c53030', rising: '#dd6b20', stable: '#718096', declining: '#2c5282' }
                  return (
                    <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 12px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                      onClick={() => navigate(`/explore?q=${encodeURIComponent(t.term)}`)}>
                      <span style={{ fontSize: '11px', fontWeight: '600', color: '#1a202c', flex: 1 }}>{t.term}</span>
                      <span style={{
                        fontSize: '8px', padding: '1px 5px', borderRadius: '8px', fontWeight: '600',
                        background: `${momColors[t.momentum_label] || '#718096'}15`,
                        color: momColors[t.momentum_label] || '#718096',
                      }}>{t.momentum_label}</span>
                      <span style={{ fontSize: '9px', color: '#a0aec0', fontFamily: 'monospace' }}>{t.article_count}</span>
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Analysis Quick Link */}
          <div style={s.sidePanel}>
            <div style={{ padding: '8px 12px' }}>
              <div style={{ fontSize: '10px', color: '#2b6cb0', cursor: 'pointer', padding: '4px 0' }}
                onClick={() => navigate('/analysis')}>
                View Full Analysis Dashboard →
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
