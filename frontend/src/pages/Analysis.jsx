import React, { useState, useEffect, useMemo, useCallback } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer,
  PieChart, Pie, Cell, ScatterChart, Scatter, ZAxis, CartesianGrid,
  AreaChart, Area, LineChart, Line, Legend,
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
} from 'recharts'
import { riskColor, fmtNum, fmtUsd, fmtPct } from '../utils'

const COMPARE_COLORS = ['#2c5282', '#c53030', '#38a169', '#6b46c1', '#dd6b20', '#2c7a7b']

const REGIONS = {
  'Middle East & N. Africa': ['IRN','IRQ','ISR','PSE','SYR','YEM','LBY','EGY','SAU','ARE','QAT','KWT','BHR','OMN','JOR','LBN','TUN','DZA','MAR'],
  'Sub-Saharan Africa': ['NGA','SDN','SSD','COD','ETH','SOM','KEN','TZA','UGA','RWA','BDI','MOZ','ZWE','ZMB','AGO','GHA','SEN','CIV','MLI','BFA','NER','TCD','CMR','CAF','ERI','MWI','MDG','BWA','NAM','GAB','COG','GNQ','GMB','GNB','SLE','LBR','TGO','BEN','MRT','DJI','SWZ','LSO'],
  'Europe': ['UKR','RUS','GBR','DEU','FRA','ITA','ESP','POL','ROU','NLD','BEL','GRC','CZE','PRT','HUN','SWE','AUT','CHE','BGR','NOR','DNK','FIN','SVK','IRL','HRV','LTU','SVN','LVA','EST','CYP','LUX','MLT','ISL','MDA','BIH','SRB','ALB','MKD','MNE','XKX','BLR','GEO','ARM','AZE'],
  'East & SE Asia': ['CHN','JPN','KOR','PRK','TWN','MNG','PHL','VNM','THA','MMR','KHM','LAO','MYS','SGP','IDN','BRN','TLS'],
  'South & Central Asia': ['IND','PAK','BGD','LKA','NPL','AFG','KGZ','TJK','TKM','UZB','KAZ'],
  'Americas': ['USA','CAN','MEX','BRA','ARG','COL','VEN','CHL','PER','ECU','BOL','PRY','URY','GUY','SUR','CRI','PAN','GTM','HND','SLV','NIC','CUB','HTI','DOM','JAM','TTO'],
  'Oceania': ['AUS','NZL','PNG','FJI'],
}

const INDICATORS = [
  { code: 'NY.GDP.MKTP.KD.ZG', name: 'GDP Growth (%)', fmt: fmtPct },
  { code: 'FP.CPI.TOTL.ZG', name: 'Inflation (%)', fmt: fmtPct },
  { code: 'SL.UEM.TOTL.ZS', name: 'Unemployment (%)', fmt: fmtPct },
  { code: 'MS.MIL.XPND.GD.ZS', name: 'Military Spending (% GDP)', fmt: fmtPct },
  { code: 'GC.DOD.TOTL.GD.ZS', name: 'Govt Debt (% GDP)', fmt: fmtPct },
  { code: 'BN.CAB.XOKA.GD.ZS', name: 'Current Account (% GDP)', fmt: fmtPct },
  { code: 'NY.GDP.MKTP.CD', name: 'GDP (USD)', fmt: fmtUsd },
  { code: 'SP.POP.TOTL', name: 'Population', fmt: fmtNum },
]

const TABS = ['OVERVIEW', 'INTELLIGENCE', 'COMPARE', 'SECURITY', 'FORECASTING', 'POLICY']

const tooltipStyle = { background: '#fff', border: '1px solid #e2e8f0', fontSize: '10px', borderRadius: '4px' }
const PIE_COLORS = ['#c53030', '#dd6b20', '#d69e2e', '#38a169', '#2c5282', '#6b46c1', '#975a16', '#2c7a7b']

function CountryPicker({ countries, selected, onChange, max = 4, colors = COMPARE_COLORS }) {
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState(false)
  const filtered = countries.filter(c => c.name.toLowerCase().includes(search.toLowerCase()) || c.code.toLowerCase().includes(search.toLowerCase()))
  return (
    <div style={{ position: 'relative' }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginBottom: '4px' }}>
        {selected.map((code, i) => {
          const c = countries.find(x => x.code === code)
          return (
            <span key={code} style={{ fontSize: '10px', padding: '2px 8px', borderRadius: '10px', background: colors[i % colors.length], color: '#fff', fontWeight: '600', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '4px' }}
              onClick={() => onChange(selected.filter(x => x !== code))}>
              {c?.name || code} <span style={{ fontSize: '8px' }}>x</span>
            </span>
          )
        })}
      </div>
      <input value={search} onChange={e => { setSearch(e.target.value); setOpen(true) }}
        onFocus={() => setOpen(true)}
        placeholder={selected.length >= max ? `Max ${max} selected` : 'Search countries...'}
        disabled={selected.length >= max}
        style={{ width: '240px', padding: '4px 8px', fontSize: '11px', border: '1px solid #e2e8f0', borderRadius: '3px', outline: 'none' }} />
      {open && search.length > 0 && (
        <div style={{ position: 'absolute', top: '100%', left: 0, width: '240px', maxHeight: '200px', overflow: 'auto', background: '#fff', border: '1px solid #e2e8f0', borderRadius: '3px', zIndex: 100, boxShadow: '0 2px 8px rgba(0,0,0,0.1)' }}>
          {filtered.slice(0, 20).map(c => (
            <div key={c.code}
              style={{ padding: '4px 8px', fontSize: '11px', cursor: 'pointer', background: selected.includes(c.code) ? '#ebf8ff' : '#fff', display: 'flex', justifyContent: 'space-between' }}
              onMouseDown={e => { e.preventDefault(); if (selected.includes(c.code)) { onChange(selected.filter(x => x !== c.code)) } else if (selected.length < max) { onChange([...selected, c.code]); setSearch(''); setOpen(false) } }}>
              <span>{c.name}</span>
              <span style={{ fontFamily: 'monospace', color: '#a0aec0', fontSize: '9px' }}>{c.code}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function AnalysisPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const initialTab = (() => { const t = searchParams.get('tab'); return TABS.findIndex(x => x.toLowerCase().replace(/[^a-z]/g, '') === (t || '').toLowerCase().replace(/[^a-z]/g, '')) })()
  const [tab, setTab] = useState(initialTab >= 0 ? initialTab : 0)

  // Shared data
  const [allCountries, setAllCountries] = useState([])
  const [heatmap, setHeatmap] = useState([])
  const [conflicts, setConflicts] = useState([])
  const [compoundRisks, setCompoundRisks] = useState([])
  const [cyberStats, setCyberStats] = useState(null)
  const [cyberActors, setCyberActors] = useState([])
  const [situations, setSituations] = useState([])
  const [timeline, setTimeline] = useState([])
  const [dashboard, setDashboard] = useState(null)
  const [narratives, setNarratives] = useState([])
  const [entityStats, setEntityStats] = useState(null)
  const [loading, setLoading] = useState(true)

  // Overview state
  const [riskSort, setRiskSort] = useState('overall_risk')
  const [regionFilter, setRegionFilter] = useState('all')
  const [conflictSort, setConflictSort] = useState('fatalities')

  // Compare state
  const [compareCountries, setCompareCountries] = useState([])
  const [compareData, setCompareData] = useState(null)
  const [compareLoading, setCompareLoading] = useState(false)

  // Economic state
  const [econIndicator, setEconIndicator] = useState('NY.GDP.MKTP.KD.ZG')
  const [econRegion, setEconRegion] = useState('all')
  const [econCountries, setEconCountries] = useState([])
  const [econData, setEconData] = useState(null)
  const [econLoading, setEconLoading] = useState(false)

  // Forecasting state
  const [fcRegion, setFcRegion] = useState('')
  const [fcTrend, setFcTrend] = useState('')
  const [fcDays, setFcDays] = useState(30)
  const [fcConflictOnly, setFcConflictOnly] = useState(false)
  const [fcSort, setFcSort] = useState('risk_score')
  const [fcSelected, setFcSelected] = useState(null)
  const [fcData, setFcData] = useState(null)
  const [fcLoading, setFcLoading] = useState(false)
  const [pressureData, setPressureData] = useState(null)
  const [countryPressure, setCountryPressure] = useState(null)
  const [fcEscalation, setFcEscalation] = useState(null)
  const [fcEconStress, setFcEconStress] = useState(null)
  const [fcCountrySearch, setFcCountrySearch] = useState('')

  // ML Intelligence state
  const [mlCorrs, setMlCorrs] = useState(null)
  const [mlNarratives, setMlNarratives] = useState(null)
  const [mlCountry, setMlCountry] = useState(searchParams.get('country') || '')
  const [mlTypeFilter, setMlTypeFilter] = useState(searchParams.get('type') || '')
  const [mlExpanded, setMlExpanded] = useState(null)
  const [mlLoading, setMlLoading] = useState(false)
  const [mlAnomalies, setMlAnomalies] = useState(null)
  const [mlMomentum, setMlMomentum] = useState(null)
  const [mlCrossDomain, setMlCrossDomain] = useState(null)
  const [mlEntityRels, setMlEntityRels] = useState(null)
  const [bilateralTensions, setBilateralTensions] = useState(null)
  const [threatLandscape, setThreatLandscape] = useState(null)
  const [attackCampaigns, setAttackCampaigns] = useState(null)
  const [cyberRisk, setCyberRiskData] = useState(null)
  const [sanctionsImpact, setSanctionsImpact] = useState(null)
  const [kevVulns, setKevVulns] = useState(null)
  const [mlGeoNetwork, setMlGeoNetwork] = useState(null)
  const [commodityPrices, setCommodityPrices] = useState(null)

  // Policy state
  const [policyData, setPolicyData] = useState(null)
  const [policyLoading, setPolicyLoading] = useState(false)
  const [policyCountry, setPolicyCountry] = useState('')

  useEffect(() => {
    Promise.all([
      fetch('/api/countries').then(r => r.json()).catch(() => []),
      fetch('/api/heatmap').then(r => r.json()).catch(() => []),
      fetch('/api/conflicts').then(r => r.json()).catch(() => []),
      fetch('/api/compound-risks').then(r => r.json()).catch(() => []),
      fetch('/api/cyber/stats').then(r => r.json()).catch(() => null),
      fetch('/api/cyber/actors').then(r => r.json()).catch(() => []),
      fetch('/api/explore/situations').then(r => r.json()).catch(() => []),
      fetch('/api/timeline?days=14').then(r => r.json()).catch(() => []),
      fetch('/api/dashboard').then(r => r.json()).catch(() => null),
      fetch('/api/analysis/commodity-prices?days=30').then(r => r.json()).catch(() => ({})),
    ]).then(([countries, hm, cf, cr, cs, ca, sit, tl, db, comPrices]) => {
      setAllCountries(Array.isArray(countries) ? countries : [])
      setHeatmap(Array.isArray(hm) ? hm : [])
      setConflicts(Array.isArray(cf) ? cf : [])
      setCompoundRisks(Array.isArray(cr) ? cr : [])
      setCyberStats(cs)
      setCyberActors(Array.isArray(ca) ? ca : [])
      setSituations(Array.isArray(sit) ? sit : [])
      setTimeline(Array.isArray(tl) ? tl : [])
      setDashboard(db)
      setCommodityPrices(comPrices && typeof comPrices === 'object' ? comPrices : {})
      setLoading(false)
      if (initialTab === 1) loadIntelData()
    })
  }, [])

  const loadIntelData = useCallback(() => {
    setMlLoading(true)
    Promise.all([
      fetch('/api/correlations?limit=500').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/narratives?limit=200').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/anomalies').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/sentiment-momentum').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/cross-domain-patterns').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/entity-relationships?limit=300').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/bilateral-tensions?days=180').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/threat-landscape').then(r => r.json()).catch(() => ({})),
      fetch('/api/analysis/attack-campaigns').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/cyber-risk').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/sanctions-impact').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/exploited-vulnerabilities').then(r => r.json()).catch(() => []),
      fetch('/api/analysis/geopolitical-network').then(r => r.json()).catch(() => ({ nodes: [], edges: [] })),
    ]).then(([corrs, narr, anom, mom, xdom, erels, tensions, tl, campaigns, crisk, sanctions, kev, geoNet]) => {
      setMlCorrs(Array.isArray(corrs) ? corrs : [])
      setMlNarratives(Array.isArray(narr) ? narr : [])
      setMlAnomalies(Array.isArray(anom) ? anom : [])
      setMlMomentum(Array.isArray(mom) ? mom : [])
      setMlCrossDomain(Array.isArray(xdom) ? xdom : [])
      setMlEntityRels(Array.isArray(erels) ? erels : [])
      setBilateralTensions(Array.isArray(tensions) ? tensions : [])
      setThreatLandscape(tl && typeof tl === 'object' ? tl : {})
      setAttackCampaigns(Array.isArray(campaigns) ? campaigns : [])
      setCyberRiskData(Array.isArray(crisk) ? crisk : [])
      setSanctionsImpact(Array.isArray(sanctions) ? sanctions : [])
      setKevVulns(Array.isArray(kev) ? kev : [])
      setMlGeoNetwork(geoNet && geoNet.nodes ? geoNet : { nodes: [], edges: [] })
      setMlLoading(false)
    })
  }, [])

  useEffect(() => {
    if (tab === 1 && mlCorrs === null && !mlLoading) loadIntelData()
  }, [tab])

  const stats = dashboard?.stats || {}

  const runCompare = useCallback(() => {
    if (compareCountries.length < 2) return
    setCompareLoading(true)
    fetch(`/api/analysis/compare-countries?countries=${compareCountries.join(',')}`).then(r => r.json()).then(d => {
      setCompareData(d)
      setCompareLoading(false)
    }).catch(() => setCompareLoading(false))
  }, [compareCountries])

  const runEcon = useCallback(() => {
    setEconLoading(true)
    let codes = compareCountries.length > 0 ? compareCountries : econCountries.length > 0 ? econCountries : []
    if (codes.length === 0 && econRegion !== 'all') {
      codes = (REGIONS[econRegion] || []).filter(c => heatmap.some(h => h.code === c)).slice(0, 10)
    }
    if (codes.length === 0) {
      codes = [...heatmap].sort((a, b) => (b.overall_risk || 0) - (a.overall_risk || 0)).slice(0, 8).map(c => c.code)
    }
    fetch(`/api/analysis/economic-series?countries=${codes.join(',')}&indicators=${econIndicator}`).then(r => r.json()).then(d => {
      setEconData(d)
      setEconLoading(false)
    }).catch(() => setEconLoading(false))
  }, [compareCountries, econCountries, econRegion, econIndicator, heatmap])

  const runForecast = useCallback(() => {
    setFcLoading(true)
    const params = new URLSearchParams({ days: fcDays, sort_by: fcSort })
    if (fcRegion) params.set('region', fcRegion)
    if (fcTrend) params.set('trend', fcTrend)
    if (fcConflictOnly) params.set('has_conflict', 'true')
    const escParams = new URLSearchParams()
    if (fcCountrySearch.trim()) escParams.set('country_a', fcCountrySearch.trim().toUpperCase())
    Promise.all([
      fetch(`/api/analysis/escalation-forecast?${params}`).then(r => r.json()),
      fetch(`/api/analysis/pressures?days=${fcDays}`).then(r => r.json()).catch(() => null),
      fetch(`/api/analysis/escalation-sequences?${escParams}`).then(r => r.json()).catch(() => []),
      fetch('/api/analysis/economic-stress').then(r => r.json()).catch(() => []),
    ]).then(([forecasts, pressures, esc, stress]) => {
      setFcData(forecasts)
      setPressureData(pressures)
      setFcEscalation(Array.isArray(esc) ? esc : [])
      setFcEconStress(Array.isArray(stress) ? stress : [])
      setFcLoading(false)
      if (!fcSelected && forecasts.length > 0) setFcSelected(forecasts[0])
    }).catch(() => setFcLoading(false))
  }, [fcRegion, fcTrend, fcDays, fcConflictOnly, fcSort, fcCountrySearch])

  useEffect(() => { if (tab === 4 && !fcData && !fcLoading) runForecast() }, [tab])

  const runPolicy = useCallback(() => {
    setPolicyLoading(true)
    const params = new URLSearchParams()
    if (policyCountry) params.set('country', policyCountry)
    fetch(`/api/analysis/policy-intelligence?${params}`).then(r => r.json()).then(d => {
      setPolicyData(d)
      setPolicyLoading(false)
    }).catch(() => setPolicyLoading(false))
  }, [policyCountry])

  const [prevPolicyCountry, setPrevPolicyCountry] = useState(null)
  useEffect(() => {
    if (tab === 5 && (!policyData || policyCountry !== prevPolicyCountry)) {
      setPrevPolicyCountry(policyCountry)
      runPolicy()
    }
  }, [tab, policyCountry])

  useEffect(() => {
    if (tab === 5 && narratives.length === 0) {
      fetch('/api/analysis/narratives').then(r => r.json()).then(d => setNarratives(Array.isArray(d) ? d : [])).catch(() => {})
    }
    if (tab === 5 && !entityStats) {
      fetch('/api/analysis/entity-resolution-status').then(r => r.json()).then(setEntityStats).catch(() => {})
    }
  }, [tab])

  useEffect(() => {
    if (fcSelected) {
      fetch(`/api/analysis/pressures/${fcSelected.country_code}?days=${fcDays}`)
        .then(r => r.json()).then(setCountryPressure).catch(() => setCountryPressure(null))
    }
  }, [fcSelected?.country_code, fcDays])
  useEffect(() => { if (tab === 2 && !econData && !econLoading && heatmap.length > 0) runEcon() }, [tab, heatmap.length])

  useEffect(() => {
    if (tab === 3 && !threatLandscape) {
      Promise.all([
        fetch('/api/analysis/threat-landscape').then(r => r.json()).catch(() => ({})),
        fetch('/api/analysis/cyber-risk').then(r => r.json()).catch(() => []),
        fetch('/api/analysis/attack-campaigns').then(r => r.json()).catch(() => []),
      ]).then(([tl, cr, camp]) => {
        setThreatLandscape(tl && typeof tl === 'object' ? tl : {})
        setCyberRiskData(Array.isArray(cr) ? cr : [])
        setAttackCampaigns(Array.isArray(camp) ? camp : [])
      })
    }
  }, [tab])

  const countriesAtRisk = useMemo(() => heatmap.filter(c => (c.overall_risk || 0) > 0).length, [heatmap])
  const escalatingConflicts = useMemo(() => conflicts.filter(c => c.trend === 'escalating').length, [conflicts])

  const scatterData = useMemo(() => {
    return heatmap.filter(c => (c.overall_risk || 0) > 5).map(c => ({
      x: c.conflict_risk || 0, y: c.economic_risk || 0, z: c.overall_risk || 0,
      name: c.name, code: c.code, cyber: c.cyber_risk || 0,
    }))
  }, [heatmap])

  const riskDistribution = useMemo(() => {
    const bins = { 'Critical (70+)': 0, 'High (50-69)': 0, 'Elevated (30-49)': 0, 'Moderate (10-29)': 0, 'Low (<10)': 0 }
    heatmap.forEach(c => {
      const r = c.overall_risk || 0
      if (r >= 70) bins['Critical (70+)']++
      else if (r >= 50) bins['High (50-69)']++
      else if (r >= 30) bins['Elevated (30-49)']++
      else if (r >= 10) bins['Moderate (10-29)']++
      else bins['Low (<10)']++
    })
    return Object.entries(bins).map(([name, value]) => ({ name, value }))
  }, [heatmap])

  const regionStats = useMemo(() => {
    return Object.entries(REGIONS).map(([name, codes]) => {
      const countries = heatmap.filter(c => codes.includes(c.code))
      const withRisk = countries.filter(c => (c.overall_risk || 0) > 0)
      const avgRisk = withRisk.length ? withRisk.reduce((s, c) => s + (c.overall_risk || 0), 0) / withRisk.length : 0
      const maxRisk = withRisk.length ? Math.max(...withRisk.map(c => c.overall_risk || 0)) : 0
      return { name, total: countries.length, atRisk: withRisk.length, avgRisk, maxRisk }
    }).sort((a, b) => b.avgRisk - a.avgRisk)
  }, [heatmap])

  const sortedCountries = useMemo(() => {
    let list = [...heatmap]
    if (regionFilter !== 'all') {
      const codes = REGIONS[regionFilter] || []
      list = list.filter(c => codes.includes(c.code))
    }
    return list.sort((a, b) => (b[riskSort] || 0) - (a[riskSort] || 0))
  }, [heatmap, riskSort, regionFilter])

  const sortedConflicts = useMemo(() => {
    return [...conflicts].sort((a, b) => {
      if (conflictSort === 'fatalities') return (b.fatalities || 0) - (a.fatalities || 0)
      if (conflictSort === 'displaced') return (b.displaced || 0) - (a.displaced || 0)
      if (conflictSort === 'trend') {
        const order = { escalating: 0, active_combat: 1, stable: 2, ceasefire: 3 }
        return (order[a.trend] ?? 5) - (order[b.trend] ?? 5)
      }
      return (b.intensity || 0) - (a.intensity || 0)
    })
  }, [conflicts, conflictSort])

  const attributionData = useMemo(() => {
    const byCountry = {}
    cyberActors.forEach(a => { if (a.country) byCountry[a.country] = (byCountry[a.country] || 0) + 1 })
    return Object.entries(byCountry).sort((a, b) => b[1] - a[1]).map(([country, count]) => ({ country, count }))
  }, [cyberActors])

  const trendColors = { escalating: '#c53030', stable: '#d69e2e', 'de-escalating': '#38a169', ceasefire: '#2c5282' }

  const econChartData = useMemo(() => {
    if (!econData?.series?.length) return []
    const yearMap = {}
    econData.series.forEach(s => {
      s.data.forEach(d => {
        if (!yearMap[d.year]) yearMap[d.year] = { year: d.year }
        yearMap[d.year][s.country_code] = d.value
      })
    })
    return Object.values(yearMap).sort((a, b) => a.year - b.year)
  }, [econData])

  if (loading) return <div style={s.page}><div style={{ padding: '60px', textAlign: 'center', color: '#a0aec0' }}>Loading analysis data...</div></div>

  return (
    <div style={s.page}>
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>{'<-'} DASHBOARD</button>
        <span style={{ color: '#e2e8f0' }}>|</span>
        <span style={s.title}>ANALYSIS</span>
        <span style={s.muted}>{heatmap.length} countries | {conflicts.length} conflicts | {fmtNum(stats.news_articles_7d || 0)} articles (7d)</span>
      </div>

      <div style={s.tabs}>
        {TABS.map((t, i) => (
          <div key={t} onClick={() => setTab(i)}
            style={{ ...s.tab, borderBottom: tab === i ? '2px solid #c53030' : '2px solid transparent', color: tab === i ? '#1a202c' : '#a0aec0' }}>
            {t}
          </div>
        ))}
      </div>

      {/* ═══════════ TAB 0: OVERVIEW ═══════════ */}
      {tab === 0 && (
        <div>
          <div style={s.statStrip}>
            {[
              { label: 'Countries Monitored', value: heatmap.length, color: '#1a202c' },
              { label: 'Countries at Risk', value: countriesAtRisk, color: '#dd6b20' },
              { label: 'Active Conflicts', value: stats.active_conflicts || conflicts.length, color: '#c53030' },
              { label: 'Escalating', value: escalatingConflicts, color: '#e53e3e' },
              { label: 'Cyber Threats (7d)', value: cyberStats?.total_7d || 0, color: '#6b46c1' },
              { label: 'Critical CVEs', value: cyberStats?.critical_cves || 0, color: '#c53030' },
              { label: 'APT Groups', value: cyberStats?.apt_groups || 0, color: '#2c5282' },
            ].map(item => (
              <div key={item.label} style={s.statCell}>
                <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '700', color: item.color }}>{fmtNum(item.value)}</div>
                <div style={s.statLabel}>{item.label}</div>
              </div>
            ))}
          </div>

          {/* ── COMMODITY & CURRENCY TICKER ── */}
          {commodityPrices && Object.keys(commodityPrices).length > 0 && (
            <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden' }}>
              <div style={{ padding: '6px 16px', background: '#1a202c', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ fontSize: '8px', fontWeight: '800', color: '#a0aec0', textTransform: 'uppercase', letterSpacing: '1.5px' }}>Markets</span>
                <div style={{ display: 'flex', gap: '0', flex: 1, overflow: 'hidden' }}>
                  {Object.entries(commodityPrices).map(([name, entries]) => {
                    if (!entries || entries.length === 0) return null
                    const latest = entries[0]
                    const prev = entries.length > 1 ? entries[1] : null
                    const change = prev && prev.price ? ((latest.price - prev.price) / prev.price * 100) : (latest.change_pct || 0)
                    const isUp = change >= 0
                    const isCurrency = name.includes('/')
                    const displayPrice = isCurrency ? latest.price?.toFixed(4) : latest.price >= 100 ? latest.price?.toFixed(1) : latest.price?.toFixed(2)
                    return (
                      <div key={name} style={{ padding: '4px 12px', borderRight: '1px solid #2d3748', display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ fontSize: '9px', fontWeight: '700', color: '#e2e8f0', whiteSpace: 'nowrap' }}>{name.replace('Brent Crude Oil', 'Brent').replace('Natural Gas', 'NatGas')}</span>
                        <span style={{ fontSize: '11px', fontWeight: '800', fontFamily: 'monospace', color: '#fff' }}>{displayPrice}</span>
                        <span style={{ fontSize: '9px', fontWeight: '700', fontFamily: 'monospace', color: isUp ? '#68d391' : '#fc8181' }}>
                          {isUp ? '\u25B2' : '\u25BC'}{Math.abs(change).toFixed(1)}%
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '16px', marginBottom: '16px' }}>
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Country Risk Matrix</span>
                <span style={s.muted}>{scatterData.length} countries</span>
              </div>
              <ResponsiveContainer width="100%" height={320}>
                <ScatterChart margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                  <XAxis type="number" dataKey="x" name="Conflict" domain={[0, 100]} tick={{ fontSize: 9 }} label={{ value: 'Conflict Risk', position: 'bottom', fontSize: 10, fill: '#718096' }} />
                  <YAxis type="number" dataKey="y" name="Economic" domain={[0, 100]} tick={{ fontSize: 9 }} label={{ value: 'Economic Risk', angle: -90, position: 'insideLeft', fontSize: 10, fill: '#718096' }} />
                  <ZAxis type="number" dataKey="z" range={[30, 400]} />
                  <RTooltip content={({ payload }) => {
                    if (!payload?.[0]) return null
                    const d = payload[0].payload
                    return (<div style={{ ...tooltipStyle, padding: '8px 12px' }}>
                      <div style={{ fontWeight: '700', marginBottom: '2px' }}>{d.code} — {d.name}</div>
                      <div>Overall: <span style={{ color: riskColor(d.z), fontWeight: '600' }}>{d.z.toFixed(1)}</span> | Conflict: {d.x.toFixed(1)} | Economic: {d.y.toFixed(1)} | Cyber: {d.cyber.toFixed(1)}</div>
                    </div>)
                  }} />
                  <Scatter data={scatterData} fill="#c53030" fillOpacity={0.6} stroke="#c53030" strokeWidth={1}
                    onClick={(data) => navigate(`/country/${data.code}`)} style={{ cursor: 'pointer' }} />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div style={s.card}>
                <div style={s.sectionTitle}>Risk Distribution</div>
                <ResponsiveContainer width="100%" height={150}>
                  <BarChart data={riskDistribution} layout="vertical" margin={{ left: 80, right: 10 }}>
                    <XAxis type="number" tick={{ fontSize: 9 }} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 9 }} width={80} />
                    <Bar dataKey="value" radius={[0, 2, 2, 0]}>
                      {riskDistribution.map((_, i) => <Cell key={i} fill={PIE_COLORS[i]} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div style={s.card}>
                <div style={s.sectionTitle}>Event Volume (14d)</div>
                <ResponsiveContainer width="100%" height={120}>
                  <AreaChart data={timeline} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                    <XAxis dataKey="date" tick={{ fontSize: 8 }} tickFormatter={v => v?.slice(5)} />
                    <YAxis tick={{ fontSize: 8 }} width={30} />
                    <Area type="monotone" dataKey="total" stroke="#2c5282" fill="#ebf8ff" strokeWidth={1.5} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Regional overview */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: '10px', marginBottom: '16px' }}>
            {regionStats.map(r => (
              <div key={r.name} style={{ ...s.card, padding: '10px 14px', borderLeft: `3px solid ${riskColor(r.avgRisk)}`, cursor: 'pointer' }}
                onClick={() => { setRegionFilter(r.name); setTab(0) }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                  <span style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c', flex: 1 }}>{r.name}</span>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '16px', fontWeight: '800', color: riskColor(r.avgRisk) }}>{r.avgRisk.toFixed(0)}</span>
                </div>
                <div style={{ display: 'flex', gap: '10px', fontSize: '9px', color: '#718096' }}>
                  <span>{r.total} countries</span>
                  <span style={{ color: '#dd6b20' }}>{r.atRisk} at risk</span>
                  <span style={{ marginLeft: 'auto', fontFamily: 'monospace' }}>max {r.maxRisk.toFixed(0)}</span>
                </div>
                <div style={{ height: '3px', borderRadius: '2px', background: '#f1f3f5', marginTop: '4px', overflow: 'hidden' }}>
                  <div style={{ height: '100%', width: `${r.avgRisk}%`, background: riskColor(r.avgRisk), borderRadius: '2px' }} />
                </div>
              </div>
            ))}
          </div>

          {/* Country risk table */}
          <div style={s.card}>
            <div style={s.cardHead}>
              <span style={s.sectionTitle}>{regionFilter !== 'all' ? regionFilter : 'All Countries'} — Risk Table</span>
              <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }}>
                {regionFilter !== 'all' && <button onClick={() => setRegionFilter('all')} style={{ ...s.filterBtn, background: '#fff5f5', color: '#c53030' }}>Clear</button>}
                {['overall_risk', 'conflict_risk', 'economic_risk', 'cyber_risk'].map(k => (
                  <button key={k} onClick={() => setRiskSort(k)}
                    style={{ ...s.filterBtn, ...(riskSort === k ? { background: '#ebf8ff', color: '#2c5282', borderColor: '#90cdf4' } : {}) }}>
                    {k.replace('_risk', '').toUpperCase()}
                  </button>
                ))}
              </div>
            </div>
            <div style={{ maxHeight: '400px', overflow: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '11px' }}>
                <thead><tr style={{ background: '#f8f9fa', position: 'sticky', top: 0 }}>
                  <th style={s.th}>CODE</th><th style={{ ...s.th, textAlign: 'left' }}>COUNTRY</th>
                  <th style={s.th}>OVERALL</th><th style={s.th}>CONFLICT</th><th style={s.th}>ECONOMIC</th><th style={s.th}>CYBER</th><th style={s.th}>BAR</th>
                </tr></thead>
                <tbody>
                  {sortedCountries.filter(c => (c.overall_risk || 0) > 0).map(c => (
                    <tr key={c.code} style={{ borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                      onClick={() => navigate(`/country/${c.code}`)}
                      onMouseEnter={e => e.currentTarget.style.background = '#f7fafc'}
                      onMouseLeave={e => e.currentTarget.style.background = ''}>
                      <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: '#2c5282' }}>{c.code}</td>
                      <td style={{ ...s.td, textAlign: 'left', color: '#1a202c' }}>{c.name}</td>
                      <td style={{ ...s.td, fontFamily: 'monospace', fontWeight: '700', color: riskColor(c.overall_risk || 0) }}>{(c.overall_risk || 0).toFixed(1)}</td>
                      <td style={{ ...s.td, fontFamily: 'monospace', color: riskColor(c.conflict_risk || 0) }}>{(c.conflict_risk || 0).toFixed(0)}</td>
                      <td style={{ ...s.td, fontFamily: 'monospace', color: riskColor(c.economic_risk || 0) }}>{(c.economic_risk || 0).toFixed(0)}</td>
                      <td style={{ ...s.td, fontFamily: 'monospace', color: riskColor(c.cyber_risk || 0) }}>{(c.cyber_risk || 0).toFixed(0)}</td>
                      <td style={s.td}><div style={{ width: '80px', height: '6px', background: '#f1f3f5', borderRadius: '3px', overflow: 'hidden' }}>
                        <div style={{ height: '100%', width: `${c.overall_risk || 0}%`, background: riskColor(c.overall_risk || 0), borderRadius: '3px' }} />
                      </div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ═══════════ TAB 1: ML INTELLIGENCE ═══════════ */}
      {tab === 1 && (() => {
        const TL = {
          trade_vulnerability: 'Trade Vulnerability', cyber_business_impact: 'Cyber Impact',
          political_stability: 'Political Stability', leader_influence: 'Leader Influence',
          power_network: 'Power Networks', business_influence: 'Business Influence',
          trending_topic: 'Trending Topics', negative_sentiment_cluster: 'Negative Sentiment',
          compound_risk: 'Compound Risk', sentiment_divergence: 'Sentiment Gap',
          causal_chain: 'Causal Chains', cascade_event: 'Cascade Events',
        }
        const TC = {
          trade_vulnerability: '#975a16', cyber_business_impact: '#2c7a7b',
          political_stability: '#6b46c1', leader_influence: '#2c5282',
          power_network: '#c53030', business_influence: '#38a169',
          trending_topic: '#dd6b20', negative_sentiment_cluster: '#e53e3e',
          compound_risk: '#d69e2e', sentiment_divergence: '#319795',
          causal_chain: '#805ad5', cascade_event: '#c05621',
        }

        const corrs = mlCorrs || []
        const narratives = mlNarratives || []
        const countriesInCorrs = [...new Set(corrs.map(c => c.country_code).filter(Boolean))].sort()
        const allTypes = [...new Set(corrs.map(c => c.correlation_type).filter(Boolean))]

        // --- Computed analytics ---
        const byCountry = {}
        corrs.forEach(c => {
          if (!c.country_code) return
          if (!byCountry[c.country_code]) byCountry[c.country_code] = { types: {}, corrs: [], totalStrength: 0 }
          const b = byCountry[c.country_code]
          b.corrs.push(c)
          b.types[c.correlation_type] = Math.max(b.types[c.correlation_type] || 0, c.strength || 0)
          b.totalStrength += (c.strength || 0)
        })

        // Compound risk: countries with 3+ correlation types at 50%+ strength
        const compoundRisk = Object.entries(byCountry)
          .map(([cc, d]) => ({
            code: cc,
            name: allCountries.find(c => c.code === cc)?.name || cc,
            typeCount: Object.keys(d.types).length,
            strongTypes: Object.entries(d.types).filter(([,v]) => v >= 0.5).length,
            avgStrength: d.totalStrength / d.corrs.length,
            types: d.types, corrs: d.corrs,
          }))
          .filter(c => c.strongTypes >= 2)
          .sort((a, b) => b.strongTypes - a.strongTypes || b.avgStrength - a.avgStrength)

        // Cross-country relationships from trade dependency descriptions
        const crossLinks = []
        corrs.forEach(c => {
          const m = (c.description || '').match(/dependency on ([A-Z]{2,3})/)
          if (m && m[1] !== c.country_code) {
            crossLinks.push({ from: c.country_code, to: m[1], type: c.correlation_type, strength: c.strength, desc: c.description })
          }
          const cm = (c.description || '').match(/cascade from ([A-Z]{2,3})/)
          if (cm && cm[1] !== c.country_code) {
            crossLinks.push({ from: cm[1], to: c.country_code, type: c.correlation_type, strength: c.strength, desc: c.description })
          }
        })

        // Narrative clusters by category with sentiment analysis
        const narrByCat = {}
        narratives.forEach(n => {
          const cat = n.category || 'general'
          if (!narrByCat[cat]) narrByCat[cat] = { count: 0, articles: 0, avgSent: 0, escalating: 0, items: [] }
          const b = narrByCat[cat]
          b.count++
          b.articles += (n.article_count || 0)
          b.avgSent += (n.sentiment || 0)
          if (n.status === 'escalating') b.escalating++
          b.items.push(n)
        })
        Object.values(narrByCat).forEach(b => { b.avgSent = b.count > 0 ? b.avgSent / b.count : 0 })

        // Radar data for selected country
        const selectedProfile = mlCountry && byCountry[mlCountry]
        const radarData = selectedProfile ? allTypes.map(t => ({
          type: (TL[t] || t).replace(/\s+/g, '\n'),
          strength: ((selectedProfile.types[t] || 0) * 100),
          fullMark: 100,
        })) : null

        // Country selected correlations
        const selectedCorrs = mlCountry ? (byCountry[mlCountry]?.corrs || []).sort((a, b) => (b.strength || 0) - (a.strength || 0)) : []
        const selectedCrossLinks = mlCountry ? crossLinks.filter(l => l.from === mlCountry || l.to === mlCountry) : []

        // All countries with correlations for heatmap, sorted by total types then avg strength
        const allCountryRows = Object.entries(byCountry)
          .map(([cc, d]) => ({
            code: cc,
            name: allCountries.find(c => c.code === cc)?.name || cc,
            typeCount: Object.keys(d.types).length,
            strongTypes: Object.entries(d.types).filter(([,v]) => v >= 0.5).length,
            avgStrength: d.totalStrength / d.corrs.length,
            types: d.types, corrs: d.corrs,
          }))
          .sort((a, b) => b.typeCount - a.typeCount || b.avgStrength - a.avgStrength)
        const heatmapRows = allCountryRows

        // Key intelligence findings (synthesised)
        const findings = []
        const highRisk = compoundRisk.filter(c => c.strongTypes >= 4)
        if (highRisk.length > 0) findings.push({ severity: 'critical', text: `${highRisk.length} ${highRisk.length === 1 ? 'country has' : 'countries have'} compound risk across 4+ domains: ${highRisk.slice(0, 4).map(c => c.code).join(', ')}`, color: '#c53030' })
        const tradeDeps = corrs.filter(c => c.correlation_type === 'trade_vulnerability' && (c.strength || 0) >= 0.8)
        if (tradeDeps.length > 0) findings.push({ severity: 'warning', text: `${tradeDeps.length} high-concentration trade dependencies detected (>80% strength) creating single-point-of-failure risk`, color: '#dd6b20' })
        const sentGaps = corrs.filter(c => c.correlation_type === 'sentiment_divergence')
        if (sentGaps.length > 0) findings.push({ severity: 'info', text: `Sentiment divergence detected in ${sentGaps.length} countries — social media significantly more negative than traditional media`, color: '#2c7a7b' })
        const escalNarr = narratives.filter(n => n.status === 'escalating')
        if (escalNarr.length > 0) findings.push({ severity: 'warning', text: `${escalNarr.length} narratives actively escalating across ${[...new Set(escalNarr.flatMap(n => n.countries || []))].length} countries`, color: '#6b46c1' })
        const cascades = corrs.filter(c => c.correlation_type === 'cascade_event' || c.correlation_type === 'causal_chain')
        if (cascades.length > 0) findings.push({ severity: 'info', text: `${cascades.length} causal chains and cascade events identified — cross-domain risk propagation active`, color: '#805ad5' })
        const momData = mlMomentum || []
        const deteriorating = momData.filter(m => m.trend === 'deteriorating')
        if (deteriorating.length > 0) findings.push({ severity: 'critical', text: `Sentiment accelerating negative in ${deteriorating.length} ${deteriorating.length === 1 ? 'country' : 'countries'}: ${deteriorating.slice(0, 4).map(m => m.country).join(', ')} — velocity increasing`, color: '#c53030' })
        const anomData = mlAnomalies || []
        const highAnom = anomData.filter(a => a.anomaly_score >= 0.8)
        if (highAnom.length > 0) findings.push({ severity: 'warning', text: `${highAnom.length} high-confidence anomalies detected — articles deviating >2\u03C3 from country baselines`, color: '#dd6b20' })
        const xdomData = mlCrossDomain || []
        const highSim = xdomData.filter(p => p.max_similarity >= 0.9)
        if (highSim.length > 0) findings.push({ severity: 'info', text: `${highSim.length} cross-country narrative parallels detected (>90% semantic similarity) — potential coordinated messaging`, color: '#2c7a7b' })

        return (
        <div>
          {mlLoading ? (
            <div style={{ textAlign: 'center', padding: '80px', color: '#a0aec0' }}>
              <div style={{ fontSize: '14px', fontWeight: '600', marginBottom: '8px' }}>Loading ML Intelligence...</div>
              <div style={{ fontSize: '11px' }}>Analysing correlations, narratives, anomalies &amp; momentum</div>
            </div>
          ) : (<>

          {/* ── KEY INTELLIGENCE FINDINGS ── */}
          {findings.length > 0 && (
            <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden', border: '1px solid #2d3748', boxShadow: '0 4px 16px rgba(0,0,0,0.08)' }}>
              <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #1a202c 0%, #2d3748 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Key Intelligence Findings</span>
                <span style={{ fontSize: '9px', color: '#a0aec0', marginLeft: 'auto' }}>{findings.length} active alerts</span>
              </div>
              {findings.map((f, i) => (
                <div key={i} style={{ padding: '12px 20px', borderBottom: '1px solid #edf2f7', borderLeft: `5px solid ${f.color}`, display: 'flex', gap: '12px', alignItems: 'center',
                  background: f.severity === 'critical' ? '#fff5f5' : f.severity === 'warning' ? '#fffff0' : '#fff' }}>
                  <span style={{ fontSize: '9px', padding: '3px 10px', borderRadius: '3px', fontWeight: '800', textTransform: 'uppercase', letterSpacing: '0.8px', flexShrink: 0,
                    background: f.severity === 'critical' ? '#c53030' : f.severity === 'warning' ? '#dd6b20' : '#2c5282',
                    color: '#fff',
                  }}>{f.severity}</span>
                  <span style={{ fontSize: '12px', color: '#1a202c', lineHeight: '1.5', fontWeight: '500' }}>{f.text}</span>
                </div>
              ))}
            </div>
          )}

          {/* ── SENTIMENT MOMENTUM (always visible) ── */}
          {(mlMomentum || []).length > 0 && (
            <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden' }}>
              <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Sentiment Momentum</span>
                <span style={{ fontSize: '9px', color: '#cbd5e0' }}>Velocity &amp; acceleration of sentiment shifts</span>
                <span style={{ fontSize: '9px', color: '#a0aec0', marginLeft: 'auto' }}>{(mlMomentum || []).length} countries tracked</span>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: '10px', padding: '12px 16px' }}>
                {(mlMomentum || []).slice(0, 16).map((m, i) => {
                  const trendColor = m.trend === 'deteriorating' ? '#c53030' : m.trend === 'declining' ? '#dd6b20' : m.trend === 'improving' ? '#276749' : m.trend === 'rising' ? '#38a169' : '#718096'
                  const trendIcon = m.trend === 'deteriorating' ? '\u2B07\u2B07' : m.trend === 'declining' ? '\u2B07' : m.trend === 'improving' ? '\u2B06\u2B06' : m.trend === 'rising' ? '\u2B06' : '\u2194'
                  const isSelected = mlCountry === m.country
                  return (
                    <div key={i} style={{ padding: '12px 14px', border: isSelected ? `2px solid ${trendColor}` : '1px solid #e2e8f0', borderRadius: '6px', cursor: 'pointer',
                      borderLeft: `4px solid ${trendColor}`, background: isSelected ? '#f7fafc' : '#fff', boxShadow: isSelected ? `0 0 0 1px ${trendColor}20` : 'none',
                      transition: 'all 0.15s ease' }}
                      onClick={() => setMlCountry(isSelected ? '' : m.country)}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                        <div style={{ display: 'flex', alignItems: 'baseline', gap: '6px' }}>
                          <span style={{ fontSize: '16px', fontWeight: '800', fontFamily: 'monospace', color: '#1a202c' }}>{m.country}</span>
                          <span style={{ fontSize: '9px', color: '#718096' }}>{allCountries.find(c => c.code === m.country)?.name || ''}</span>
                        </div>
                        <span style={{ fontSize: '10px', fontWeight: '800', color: trendColor, textTransform: 'uppercase', letterSpacing: '0.5px' }}>{trendIcon} {m.trend}</span>
                      </div>
                      <div style={{ display: 'flex', gap: '4px', marginBottom: '8px' }}>
                        {(m.window_avgs || []).map((avg, wi) => (
                          <div key={wi} style={{ flex: 1, height: '22px', borderRadius: '3px',
                            background: avg < -0.2 ? '#c53030' : avg < -0.05 ? '#fc8181' : avg > 0.2 ? '#276749' : avg > 0.05 ? '#68d391' : '#cbd5e0',
                            opacity: 0.5 + wi * 0.25, position: 'relative' }}>
                            <div style={{ fontSize: '9px', textAlign: 'center', lineHeight: '22px', color: '#fff', fontWeight: '700', fontFamily: 'monospace' }}>{avg.toFixed(2)}</div>
                          </div>
                        ))}
                      </div>
                      <div style={{ display: 'flex', gap: '16px', fontSize: '10px' }}>
                        <span style={{ color: '#4a5568' }}>velocity: <b style={{ fontSize: '12px', fontFamily: 'monospace', color: m.velocity < 0 ? '#c53030' : '#276749' }}>{m.velocity > 0 ? '+' : ''}{m.velocity.toFixed(3)}</b></span>
                        <span style={{ color: '#4a5568' }}>accel: <b style={{ fontSize: '12px', fontFamily: 'monospace', color: m.acceleration < 0 ? '#c53030' : '#276749' }}>{m.acceleration > 0 ? '+' : ''}{m.acceleration.toFixed(3)}</b></span>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* ── Country selection banner ── */}
          {mlCountry && (
            <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden', background: 'linear-gradient(135deg, #ebf8ff 0%, #e9d8fd 100%)', border: '1px solid #bee3f8' }}>
              <div style={{ padding: '14px 20px', display: 'flex', alignItems: 'center', gap: '16px' }}>
                <div style={{ width: '48px', height: '48px', borderRadius: '50%', background: '#2c5282', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <span style={{ fontSize: '16px', fontWeight: '800', color: '#fff', fontFamily: 'monospace' }}>{mlCountry}</span>
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: '18px', fontWeight: '800', color: '#1a202c' }}>{allCountries.find(c => c.code === mlCountry)?.name || mlCountry}</div>
                  <div style={{ display: 'flex', gap: '16px', fontSize: '10px', color: '#4a5568', marginTop: '2px' }}>
                    <span><b style={{ fontSize: '14px', fontFamily: 'monospace', color: '#2c5282' }}>{selectedCorrs.length}</b> correlations</span>
                    <span><b style={{ fontSize: '14px', fontFamily: 'monospace', color: '#6b46c1' }}>{selectedProfile ? Object.keys(selectedProfile.types).length : 0}</b> risk domains</span>
                    <span><b style={{ fontSize: '14px', fontFamily: 'monospace', color: '#c53030' }}>{selectedCrossLinks.length}</b> dependencies</span>
                  </div>
                </div>
                <button onClick={() => setMlCountry('')}
                  style={{ padding: '8px 20px', fontSize: '11px', fontWeight: '700', background: '#2d3748', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                  Back to Overview
                </button>
                <button onClick={() => navigate(`/country/${mlCountry}`)}
                  style={{ padding: '8px 20px', fontSize: '11px', fontWeight: '700', background: '#2c5282', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
                  Country Profile
                </button>
              </div>
            </div>
          )}

          {/* ── COMPOUND RISK HEATMAP ── */}
          <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden' }}>
            <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
              <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Cross-Domain Risk Matrix</span>
              <span style={{ fontSize: '9px', color: '#a0aec0', marginLeft: 'auto' }}>{heatmapRows.length} countries | {allTypes.length} risk dimensions | {corrs.length} correlations</span>
            </div>
            {heatmapRows.length > 0 && (
              <div style={{ display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0' }}>
                {[
                  { label: 'Highest Risk', value: heatmapRows[0]?.code, sub: heatmapRows[0]?.name, color: '#c53030' },
                  { label: 'Most Domains', value: Math.max(...heatmapRows.map(r => Object.keys(r.types).length)), sub: 'correlation types', color: '#6b46c1' },
                  { label: 'Avg Strength', value: `${(heatmapRows.reduce((s, r) => s + r.avgStrength, 0) / heatmapRows.length * 100).toFixed(0)}%`, sub: 'across all', color: '#2c5282' },
                  { label: 'Critical', value: heatmapRows.filter(r => r.strongTypes >= 4).length, sub: 'countries 4+ domains', color: '#dd6b20' },
                ].map((stat, si) => (
                  <div key={si} style={{ flex: 1, padding: '10px 16px', borderRight: si < 3 ? '1px solid #edf2f7' : 'none', textAlign: 'center' }}>
                    <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600', marginBottom: '2px' }}>{stat.label}</div>
                    <div style={{ fontSize: '18px', fontWeight: '800', fontFamily: 'monospace', color: stat.color }}>{stat.value}</div>
                    <div style={{ fontSize: '8px', color: '#a0aec0' }}>{stat.sub}</div>
                  </div>
                ))}
              </div>
            )}
            <div style={{ overflowX: 'auto', overflowY: 'auto', maxHeight: '520px', padding: '0 16px 12px' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '9px', marginTop: '8px' }}>
                <thead style={{ position: 'sticky', top: 0, zIndex: 2 }}>
                  <tr>
                    <th style={{ padding: '6px 8px', textAlign: 'left', fontSize: '9px', fontWeight: '700', color: '#4a5568', borderBottom: '2px solid #e2e8f0', position: 'sticky', left: 0, background: '#fff', zIndex: 3 }}>COUNTRY</th>
                    {allTypes.map(t => (
                      <th key={t} style={{ padding: '4px 2px', textAlign: 'center', fontSize: '7px', fontWeight: '600', color: TC[t] || '#718096', borderBottom: '2px solid #e2e8f0', whiteSpace: 'nowrap', cursor: 'pointer', writingMode: 'vertical-rl', height: '80px', background: '#fff' }}
                        onClick={() => setMlTypeFilter(mlTypeFilter === t ? '' : t)}>
                        {(TL[t] || t).replace(/_/g, ' ')}
                      </th>
                    ))}
                    <th style={{ padding: '4px 8px', textAlign: 'center', fontSize: '8px', fontWeight: '700', color: '#1a202c', borderBottom: '2px solid #e2e8f0', background: '#fff' }}>RISK</th>
                  </tr>
                </thead>
                <tbody>
                  {heatmapRows.map(row => (
                    <tr key={row.code} style={{ cursor: 'pointer' }}
                      onClick={() => setMlCountry(mlCountry === row.code ? '' : row.code)}
                      onMouseOver={e => e.currentTarget.style.background = '#f7fafc'} onMouseOut={e => e.currentTarget.style.background = 'transparent'}>
                      <td style={{ padding: '4px 8px', fontWeight: '700', fontFamily: 'monospace', color: mlCountry === row.code ? '#6b46c1' : '#2c5282', borderBottom: '1px solid #f7fafc', position: 'sticky', left: 0, background: 'inherit', zIndex: 1 }}>
                        {row.code} <span style={{ fontWeight: '400', color: '#718096', fontFamily: 'inherit' }}>{row.name}</span>
                      </td>
                      {allTypes.map(t => {
                        const v = row.types[t] || 0
                        const bg = v >= 0.8 ? '#c53030' : v >= 0.6 ? '#dd6b20' : v >= 0.4 ? '#d69e2e' : v >= 0.2 ? '#38a169' : v > 0 ? '#a0aec0' : 'transparent'
                        const fg = v >= 0.4 ? '#fff' : v > 0 ? '#fff' : '#e2e8f0'
                        return (
                          <td key={t} style={{ padding: '2px', textAlign: 'center', borderBottom: '1px solid #f7fafc' }}>
                            {v > 0 && (
                              <div style={{ width: '28px', height: '24px', borderRadius: '3px', background: bg, color: fg, display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto', fontSize: '8px', fontWeight: '800', fontFamily: 'monospace' }}>
                                {(v * 100).toFixed(0)}
                              </div>
                            )}
                          </td>
                        )
                      })}
                      <td style={{ padding: '4px 8px', textAlign: 'center', borderBottom: '1px solid #f7fafc' }}>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '3px' }}>
                          <div style={{ width: '40px', height: '5px', background: '#e2e8f0', borderRadius: '3px', overflow: 'hidden' }}>
                            <div style={{ width: `${row.avgStrength * 100}%`, height: '100%', background: row.avgStrength >= 0.7 ? '#c53030' : row.avgStrength >= 0.4 ? '#dd6b20' : '#38a169', borderRadius: '3px' }} />
                          </div>
                          <span style={{ fontSize: '8px', fontWeight: '700', fontFamily: 'monospace', color: row.avgStrength >= 0.7 ? '#c53030' : '#4a5568' }}>{row.strongTypes}</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* ── BILATERAL TENSIONS ── */}
          {(bilateralTensions || []).length > 0 && (() => {
            const tensions = bilateralTensions || []
            const escalating = tensions.filter(t => t.trend === 'escalating')
            const hostile = tensions.filter(t => t.relationship === 'hostile')
            const filtered = mlCountry
              ? tensions.filter(t => t.country_a === mlCountry || t.country_b === mlCountry)
              : tensions
            return (
            <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden' }}>
              <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #1a202c 0%, #2d3748 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Bilateral Tensions</span>
                <span style={{ fontSize: '9px', color: '#cbd5e0' }}>CAMEO event analysis &amp; Goldstein scoring</span>
                <span style={{ fontSize: '9px', color: '#a0aec0', marginLeft: 'auto' }}>{filtered.length} pairs tracked</span>
              </div>
              <div style={{ display: 'flex', gap: '0', borderBottom: '1px solid #e2e8f0' }}>
                {[
                  { label: 'Escalating', value: escalating.length, color: '#c53030' },
                  { label: 'Hostile', value: hostile.length, color: '#dd6b20' },
                  { label: 'Avg Tension', value: `${(tensions.reduce((s, t) => s + t.tension_index, 0) / tensions.length * 100).toFixed(0)}%`, color: '#6b46c1' },
                  { label: 'Pairs', value: tensions.length, color: '#2c5282' },
                ].map((stat, si) => (
                  <div key={si} style={{ flex: 1, padding: '8px 16px', borderRight: si < 3 ? '1px solid #edf2f7' : 'none', textAlign: 'center' }}>
                    <div style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: '600' }}>{stat.label}</div>
                    <div style={{ fontSize: '18px', fontWeight: '800', fontFamily: 'monospace', color: stat.color }}>{stat.value}</div>
                  </div>
                ))}
              </div>
              <div style={{ maxHeight: '400px', overflowY: 'auto', padding: '0 16px 8px' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '10px', marginTop: '6px' }}>
                  <thead style={{ position: 'sticky', top: 0, zIndex: 2 }}>
                    <tr>
                      {['Pair', 'Tension', 'Relationship', 'Trend', 'Events', 'Hostile', 'CAMEO', 'Goldstein'].map(h => (
                        <th key={h} style={{ padding: '4px 6px', textAlign: h === 'Pair' ? 'left' : 'center', fontSize: '8px', fontWeight: '700', color: '#4a5568', borderBottom: '2px solid #e2e8f0', textTransform: 'uppercase', background: '#fff' }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.sort((a, b) => b.tension_index - a.tension_index).slice(0, 40).map((t, i) => {
                      const relColor = t.relationship === 'hostile' ? '#c53030' : t.relationship === 'strained' ? '#dd6b20' : t.relationship === 'tense' ? '#d69e2e' : '#38a169'
                      const trendColor = t.trend === 'escalating' ? '#c53030' : t.trend === 'de-escalating' ? '#38a169' : '#718096'
                      return (
                        <tr key={i} style={{ cursor: 'pointer' }}
                          onMouseOver={e => e.currentTarget.style.background = '#f7fafc'} onMouseOut={e => e.currentTarget.style.background = 'transparent'}>
                          <td style={{ padding: '5px 6px', borderBottom: '1px solid #f7fafc' }}>
                            <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                              onClick={() => setMlCountry(t.country_a)}>{t.country_a}</span>
                            <span style={{ color: '#a0aec0', margin: '0 4px' }}>&harr;</span>
                            <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#6b46c1', cursor: 'pointer' }}
                              onClick={() => setMlCountry(t.country_b)}>{t.country_b}</span>
                          </td>
                          <td style={{ padding: '5px 6px', textAlign: 'center', borderBottom: '1px solid #f7fafc' }}>
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                              <div style={{ width: '36px', height: '6px', background: '#e2e8f0', borderRadius: '3px', overflow: 'hidden' }}>
                                <div style={{ width: `${t.tension_index * 100}%`, height: '100%', borderRadius: '3px',
                                  background: t.tension_index >= 0.7 ? '#c53030' : t.tension_index >= 0.4 ? '#dd6b20' : '#38a169' }} />
                              </div>
                              <span style={{ fontFamily: 'monospace', fontWeight: '800', fontSize: '10px',
                                color: t.tension_index >= 0.7 ? '#c53030' : t.tension_index >= 0.4 ? '#dd6b20' : '#38a169' }}>
                                {(t.tension_index * 100).toFixed(0)}
                              </span>
                            </div>
                          </td>
                          <td style={{ padding: '5px 6px', textAlign: 'center', borderBottom: '1px solid #f7fafc' }}>
                            <span style={{ fontSize: '8px', fontWeight: '700', padding: '2px 6px', borderRadius: '3px', background: `${relColor}15`, color: relColor, textTransform: 'uppercase' }}>{t.relationship}</span>
                          </td>
                          <td style={{ padding: '5px 6px', textAlign: 'center', borderBottom: '1px solid #f7fafc' }}>
                            <span style={{ fontSize: '8px', fontWeight: '700', color: trendColor, textTransform: 'uppercase' }}>{t.trend === 'escalating' ? '\u25B2' : t.trend === 'de-escalating' ? '\u25BC' : '\u25CF'} {t.trend}</span>
                          </td>
                          <td style={{ padding: '5px 6px', textAlign: 'center', fontFamily: 'monospace', fontWeight: '600', borderBottom: '1px solid #f7fafc' }}>{t.event_count}</td>
                          <td style={{ padding: '5px 6px', textAlign: 'center', fontFamily: 'monospace', fontWeight: '700', color: t.hostile_events > 3 ? '#c53030' : '#718096', borderBottom: '1px solid #f7fafc' }}>{t.hostile_events}</td>
                          <td style={{ padding: '5px 6px', textAlign: 'center', fontFamily: 'monospace', fontSize: '9px', borderBottom: '1px solid #f7fafc' }}>{t.components?.cameo != null ? (t.components.cameo * 100).toFixed(0) : '-'}</td>
                          <td style={{ padding: '5px 6px', textAlign: 'center', fontFamily: 'monospace', fontSize: '9px', borderBottom: '1px solid #f7fafc' }}>{t.components?.goldstein != null ? (t.components.goldstein * 100).toFixed(0) : '-'}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
            )
          })()}

          {/* ── GEOPOLITICAL NETWORK ── */}
          {!mlCountry && mlGeoNetwork && (mlGeoNetwork.edges || []).length > 0 && (() => {
            const edges = mlGeoNetwork.edges || []
            const nodes = mlGeoNetwork.nodes || []
            const nodeDegree = {}
            edges.forEach(e => {
              nodeDegree[e.source] = (nodeDegree[e.source] || 0) + 1
              nodeDegree[e.target] = (nodeDegree[e.target] || 0) + 1
            })
            const topNodes = Object.entries(nodeDegree).sort((a, b) => b[1] - a[1]).slice(0, 20)
            const topSet = new Set(topNodes.map(n => n[0]))
            const visEdges = edges.filter(e => topSet.has(e.source) && topSet.has(e.target))
            const cx = 300, cy = 200, rad = 155
            const positions = {}
            topNodes.forEach(([code], i) => {
              const angle = (i / topNodes.length) * Math.PI * 2 - Math.PI / 2
              positions[code] = { x: cx + rad * Math.cos(angle), y: cy + rad * Math.sin(angle) }
            })
            return (
            <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden' }}>
              <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Geopolitical Network</span>
                <span style={{ fontSize: '9px', color: '#cbd5e0' }}>State interaction topology</span>
                <span style={{ fontSize: '9px', color: '#a0aec0', marginLeft: 'auto' }}>{nodes.length} states | {edges.length} links</span>
              </div>
              <div style={{ display: 'flex', gap: '0' }}>
                <svg viewBox="0 0 600 400" style={{ width: '65%', height: '400px' }}>
                  {visEdges.map((e, i) => {
                    const s1 = positions[e.source], t1 = positions[e.target]
                    if (!s1 || !t1) return null
                    const relColor = e.tension >= 0.6 ? '#c53030' : e.tension >= 0.3 ? '#dd6b20' : '#38a169'
                    return <line key={i} x1={s1.x} y1={s1.y} x2={t1.x} y2={t1.y}
                      stroke={relColor} strokeWidth={Math.max(0.5, e.tension * 3)} opacity={0.3} />
                  })}
                  {topNodes.map(([code, deg]) => {
                    const p = positions[code]
                    const sz = Math.max(14, Math.min(26, 10 + deg * 1.5))
                    const maxTension = Math.max(0, ...edges.filter(e => e.source === code || e.target === code).map(e => e.tension || 0))
                    const fill = maxTension >= 0.6 ? '#c53030' : maxTension >= 0.3 ? '#dd6b20' : '#2c5282'
                    return (
                      <g key={code} style={{ cursor: 'pointer' }} onClick={() => setMlCountry(code)}>
                        <circle cx={p.x} cy={p.y} r={sz / 2} fill="#fff" stroke={fill} strokeWidth={2} />
                        <text x={p.x} y={p.y + 1} textAnchor="middle" dominantBaseline="middle" fontSize={8} fontWeight="800" fill={fill} fontFamily="monospace">{code}</text>
                      </g>
                    )
                  })}
                </svg>
                <div style={{ width: '35%', maxHeight: '400px', overflow: 'auto', padding: '12px 16px', borderLeft: '1px solid #edf2f7' }}>
                  <div style={{ fontSize: '10px', fontWeight: '700', color: '#2d3748', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '8px' }}>Highest Tension Links</div>
                  {edges.sort((a, b) => (b.tension || 0) - (a.tension || 0)).slice(0, 20).map((e, i) => {
                    const relColor = e.tension >= 0.6 ? '#c53030' : e.tension >= 0.3 ? '#dd6b20' : '#38a169'
                    return (
                      <div key={i} style={{ padding: '4px 0', borderBottom: '1px solid #f7fafc', display: 'flex', gap: '6px', alignItems: 'center', fontSize: '9px' }}>
                        <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }} onClick={() => setMlCountry(e.source)}>{e.source}</span>
                        <span style={{ color: '#a0aec0' }}>&harr;</span>
                        <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#6b46c1', cursor: 'pointer' }} onClick={() => setMlCountry(e.target)}>{e.target}</span>
                        <div style={{ flex: 1, height: '3px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
                          <div style={{ width: `${(e.tension || 0) * 100}%`, height: '100%', background: relColor, borderRadius: '2px' }} />
                        </div>
                        <span style={{ fontFamily: 'monospace', fontWeight: '800', fontSize: '9px', color: relColor }}>{((e.tension || 0) * 100).toFixed(0)}</span>
                        <span style={{ fontSize: '8px', color: '#718096', textTransform: 'uppercase' }}>{e.relationship}</span>
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
            )
          })()}

          {/* ── RELATIONSHIP EXPLORER ── */}
          <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden' }}>
            <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
              <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Relationship Explorer</span>
              <span style={{ fontSize: '9px', color: '#cbd5e0' }}>{countriesInCorrs.length} countries | {corrs.length} ML correlations</span>
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: mlCountry ? '380px 1fr' : '1fr', gap: '14px', marginBottom: '16px' }}>

            {/* Country selector + radar */}
            <div style={{ ...s.card }}>
              <div style={{ padding: '10px 12px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: '10px', fontWeight: '700', color: '#2d3748', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '6px' }}>Country Risk Profile</div>
                <select value={mlCountry} onChange={e => setMlCountry(e.target.value)}
                  style={{ width: '100%', fontSize: '12px', padding: '8px 10px', border: '1px solid #cbd5e0', borderRadius: '4px', background: '#fff' }}>
                  <option value="">Select a country to explore...</option>
                  {allCountries.filter(c => countriesInCorrs.includes(c.code)).map(c => <option key={c.code} value={c.code}>{c.name} ({c.code})</option>)}
                </select>
              </div>

              {radarData && (
                <div style={{ marginTop: '8px', padding: '0 8px' }}>
                  <ResponsiveContainer width="100%" height={260}>
                    <RadarChart data={radarData} outerRadius="70%">
                      <PolarGrid stroke="#e2e8f0" />
                      <PolarAngleAxis dataKey="type" tick={{ fontSize: 7, fill: '#4a5568' }} />
                      <PolarRadiusAxis angle={30} domain={[0, 100]} tick={{ fontSize: 7 }} />
                      <Radar name="Strength" dataKey="strength" stroke="#6b46c1" fill="#6b46c1" fillOpacity={0.25} strokeWidth={2} />
                    </RadarChart>
                  </ResponsiveContainer>
                  <div style={{ textAlign: 'center', marginTop: '-8px' }}>
                    <span style={{ fontSize: '12px', fontWeight: '700', color: '#1a202c' }}>{allCountries.find(c => c.code === mlCountry)?.name}</span>
                    <span style={{ fontSize: '9px', color: '#718096', marginLeft: '6px' }}>{selectedCorrs.length} correlations across {Object.keys(selectedProfile.types).length} domains</span>
                  </div>
                </div>
              )}

              {/* Cross-country links for selected country */}
              {selectedCrossLinks.length > 0 && (
                <div style={{ marginTop: '12px', borderTop: '1px solid #e2e8f0', paddingTop: '8px' }}>
                  <div style={{ fontSize: '9px', fontWeight: '700', color: '#c53030', textTransform: 'uppercase', marginBottom: '6px' }}>BILATERAL DEPENDENCIES</div>
                  {selectedCrossLinks.map((l, i) => {
                    const other = l.from === mlCountry ? l.to : l.from
                    const dir = l.from === mlCountry ? 'depends on' : 'depended on by'
                    return (
                      <div key={i} style={{ padding: '4px 0', borderBottom: '1px solid #f7fafc', display: 'flex', gap: '6px', alignItems: 'center', cursor: 'pointer' }}
                        onClick={() => setMlCountry(other)}>
                        <span style={{ fontSize: '9px', fontFamily: 'monospace', fontWeight: '700', color: '#2c5282' }}>{other}</span>
                        <span style={{ fontSize: '8px', color: '#a0aec0' }}>{dir}</span>
                        <div style={{ flex: 1 }}>
                          <div style={{ width: '100%', height: '3px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
                            <div style={{ width: `${(l.strength || 0) * 100}%`, height: '100%', background: (l.strength || 0) >= 0.7 ? '#c53030' : '#dd6b20', borderRadius: '2px' }} />
                          </div>
                        </div>
                        <span style={{ fontSize: '8px', fontFamily: 'monospace', fontWeight: '700', color: (l.strength || 0) >= 0.7 ? '#c53030' : '#dd6b20' }}>{((l.strength || 0) * 100).toFixed(0)}%</span>
                      </div>
                    )
                  })}
                </div>
              )}

              {!mlCountry && (
                <div style={{ padding: '30px 16px', textAlign: 'center', color: '#a0aec0' }}>
                  <div style={{ fontSize: '11px', marginBottom: '4px' }}>Select a country from the dropdown or click one in the risk matrix above</div>
                  <div style={{ fontSize: '9px' }}>to explore its ML-detected risk profile, relationships, and narrative intelligence</div>
                </div>
              )}
            </div>

            {/* Detail panel when country selected */}
            {mlCountry && (
              <div>
                {/* Correlations detail */}
                <div style={{ ...s.card, marginBottom: '12px', padding: '0', overflow: 'hidden' }}>
                  <div style={{ padding: '10px 16px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '12px', fontWeight: '700', color: '#1a202c' }}>
                      ML-Detected Relationships
                    </span>
                    <span style={{ fontSize: '9px', color: '#718096' }}>{selectedCorrs.length} correlations</span>
                  </div>
                  {selectedCorrs.map((c, i) => {
                    const isExp = mlExpanded === c.id
                    return (
                    <div key={c.id || i}>
                      <div style={{ padding: '8px 10px', borderBottom: '1px solid #f7fafc', cursor: 'pointer', display: 'flex', gap: '8px', alignItems: 'flex-start' }}
                        onClick={() => setMlExpanded(isExp ? null : c.id)}
                        onMouseOver={e => e.currentTarget.style.background = '#fafbfc'} onMouseOut={e => e.currentTarget.style.background = 'transparent'}>
                        <div style={{ width: '4px', minHeight: '28px', borderRadius: '2px', background: TC[c.correlation_type] || '#718096', flexShrink: 0, marginTop: '2px' }} />
                        <div style={{ flex: 1 }}>
                          <div style={{ display: 'flex', gap: '4px', alignItems: 'center', marginBottom: '2px' }}>
                            <span style={{ fontSize: '8px', fontWeight: '700', color: TC[c.correlation_type] || '#718096', textTransform: 'uppercase' }}>{TL[c.correlation_type] || c.correlation_type}</span>
                            <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#f7fafc', color: '#718096' }}>{c.domain_a} &harr; {c.domain_b}</span>
                          </div>
                          <div style={{ fontSize: '10px', color: '#2d3748', lineHeight: '1.4' }}>{c.description}</div>
                        </div>
                        <div style={{ flexShrink: 0, textAlign: 'right' }}>
                          <div style={{ fontSize: '14px', fontWeight: '800', fontFamily: 'monospace', color: (c.strength || 0) >= 0.7 ? '#c53030' : (c.strength || 0) >= 0.4 ? '#dd6b20' : '#38a169' }}>
                            {((c.strength || 0) * 100).toFixed(0)}
                          </div>
                          <div style={{ fontSize: '7px', color: '#a0aec0' }}>STRENGTH</div>
                        </div>
                      </div>
                      {isExp && (
                        <div style={{ padding: '10px 14px 10px 22px', background: '#f8f9fa', borderBottom: '1px solid #e2e8f0' }}>
                          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '10px', marginBottom: '8px' }}>
                            <div><div style={{ fontSize: '7px', color: '#718096', textTransform: 'uppercase' }}>Strength</div><div style={{ fontSize: '13px', fontWeight: '700', fontFamily: 'monospace' }}>{((c.strength || 0) * 100).toFixed(1)}%</div></div>
                            <div><div style={{ fontSize: '7px', color: '#718096', textTransform: 'uppercase' }}>Confidence</div><div style={{ fontSize: '13px', fontWeight: '700', fontFamily: 'monospace' }}>{((c.confidence || 0) * 100).toFixed(1)}%</div></div>
                            <div><div style={{ fontSize: '7px', color: '#718096', textTransform: 'uppercase' }}>Domains</div><div style={{ fontSize: '10px', fontWeight: '600' }}>{c.domain_a} &harr; {c.domain_b}</div></div>
                            <div><div style={{ fontSize: '7px', color: '#718096', textTransform: 'uppercase' }}>Detected</div><div style={{ fontSize: '10px' }}>{c.created_at ? new Date(c.created_at).toLocaleDateString() : 'N/A'}</div></div>
                          </div>
                          <div style={{ display: 'flex', gap: '6px' }}>
                            <button onClick={() => navigate(`/country/${mlCountry}`)}
                              style={{ fontSize: '9px', padding: '4px 12px', border: '1px solid #e2e8f0', borderRadius: '3px', cursor: 'pointer', background: '#fff', color: '#2c5282', fontWeight: '600' }}>Country Profile</button>
                            <button onClick={() => navigate(`/explore?q=${encodeURIComponent((c.description || '').split(/[.—]/)[0].substring(0, 50))}`)}
                              style={{ fontSize: '9px', padding: '4px 12px', border: '1px solid #e2e8f0', borderRadius: '3px', cursor: 'pointer', background: '#fff', color: '#6b46c1', fontWeight: '600' }}>Explore in Depth</button>
                          </div>
                        </div>
                      )}
                    </div>
                    )
                  })}
                </div>

                {/* Country narrative intelligence (filtered, not same as dashboard) */}
                {(() => {
                  const cNarr = narratives.filter(n => (n.countries || []).includes(mlCountry))
                  const negNarr = cNarr.filter(n => (n.sentiment || 0) < -0.2)
                  const escNarr = cNarr.filter(n => n.status === 'escalating')
                  if (cNarr.length === 0) return null
                  return (
                  <div style={{ ...s.card, padding: '0', overflow: 'hidden' }}>
                    <div style={{ padding: '10px 16px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: '12px', fontWeight: '700', color: '#1a202c' }}>Narrative Intelligence</span>
                      <div style={{ display: 'flex', gap: '12px', fontSize: '10px' }}>
                        <span style={{ color: '#c53030', fontWeight: '700' }}>{negNarr.length} negative</span>
                        <span style={{ color: '#dd6b20', fontWeight: '700' }}>{escNarr.length} escalating</span>
                        <span style={{ color: '#718096', fontWeight: '600' }}>{cNarr.length} total</span>
                      </div>
                    </div>
                    <div style={{ padding: '0 16px 12px' }}>
                    {/* Sentiment distribution bar */}
                    {cNarr.length > 0 && (() => {
                      const neg = cNarr.filter(n => (n.sentiment || 0) < -0.2).length
                      const pos = cNarr.filter(n => (n.sentiment || 0) > 0.2).length
                      const neut = cNarr.length - neg - pos
                      return (
                        <div style={{ display: 'flex', height: '6px', borderRadius: '3px', overflow: 'hidden', margin: '8px 0' }}>
                          {neg > 0 && <div style={{ width: `${neg / cNarr.length * 100}%`, background: '#c53030' }} />}
                          {neut > 0 && <div style={{ width: `${neut / cNarr.length * 100}%`, background: '#a0aec0' }} />}
                          {pos > 0 && <div style={{ width: `${pos / cNarr.length * 100}%`, background: '#38a169' }} />}
                        </div>
                      )
                    })()}
                    {/* Category breakdown */}
                    <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap', marginBottom: '8px' }}>
                      {Object.entries(
                        cNarr.reduce((a, n) => { const c = n.category || 'general'; a[c] = (a[c] || 0) + 1; return a }, {})
                      ).sort((a, b) => b[1] - a[1]).map(([cat, count]) => (
                        <span key={cat} style={{ fontSize: '7px', padding: '2px 6px', borderRadius: '2px', background: '#f7fafc', color: '#4a5568', fontWeight: '600', textTransform: 'uppercase' }}>{cat} ({count})</span>
                      ))}
                    </div>
                    <div style={{ maxHeight: '300px', overflow: 'auto' }}>
                      {cNarr.sort((a, b) => {
                        if (a.status === 'escalating' && b.status !== 'escalating') return -1
                        if (b.status === 'escalating' && a.status !== 'escalating') return 1
                        return Math.abs(b.sentiment || 0) - Math.abs(a.sentiment || 0)
                      }).slice(0, 15).map((n, i) => (
                        <div key={i} style={{ padding: '5px 0', borderBottom: '1px solid #f7fafc' }}>
                          <div style={{ display: 'flex', gap: '4px', alignItems: 'center', marginBottom: '2px' }}>
                            {n.status === 'escalating' && <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', fontWeight: '700', background: '#fff5f5', color: '#c53030' }}>ESCALATING</span>}
                            <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#faf5ff', color: '#6b46c1', fontWeight: '600', textTransform: 'uppercase' }}>{n.category}</span>
                            <span style={{ fontSize: '8px', fontFamily: 'monospace', color: '#718096' }}>{n.article_count} articles</span>
                            {n.sentiment != null && (
                              <span style={{ fontSize: '8px', fontFamily: 'monospace', fontWeight: '700',
                                color: n.sentiment < -0.2 ? '#c53030' : n.sentiment > 0.2 ? '#276749' : '#718096',
                              }}>{n.sentiment > 0 ? '+' : ''}{n.sentiment.toFixed(2)}</span>
                            )}
                          </div>
                          <div style={{ fontSize: '10px', color: '#2d3748', lineHeight: '1.3' }}>{(n.narrative || '').substring(0, 140)}</div>
                        </div>
                      ))}
                    </div>
                    </div>
                  </div>
                  )
                })()}
              </div>
            )}

            {/* Global view when no country selected */}
            {!mlCountry && (
              <div>
                {/* Cross-Domain Semantic Patterns */}
                {(mlCrossDomain || []).length > 0 && (
                  <div style={{ ...s.card, marginBottom: '16px', padding: '0', overflow: 'hidden' }}>
                    <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                      <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Cross-Domain Semantic Patterns</span>
                      <span style={{ fontSize: '9px', color: '#cbd5e0' }}>Embedding-detected narrative parallels</span>
                      <span style={{ fontSize: '9px', color: '#a0aec0', marginLeft: 'auto' }}>{(mlCrossDomain || []).length} country pairs</span>
                    </div>
                    <div style={{ maxHeight: '380px', overflow: 'auto', padding: '8px 16px' }}>
                      {(mlCrossDomain || []).slice(0, 15).map((p, i) => (
                        <div key={i} style={{ padding: '10px 0', borderBottom: '1px solid #edf2f7' }}>
                          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', marginBottom: '4px' }}>
                            <span style={{ fontSize: '14px', fontWeight: '800', fontFamily: 'monospace', color: '#2c5282', cursor: 'pointer' }}
                              onClick={() => setMlCountry(p.countries[0])}>{p.countries[0]}</span>
                            <span style={{ fontSize: '10px', color: '#a0aec0' }}>&harr;</span>
                            <span style={{ fontSize: '14px', fontWeight: '800', fontFamily: 'monospace', color: '#6b46c1', cursor: 'pointer' }}
                              onClick={() => setMlCountry(p.countries[1])}>{p.countries[1]}</span>
                            <span style={{ fontSize: '11px', fontFamily: 'monospace', fontWeight: '800', padding: '2px 8px', borderRadius: '3px',
                              background: p.max_similarity >= 0.9 ? '#fff5f5' : p.max_similarity >= 0.8 ? '#fffff0' : '#f0fff4',
                              color: p.max_similarity >= 0.9 ? '#c53030' : p.max_similarity >= 0.8 ? '#dd6b20' : '#38a169',
                              border: `1px solid ${p.max_similarity >= 0.9 ? '#fc818180' : p.max_similarity >= 0.8 ? '#f6ad5580' : '#68d39180'}` }}>
                              {(p.max_similarity * 100).toFixed(0)}%
                            </span>
                            <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600' }}>{p.link_count} linked articles</span>
                            {(p.categories || []).slice(0, 3).map((cat, ci) => (
                              <span key={ci} style={{ fontSize: '8px', padding: '2px 6px', borderRadius: '3px', background: '#ebf8ff', color: '#2c5282', fontWeight: '700' }}>{cat}</span>
                            ))}
                          </div>
                          {(p.examples || []).slice(0, 2).map((ex, ei) => (
                            <div key={ei} style={{ display: 'flex', gap: '6px', fontSize: '9px', color: '#4a5568', marginLeft: '16px', marginTop: '3px' }}>
                              <span style={{ color: '#a0aec0', flexShrink: 0, fontFamily: 'monospace', fontWeight: '600' }}>{(ex.similarity * 100).toFixed(0)}%</span>
                              <span style={{ flex: 1 }}>{(ex.article_a?.title || '').substring(0, 70)}</span>
                              <span style={{ color: '#a0aec0', flexShrink: 0 }}>&harr;</span>
                              <span style={{ flex: 1 }}>{(ex.article_b?.title || '').substring(0, 70)}</span>
                            </div>
                          ))}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '14px' }}>
                {/* Cross-country dependency network */}
                {crossLinks.length > 0 && (
                <div style={{ ...s.card, padding: '0', overflow: 'hidden' }}>
                  <div style={{ padding: '8px 14px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '11px', fontWeight: '700', color: '#2d3748', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Bilateral Dependency Network</span>
                    <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600' }}>{crossLinks.length} links</span>
                  </div>
                  <svg viewBox="0 0 500 320" style={{ width: '100%', height: '300px' }}>
                    {(() => {
                      const nodes = {}
                      crossLinks.forEach(l => {
                        nodes[l.from] = (nodes[l.from] || 0) + 1
                        nodes[l.to] = (nodes[l.to] || 0) + 1
                      })
                      const sorted = Object.entries(nodes).sort((a, b) => b[1] - a[1]).slice(0, 16)
                      const positions = {}
                      const cx = 250, cy = 160, r = 120
                      sorted.forEach(([code], i) => {
                        const angle = (i / sorted.length) * Math.PI * 2 - Math.PI / 2
                        positions[code] = { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle), count: nodes[code] }
                      })
                      return (
                        <>
                          {crossLinks.filter(l => positions[l.from] && positions[l.to]).map((l, i) => (
                            <line key={i} x1={positions[l.from].x} y1={positions[l.from].y} x2={positions[l.to].x} y2={positions[l.to].y}
                              stroke={TC[l.type] || '#a0aec0'} strokeWidth={Math.max(1, (l.strength || 0) * 3)} opacity={0.4}
                              strokeDasharray={l.type === 'cascade_event' ? '4,2' : 'none'} />
                          ))}
                          {sorted.map(([code]) => {
                            const p = positions[code]
                            const sz = Math.max(14, Math.min(24, 10 + p.count * 3))
                            return (
                              <g key={code} style={{ cursor: 'pointer' }} onClick={() => setMlCountry(code)}>
                                <circle cx={p.x} cy={p.y} r={sz / 2} fill="#fff" stroke="#2c5282" strokeWidth={1.5} />
                                <text x={p.x} y={p.y + 1} textAnchor="middle" dominantBaseline="middle" fontSize={8} fontWeight="700" fill="#2c5282" fontFamily="monospace">{code}</text>
                              </g>
                            )
                          })}
                        </>
                      )
                    })()}
                  </svg>
                </div>
                )}

                {/* Anomaly Detection */}
                {(mlAnomalies || []).length > 0 && (
                <div style={{ ...s.card, padding: '0', overflow: 'hidden' }}>
                  <div style={{ padding: '8px 14px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '11px', fontWeight: '700', color: '#2d3748', textTransform: 'uppercase', letterSpacing: '0.5px' }}>ML Anomaly Detection</span>
                    <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600' }}>{(mlAnomalies || []).length} outliers</span>
                  </div>
                  <div style={{ maxHeight: '300px', overflow: 'auto', padding: '4px 14px' }}>
                    {(mlAnomalies || []).slice(0, 12).map((a, i) => (
                      <div key={i} style={{ padding: '8px 0', borderBottom: '1px solid #f7fafc', cursor: 'pointer' }}
                        onClick={() => setMlCountry(a.country)}>
                        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', marginBottom: '3px' }}>
                          <div style={{ width: '36px', height: '28px', borderRadius: '4px', display: 'flex', alignItems: 'center', justifyContent: 'center',
                            background: a.anomaly_score >= 0.8 ? '#c53030' : a.anomaly_score >= 0.6 ? '#dd6b20' : '#d69e2e' }}>
                            <span style={{ fontSize: '12px', fontWeight: '800', fontFamily: 'monospace', color: '#fff' }}>
                              {(a.anomaly_score * 100).toFixed(0)}
                            </span>
                          </div>
                          <span style={{ fontSize: '12px', fontWeight: '700', fontFamily: 'monospace', color: '#2c5282' }}>{a.country}</span>
                          {a.event_type && <span style={{ fontSize: '8px', padding: '2px 6px', borderRadius: '3px', background: '#fff5f5', color: '#c53030', fontWeight: '700' }}>{a.event_type}</span>}
                        </div>
                        <div style={{ fontSize: '10px', color: '#4a5568', lineHeight: '1.3', marginLeft: '44px' }}>
                          {(a.title || '').substring(0, 100)}
                        </div>
                        <div style={{ fontSize: '8px', color: '#a0aec0', marginLeft: '44px', marginTop: '2px' }}>
                          {(a.reasons || []).join(' | ')}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
                )}

                {/* Narrative convergence analysis */}
                <div style={{ ...s.card, padding: '0', overflow: 'hidden' }}>
                  <div style={{ padding: '8px 14px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '11px', fontWeight: '700', color: '#2d3748', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Narrative Convergence</span>
                    <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600' }}>{Object.keys(narrByCat).length} categories</span>
                  </div>
                  <div style={{ padding: '8px 14px' }}>
                    {Object.entries(narrByCat).sort((a, b) => b[1].articles - a[1].articles).map(([cat, d]) => {
                      const sentColor = d.avgSent < -0.4 ? '#c53030' : d.avgSent < -0.2 ? '#e38b29' : d.avgSent > 0.2 ? '#276749' : '#718096'
                      return (
                        <div key={cat} style={{ marginBottom: '8px' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2px' }}>
                            <span style={{ fontSize: '9px', fontWeight: '700', textTransform: 'uppercase', color: '#4a5568' }}>{cat}</span>
                            <div style={{ display: 'flex', gap: '8px', fontSize: '8px' }}>
                              <span style={{ color: '#718096' }}>{d.count} narratives</span>
                              <span style={{ color: '#718096' }}>{d.articles} articles</span>
                              {d.escalating > 0 && <span style={{ color: '#c53030', fontWeight: '700' }}>{d.escalating} escalating</span>}
                              <span style={{ fontFamily: 'monospace', fontWeight: '700', color: sentColor }}>
                                {d.avgSent > 0 ? '+' : ''}{d.avgSent.toFixed(2)}
                              </span>
                            </div>
                          </div>
                          <div style={{ display: 'flex', height: '18px', borderRadius: '3px', overflow: 'hidden', background: '#f7fafc' }}>
                            {d.items.sort((a, b) => (a.sentiment || 0) - (b.sentiment || 0)).slice(0, 20).map((n, j) => (
                              <div key={j} title={n.narrative} style={{
                                flex: n.article_count || 1,
                                background: (n.sentiment || 0) < -0.5 ? '#c53030' : (n.sentiment || 0) < -0.25 ? '#e38b29' : (n.sentiment || 0) > 0.25 ? '#276749' : (n.sentiment || 0) > 0.05 ? '#68d391' : '#a0aec0',
                                borderRight: '1px solid #fff',
                                opacity: n.status === 'escalating' ? 1 : 0.6,
                              }} />
                            ))}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                  <div style={{ display: 'flex', gap: '10px', fontSize: '7px', color: '#a0aec0', justifyContent: 'center', borderTop: '1px solid #f1f3f5', paddingTop: '6px' }}>
                    <span><span style={{ display: 'inline-block', width: 8, height: 8, background: '#c53030', borderRadius: '1px', marginRight: 3, verticalAlign: 'middle' }}></span>Very Negative</span>
                    <span><span style={{ display: 'inline-block', width: 8, height: 8, background: '#a0aec0', borderRadius: '1px', marginRight: 3, verticalAlign: 'middle' }}></span>Neutral</span>
                    <span><span style={{ display: 'inline-block', width: 8, height: 8, background: '#276749', borderRadius: '1px', marginRight: 3, verticalAlign: 'middle' }}></span>Positive</span>
                    <span style={{ marginLeft: 8 }}>Width = article volume | Opacity = escalating</span>
                  </div>
                </div>

                {/* Domain correlation strength */}
                <div style={{ ...s.card, padding: '0', overflow: 'hidden' }}>
                  <div style={{ padding: '8px 14px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0' }}>
                    <span style={{ fontSize: '11px', fontWeight: '700', color: '#2d3748', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Correlation Type Distribution</span>
                  </div>
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={allTypes.map(t => {
                      const items = corrs.filter(c => c.correlation_type === t)
                      return { name: (TL[t] || t).substring(0, 12), count: items.length, avgStrength: items.length > 0 ? Math.round(items.reduce((s, c) => s + (c.strength || 0), 0) / items.length * 100) : 0, fill: TC[t] || '#718096' }
                    }).sort((a, b) => b.count - a.count)} layout="vertical" margin={{ left: 80, right: 20, top: 5, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                      <XAxis type="number" tick={{ fontSize: 8 }} />
                      <YAxis type="category" dataKey="name" tick={{ fontSize: 8 }} width={75} />
                      <RTooltip contentStyle={{ fontSize: '10px', padding: '6px 10px', borderRadius: '4px', border: '1px solid #e2e8f0' }} />
                      <Bar dataKey="count" name="Count" radius={[0, 3, 3, 0]}>
                        {allTypes.map(t => <Cell key={t} fill={TC[t] || '#718096'} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                {/* Top entities from leader/business influence */}
                {(() => {
                  const entities = corrs.filter(c => ['leader_influence', 'business_influence', 'power_network'].includes(c.correlation_type))
                  if (entities.length === 0) return null
                  return (
                  <div style={{ ...s.card, padding: '0', overflow: 'hidden' }}>
                    <div style={{ padding: '8px 14px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: '11px', fontWeight: '700', color: '#2d3748', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Key Entity Intelligence</span>
                      <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600' }}>{entities.length} entities tracked</span>
                    </div>
                    <div style={{ maxHeight: '300px', overflow: 'auto', padding: '4px 14px' }}>
                      {entities.sort((a, b) => (b.strength || 0) - (a.strength || 0)).slice(0, 12).map((c, i) => {
                        const nameMatch = (c.description || '').match(/^(.+?)\s*[\(:]/)
                        const name = nameMatch ? nameMatch[1].trim() : (c.description || '').substring(0, 40)
                        const detailMatch = (c.description || '').match(/\((.+?)\)/)
                        const detail = detailMatch ? detailMatch[1] : ''
                        const mentionsMatch = (c.description || '').match(/(\d+)\s*(?:media\s+)?mentions/)
                        const sentMatch = (c.description || '').match(/sentiment\s*([-+]?[\d.]+)/)
                        return (
                          <div key={i} style={{ padding: '6px 0', borderBottom: '1px solid #f7fafc', display: 'flex', gap: '8px', alignItems: 'center', cursor: 'pointer' }}
                            onClick={() => setMlCountry(c.country_code)}>
                            <div style={{ width: '4px', height: '32px', borderRadius: '2px', background: TC[c.correlation_type] || '#718096' }} />
                            <div style={{ flex: 1 }}>
                              <div style={{ fontSize: '10px', fontWeight: '600', color: '#1a202c' }}>{name}</div>
                              <div style={{ display: 'flex', gap: '6px', fontSize: '8px', color: '#718096', marginTop: '1px' }}>
                                {detail && <span>{detail}</span>}
                                <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282' }}>{c.country_code}</span>
                                {mentionsMatch && <span>{mentionsMatch[1]} mentions</span>}
                                {sentMatch && <span style={{ color: parseFloat(sentMatch[1]) < -0.2 ? '#c53030' : '#718096' }}>sentiment {sentMatch[1]}</span>}
                              </div>
                            </div>
                            <div style={{ fontSize: '12px', fontWeight: '800', fontFamily: 'monospace', color: (c.strength || 0) >= 0.7 ? '#c53030' : '#dd6b20' }}>
                              {((c.strength || 0) * 100).toFixed(0)}
                            </div>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                  )
                })()}

                {/* Knowledge Graph — Entity Relationships */}
                {(mlEntityRels || []).length > 0 && (
                <div style={{ ...s.card, gridColumn: '1 / -1', padding: '0', overflow: 'hidden' }}>
                  <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Knowledge Graph</span>
                    <span style={{ fontSize: '9px', color: '#cbd5e0' }}>Entity co-occurrence relationships</span>
                    <span style={{ fontSize: '9px', color: '#a0aec0', marginLeft: 'auto' }}>{(mlEntityRels || []).length} relationships</span>
                  </div>
                  {(() => {
                    const rels = (mlEntityRels || []).slice(0, 80)
                    const nodes = {}
                    rels.forEach(r => {
                      const sKey = `${r.source.name}|${r.source.type}`
                      const tKey = `${r.target.name}|${r.target.type}`
                      if (!nodes[sKey]) nodes[sKey] = { name: r.source.name, type: r.source.type, country: r.source.country, degree: 0 }
                      if (!nodes[tKey]) nodes[tKey] = { name: r.target.name, type: r.target.type, country: r.target.country, degree: 0 }
                      nodes[sKey].degree++
                      nodes[tKey].degree++
                    })
                    const topNodes = Object.values(nodes).sort((a, b) => b.degree - a.degree).slice(0, 24)
                    const nodeSet = new Set(topNodes.map(n => `${n.name}|${n.type}`))
                    const visRels = rels.filter(r => nodeSet.has(`${r.source.name}|${r.source.type}`) && nodeSet.has(`${r.target.name}|${r.target.type}`))
                    const typeColors = { person: '#e53e3e', organization: '#3182ce', location: '#38a169', group: '#805ad5', event: '#dd6b20' }
                    const relColors = { affiliated_with: '#805ad5', employs: '#3182ce', associated_with: '#718096', cooperates_with: '#38a169', operates_in: '#dd6b20', member_of: '#e53e3e' }
                    const cx = 400, cy = 200, rad = 160
                    const posMap = {}
                    topNodes.forEach((n, i) => {
                      const angle = (i / topNodes.length) * Math.PI * 2 - Math.PI / 2
                      posMap[`${n.name}|${n.type}`] = { x: cx + rad * Math.cos(angle), y: cy + rad * Math.sin(angle) }
                    })
                    return (
                      <div style={{ display: 'flex', gap: '16px', padding: '12px 16px' }}>
                        <svg viewBox="0 0 800 400" style={{ width: '60%', height: '400px' }}>
                          {visRels.map((r, i) => {
                            const sPos = posMap[`${r.source.name}|${r.source.type}`]
                            const tPos = posMap[`${r.target.name}|${r.target.type}`]
                            if (!sPos || !tPos) return null
                            return <line key={i} x1={sPos.x} y1={sPos.y} x2={tPos.x} y2={tPos.y}
                              stroke={relColors[r.relationship_type] || '#a0aec0'} strokeWidth={Math.max(0.5, (r.strength || 0) * 3)} opacity={0.3} />
                          })}
                          {topNodes.map((n, i) => {
                            const p = posMap[`${n.name}|${n.type}`]
                            const sz = Math.max(8, Math.min(18, 6 + n.degree * 1.8))
                            return (
                              <g key={i} style={{ cursor: 'pointer' }} onClick={() => n.country && setMlCountry(n.country)}>
                                <circle cx={p.x} cy={p.y} r={sz} fill={typeColors[n.type] || '#718096'} opacity={0.85} stroke="#fff" strokeWidth={1.5} />
                                <text x={p.x} y={p.y + sz + 10} textAnchor="middle" fontSize={8} fontWeight="600" fill="#2d3748" fontFamily="system-ui">{n.name.substring(0, 18)}</text>
                              </g>
                            )
                          })}
                        </svg>
                        <div style={{ width: '40%', maxHeight: '400px', overflow: 'auto' }}>
                          <div style={{ fontSize: '11px', fontWeight: '700', color: '#2d3748', marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Top Relationships</div>
                          {visRels.slice(0, 20).map((r, i) => (
                            <div key={i} style={{ padding: '3px 0', borderBottom: '1px solid #f7fafc', fontSize: '9px' }}>
                              <span style={{ fontWeight: '600', color: typeColors[r.source.type] || '#4a5568' }}>{r.source.name.substring(0, 20)}</span>
                              <span style={{ color: '#a0aec0', margin: '0 4px', fontSize: '8px' }}>{r.relationship_type.replace(/_/g, ' ')}</span>
                              <span style={{ fontWeight: '600', color: typeColors[r.target.type] || '#4a5568' }}>{r.target.name.substring(0, 20)}</span>
                              <span style={{ float: 'right', fontFamily: 'monospace', fontWeight: '700', color: '#2c5282' }}>{((r.strength || 0) * 100).toFixed(0)}%</span>
                            </div>
                          ))}
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '10px', paddingTop: '6px', borderTop: '1px solid #e2e8f0' }}>
                            {Object.entries(typeColors).map(([t, c]) => (
                              <span key={t} style={{ display: 'flex', alignItems: 'center', gap: '3px', fontSize: '7px', color: '#718096' }}>
                                <span style={{ width: 8, height: 8, borderRadius: '50%', background: c, display: 'inline-block' }}></span>{t}
                              </span>
                            ))}
                          </div>
                        </div>
                      </div>
                    )
                  })()}
                </div>
                )}

                {/* Sanctions Impact */}
                {(sanctionsImpact || []).length > 0 && (
                <div style={{ ...s.card, gridColumn: '1 / -1', padding: '0', overflow: 'hidden' }}>
                  <div style={{ padding: '10px 20px', background: 'linear-gradient(135deg, #1a365d 0%, #2a4365 100%)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <span style={{ fontSize: '11px', fontWeight: '800', color: '#fff', textTransform: 'uppercase', letterSpacing: '2px' }}>Sanctions & Economic Impact</span>
                    <span style={{ fontSize: '9px', color: '#bee3f8' }}>Sanctions linked to economic indicators</span>
                    <span style={{ fontSize: '9px', color: '#90cdf4', marginLeft: 'auto' }}>{(sanctionsImpact || []).length} sanctioned entities</span>
                  </div>
                  <div style={{ padding: '12px 16px' }}>
                    <ResponsiveContainer width="100%" height={200}>
                      <BarChart data={(sanctionsImpact || []).slice(0, 20).map(s => ({
                        name: allCountries.find(c => c.code === s.country_code)?.name?.substring(0, 10) || s.country_code,
                        sanctions: s.sanction_count,
                        partners: s.trade_partners,
                      }))} margin={{ left: 10, right: 10, top: 5, bottom: 5 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                        <XAxis dataKey="name" tick={{ fontSize: 8, angle: -45 }} textAnchor="end" height={50} />
                        <YAxis tick={{ fontSize: 8 }} />
                        <RTooltip contentStyle={tooltipStyle} />
                        <Bar dataKey="sanctions" fill="#c53030" radius={[2, 2, 0, 0]} name="Sanctions" />
                        <Legend wrapperStyle={{ fontSize: '9px' }} />
                      </BarChart>
                    </ResponsiveContainer>
                    <div style={{ maxHeight: '250px', overflowY: 'auto', marginTop: '8px' }}>
                      {(sanctionsImpact || []).slice(0, 15).map((si, i) => {
                        const name = allCountries.find(c => c.code === si.country_code)?.name || si.country_code
                        const econ = si.economic_indicators || {}
                        return (
                          <div key={i} style={{ padding: '6px 8px', borderBottom: '1px solid #f7fafc', display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}
                            onClick={() => setMlCountry(si.country_code)}>
                            <span style={{ fontWeight: '700', fontSize: '10px', color: '#2d3748', minWidth: '80px' }}>{name}</span>
                            <span style={{ fontSize: '9px', fontFamily: 'monospace', color: '#c53030', fontWeight: '700', minWidth: '50px' }}>{si.sanction_count}</span>
                            <span style={{ fontSize: '8px', color: '#718096', flex: 1 }}>
                              {si.authorities?.slice(0, 3).join(', ')}
                            </span>
                            {econ['GDP growth (annual %)'] && (
                              <span style={{ fontSize: '8px', fontFamily: 'monospace', color: (econ['GDP growth (annual %)']?.value || 0) > 0 ? '#38a169' : '#e53e3e' }}>
                                GDP: {econ['GDP growth (annual %)']?.value?.toFixed(1)}%
                              </span>
                            )}
                            {econ['Inflation, consumer prices (annual %)'] && (
                              <span style={{ fontSize: '8px', fontFamily: 'monospace', color: '#dd6b20' }}>
                                Inf: {econ['Inflation, consumer prices (annual %)']?.value?.toFixed(1)}%
                              </span>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  </div>
                </div>
                )}
              </div>
              </div>
            )}
          </div>
          </>)}
        </div>
        )
      })()}

      {/* ═══════════ TAB 2: COMPARE ═══════════ */}
      {tab === 2 && (
        <div>
          <div style={{ ...s.card, marginBottom: '16px' }}>
            <div style={{ display: 'flex', gap: '16px', alignItems: 'flex-start' }}>
              <div style={{ flex: 1 }}>
                <div style={{ ...s.sectionTitle, marginBottom: '8px' }}>Compare Countries (select 2-6)</div>
                <CountryPicker countries={allCountries} selected={compareCountries} onChange={setCompareCountries} max={6} />
              </div>
              <button onClick={runCompare} disabled={compareLoading || compareCountries.length < 2}
                style={{ padding: '8px 24px', fontSize: '11px', fontWeight: '700', background: compareCountries.length < 2 ? '#a0aec0' : '#2c5282', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', marginTop: '20px' }}>
                {compareLoading ? 'LOADING...' : 'COMPARE'}
              </button>
            </div>
          </div>

          {compareData?.countries?.length > 0 && (() => {
            const cd = compareData.countries
            return (
              <div>
                {/* Risk Profile Comparison */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
                  <div style={s.card}>
                    <div style={s.sectionTitle}>Risk Profile Comparison</div>
                    <ResponsiveContainer width="100%" height={280}>
                      <BarChart data={['overall_risk', 'conflict_risk', 'economic_risk', 'cyber_risk', 'political_risk', 'civil_unrest_risk'].map(key => {
                        const row = { name: key.replace('_risk', '').replace('civil_unrest', 'unrest').replace('overall', 'OVERALL') }
                        cd.forEach((c, i) => { row[c.country.code] = c.profile?.[key] || 0 })
                        return row
                      })} layout="vertical" margin={{ left: 60, right: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                        <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 9 }} />
                        <YAxis type="category" dataKey="name" tick={{ fontSize: 9 }} width={60} />
                        <RTooltip contentStyle={tooltipStyle} />
                        {cd.map((c, i) => <Bar key={c.country.code} dataKey={c.country.code} fill={COMPARE_COLORS[i]} radius={[0, 2, 2, 0]} />)}
                        <Legend wrapperStyle={{ fontSize: '10px' }} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  {/* Economic Snapshot */}
                  <div style={s.card}>
                    <div style={s.sectionTitle}>Economic Snapshot</div>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '11px', marginTop: '8px' }}>
                      <thead><tr style={{ background: '#f8f9fa' }}>
                        <th style={s.th}>Metric</th>
                        {cd.map((c, i) => <th key={c.country.code} style={{ ...s.th, color: COMPARE_COLORS[i] }}>{c.country.code}</th>)}
                      </tr></thead>
                      <tbody>
                        {[
                          { label: 'GDP', key: 'gdp_current', fmt: fmtUsd },
                          { label: 'Inflation', key: 'inflation_latest', fmt: fmtPct },
                          { label: 'Debt/GDP', key: 'debt_to_gdp', fmt: fmtPct },
                          { label: 'Overall Risk', key: 'overall_risk', fmt: v => v?.toFixed(1) || '-' },
                          { label: 'Sanctions', key: null, fmt: null },
                          { label: 'Alliances', key: null, fmt: null },
                        ].map(row => (
                          <tr key={row.label} style={{ borderBottom: '1px solid #f1f3f5' }}>
                            <td style={{ ...s.td, textAlign: 'left', fontWeight: '600', color: '#4a5568' }}>{row.label}</td>
                            {cd.map(c => (
                              <td key={c.country.code} style={{ ...s.td, fontFamily: 'monospace', fontWeight: '600' }}>
                                {row.label === 'Sanctions' ? fmtNum(c.sanctions_count || 0)
                                  : row.label === 'Alliances' ? (c.alliances?.length || 0)
                                  : row.fmt ? row.fmt(c.profile?.[row.key]) : '-'}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Economic Indicators Comparison */}
                {cd.some(c => Object.keys(c.indicators || {}).length > 0) && (() => {
                  const allIndicators = {}
                  cd.forEach(c => {
                    Object.entries(c.indicators || {}).forEach(([code, data]) => {
                      if (!allIndicators[code]) allIndicators[code] = { name: data.name, code }
                    })
                  })
                  const indList = Object.values(allIndicators)
                  return (
                  <div style={{ ...s.card, marginBottom: '16px' }}>
                    <div style={s.sectionTitle}>Economic Indicators (10yr)</div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(350px, 1fr))', gap: '12px', marginTop: '8px' }}>
                      {indList.map(ind => {
                        const chartData = []
                        const allYears = new Set()
                        cd.forEach(c => {
                          (c.indicators?.[ind.code]?.data || []).forEach(d => allYears.add(d.year))
                        })
                        Array.from(allYears).sort().forEach(year => {
                          const point = { year }
                          cd.forEach(c => {
                            const dp = (c.indicators?.[ind.code]?.data || []).find(d => d.year === year)
                            point[c.country.code] = dp?.value ?? null
                          })
                          chartData.push(point)
                        })
                        return (
                        <div key={ind.code}>
                          <div style={{ fontSize: '10px', fontWeight: '600', color: '#4a5568', marginBottom: '4px' }}>{ind.name}</div>
                          <ResponsiveContainer width="100%" height={160}>
                            <LineChart data={chartData} margin={{ left: 10, right: 10, top: 5, bottom: 5 }}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                              <XAxis dataKey="year" tick={{ fontSize: 8 }} />
                              <YAxis tick={{ fontSize: 8 }} />
                              <RTooltip contentStyle={tooltipStyle} />
                              {cd.map((c, i) => (
                                <Line key={c.country.code} type="monotone" dataKey={c.country.code} stroke={COMPARE_COLORS[i]}
                                  strokeWidth={2} dot={{ r: 2 }} connectNulls name={c.country.code} />
                              ))}
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                        )
                      })}
                    </div>
                  </div>
                  )
                })()}

                {/* Market Performance */}
                {cd.some(c => c.market?.length > 0) && (
                  <div style={{ ...s.card, marginBottom: '16px' }}>
                    <div style={s.sectionTitle}>Market Performance (90d)</div>
                    <ResponsiveContainer width="100%" height={280}>
                      <LineChart margin={{ top: 10, right: 20, left: 10, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                        <XAxis dataKey="date" tick={{ fontSize: 8 }} tickFormatter={v => v?.slice(5, 10)} allowDuplicatedCategory={false} />
                        <YAxis tick={{ fontSize: 9 }} />
                        <RTooltip contentStyle={tooltipStyle} />
                        <Legend wrapperStyle={{ fontSize: '10px' }} />
                        {cd.filter(c => c.market?.length > 0).map((c, i) => (
                          <Line key={c.country.code} data={c.market.map(m => ({ date: m.date, [c.country.code]: m.close }))}
                            type="monotone" dataKey={c.country.code} stroke={COMPARE_COLORS[i]} strokeWidth={1.5} dot={false}
                            name={`${c.country.code} ${c.market[0]?.index || ''}`} />
                        ))}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {/* Trade & Alliances */}
                <div style={{ display: 'grid', gridTemplateColumns: `repeat(${Math.min(cd.length, 3)}, 1fr)`, gap: '16px' }}>
                  {cd.map((c, i) => (
                    <div key={c.country.code} style={{ ...s.card, borderTop: `3px solid ${COMPARE_COLORS[i]}` }}>
                      <div style={{ ...s.sectionTitle, color: COMPARE_COLORS[i] }}>{c.country.name}</div>
                      {c.trade?.length > 0 && (
                        <div style={{ marginTop: '8px' }}>
                          <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '4px' }}>TOP TRADE PARTNERS</div>
                          {c.trade.slice(0, 5).map(t => (
                            <div key={t.partner} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '3px 0', fontSize: '10px' }}>
                              <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', width: '28px' }}>{t.partner}</span>
                              <div style={{ flex: 1, height: '4px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                                <div style={{ height: '100%', width: `${Math.min(100, (t.total / (c.trade[0]?.total || 1)) * 100)}%`, background: COMPARE_COLORS[i], borderRadius: '2px' }} />
                              </div>
                              <span style={{ fontFamily: 'monospace', fontSize: '9px', color: '#718096' }}>{fmtUsd(t.total)}</span>
                            </div>
                          ))}
                        </div>
                      )}
                      {c.alliances?.length > 0 && (
                        <div style={{ marginTop: '8px' }}>
                          <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '4px' }}>ALLIANCES</div>
                          {c.alliances.slice(0, 5).map((a, ai) => (
                            <div key={ai} style={{ fontSize: '10px', padding: '2px 0', color: '#4a5568' }}>
                              {a.alliance || a.alliance_name} <span style={{ color: '#a0aec0' }}>({a.type || a.alliance_type})</span>
                              {a.partner && <span style={{ fontSize: '8px', color: '#718096', marginLeft: '4px' }}>w/ {a.partner}</span>}
                            </div>
                          ))}
                        </div>
                      )}
                      {c.conflicts?.length > 0 && (
                        <div style={{ marginTop: '8px' }}>
                          <div style={{ fontSize: '9px', color: '#c53030', fontWeight: '600', marginBottom: '4px' }}>CONFLICTS</div>
                          {c.conflicts.map((cf, ci) => (
                            <div key={ci} style={{ fontSize: '10px', padding: '2px 0', color: '#4a5568' }}>{cf.name} ({cf.status})</div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )
          })()}

          {!compareData && !compareLoading && (
            <div style={{ textAlign: 'center', padding: '40px', color: '#a0aec0', fontSize: '12px' }}>
              Select 2 or more countries above and click Compare to see side-by-side analysis
            </div>
          )}

          {/* Economic Indicator Explorer — uses compare countries when set */}
          <div style={{ ...s.card, marginTop: '16px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
              <span style={s.sectionTitle}>Economic Indicator Explorer</span>
              {compareCountries.length > 0 && (
                <span style={{ fontSize: '9px', color: '#718096' }}>Using compare countries: {compareCountries.join(', ')}</span>
              )}
            </div>
            <div style={{ display: 'flex', gap: '12px', alignItems: 'flex-end', flexWrap: 'wrap' }}>
              <div>
                <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '4px' }}>INDICATOR</div>
                <select value={econIndicator} onChange={e => setEconIndicator(e.target.value)}
                  style={{ padding: '4px 8px', fontSize: '11px', border: '1px solid #e2e8f0', borderRadius: '3px' }}>
                  {INDICATORS.map(ind => <option key={ind.code} value={ind.code}>{ind.name}</option>)}
                </select>
              </div>
              {compareCountries.length === 0 && (<>
                <div>
                  <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '4px' }}>REGION</div>
                  <select value={econRegion} onChange={e => setEconRegion(e.target.value)}
                    style={{ padding: '4px 8px', fontSize: '11px', border: '1px solid #e2e8f0', borderRadius: '3px' }}>
                    <option value="all">Top by risk score</option>
                    {Object.keys(REGIONS).map(r => <option key={r} value={r}>{r}</option>)}
                  </select>
                </div>
                <div style={{ flex: 1, minWidth: '200px' }}>
                  <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '4px' }}>COUNTRIES (up to 10)</div>
                  <CountryPicker countries={allCountries} selected={econCountries} onChange={setEconCountries} max={10} />
                </div>
              </>)}
              <button onClick={runEcon} disabled={econLoading}
                style={{ padding: '6px 16px', fontSize: '11px', fontWeight: '700', background: econLoading ? '#a0aec0' : '#2c5282', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer' }}>
                {econLoading ? 'LOADING...' : 'UPDATE'}
              </button>
            </div>
          </div>

          {econData?.series?.length > 0 && (
            <div>
              <div style={{ ...s.card, marginTop: '12px' }}>
                <div style={s.cardHead}>
                  <span style={s.sectionTitle}>{INDICATORS.find(i => i.code === econIndicator)?.name || econIndicator} — Time Series</span>
                  <span style={s.muted}>{econData.series.length} countries</span>
                </div>
                <ResponsiveContainer width="100%" height={320}>
                  <LineChart data={econChartData} margin={{ top: 10, right: 20, left: 10, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                    <XAxis dataKey="year" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 9 }} />
                    <RTooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: '10px' }} />
                    {econData.series.map((s2, i) => (
                      <Line key={s2.country_code} type="monotone" dataKey={s2.country_code} stroke={COMPARE_COLORS[i % COMPARE_COLORS.length]}
                        strokeWidth={2} dot={{ r: 3 }} name={s2.country_name} connectNulls />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <div style={{ ...s.card, marginTop: '12px' }}>
                <div style={s.sectionTitle}>Latest Values</div>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '11px', marginTop: '8px' }}>
                  <thead><tr style={{ background: '#f8f9fa' }}>
                    <th style={{ ...s.th, textAlign: 'left' }}>Country</th>
                    <th style={s.th}>Latest Value</th>
                    <th style={s.th}>Year</th>
                    <th style={s.th}>Trend (5yr)</th>
                  </tr></thead>
                  <tbody>
                    {econData.series.map((sr, i) => {
                      const latest = sr.data?.[sr.data.length - 1]
                      const prev = sr.data?.length > 5 ? sr.data[sr.data.length - 6] : sr.data?.[0]
                      const trend = latest && prev ? latest.value - prev.value : null
                      const indFmt = INDICATORS.find(ind => ind.code === econIndicator)?.fmt || fmtNum
                      return (
                        <tr key={sr.country_code} style={{ borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                          onClick={() => navigate(`/country/${sr.country_code}`)}>
                          <td style={{ ...s.td, textAlign: 'left', fontWeight: '600' }}>
                            <span style={{ color: COMPARE_COLORS[i % COMPARE_COLORS.length], marginRight: '6px' }}>|</span>
                            {sr.country_name}
                          </td>
                          <td style={{ ...s.td, fontFamily: 'monospace', fontWeight: '700' }}>{latest ? indFmt(latest.value) : '-'}</td>
                          <td style={{ ...s.td, fontFamily: 'monospace', color: '#a0aec0' }}>{latest?.year || '-'}</td>
                          <td style={{ ...s.td, fontFamily: 'monospace', fontWeight: '600', color: trend > 0 ? '#38a169' : trend < 0 ? '#c53030' : '#718096' }}>
                            {trend != null ? `${trend > 0 ? '+' : ''}${trend.toFixed(1)}` : '-'}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ═══════════ TAB 3: SECURITY ═══════════ */}
      {tab === 3 && (
        <div>
          <div style={s.statStrip}>
            {[
              { label: 'Total Conflicts', value: conflicts.length, color: '#1a202c' },
              { label: 'Active Combat', value: conflicts.filter(c => c.status === 'active_combat').length, color: '#c53030' },
              { label: 'Escalating', value: escalatingConflicts, color: '#e53e3e' },
              { label: 'Ceasefire', value: conflicts.filter(c => c.status === 'ceasefire').length, color: '#2c5282' },
              { label: 'Total Fatalities', value: conflicts.reduce((s2, c) => s2 + (c.fatalities || 0), 0), color: '#c53030' },
              { label: 'Total Displaced', value: conflicts.reduce((s2, c) => s2 + (c.displaced || 0), 0), color: '#dd6b20' },
              { label: 'Cyber Threats', value: cyberStats?.total_7d || 0, color: '#6b46c1' },
              { label: 'APT Groups', value: cyberStats?.apt_groups || 0, color: '#2c5282' },
            ].map(item => (
              <div key={item.label} style={s.statCell}>
                <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '16px', fontWeight: '700', color: item.color }}>{fmtNum(item.value)}</div>
                <div style={s.statLabel}>{item.label}</div>
              </div>
            ))}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
            {/* Conflicts */}
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Active Conflict Zones</span>
                <div style={{ display: 'flex', gap: '4px' }}>
                  {['fatalities', 'displaced', 'trend', 'intensity'].map(k => (
                    <button key={k} onClick={() => setConflictSort(k)}
                      style={{ ...s.filterBtn, ...(conflictSort === k ? { background: '#ebf8ff', color: '#2c5282', borderColor: '#90cdf4' } : {}) }}>
                      {k.toUpperCase()}
                    </button>
                  ))}
                </div>
              </div>
              <div style={{ maxHeight: '500px', overflow: 'auto' }}>
                {sortedConflicts.map(c => {
                  const tColor = trendColors[c.trend] || '#718096'
                  return (
                    <div key={c.id} style={{ padding: '8px 0', borderBottom: '1px solid #f1f3f5', cursor: 'pointer' }}
                      onClick={() => navigate('/conflicts')}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '3px' }}>
                        <span style={{ fontSize: '8px', fontWeight: '700', padding: '2px 6px', borderRadius: '2px', textTransform: 'uppercase',
                          background: c.status === 'active_combat' ? '#fff5f5' : c.status === 'ceasefire' ? '#ebf8ff' : '#fffff0',
                          color: c.status === 'active_combat' ? '#c53030' : c.status === 'ceasefire' ? '#2c5282' : '#975a16',
                        }}>{(c.status || '').replace(/_/g, ' ')}</span>
                        <span style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c', flex: 1 }}>{c.name}</span>
                        <span style={{ fontSize: '14px', color: tColor, fontWeight: '700' }}>{c.trend === 'escalating' ? '↑' : c.trend === 'stable' ? '→' : '■'}</span>
                      </div>
                      <div style={{ display: 'flex', gap: '12px', fontSize: '10px', color: '#718096' }}>
                        <span>Fatalities: <span style={{ color: '#c53030', fontFamily: 'monospace', fontWeight: '600' }}>{fmtNum(c.fatalities)}</span></span>
                        <span>Displaced: <span style={{ color: '#dd6b20', fontFamily: 'monospace', fontWeight: '600' }}>{fmtNum(c.displaced)}</span></span>
                        {c.intensity != null && <span>Intensity: <span style={{ fontFamily: 'monospace', fontWeight: '600' }}>{c.intensity.toFixed(2)}</span></span>}
                      </div>
                      {c.countries && <div style={{ display: 'flex', gap: '4px', marginTop: '3px' }}>
                        {(Array.isArray(c.countries) ? c.countries : [c.primary_country]).filter(Boolean).map(code => (
                          <span key={code} style={{ fontSize: '9px', fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                            onClick={e => { e.stopPropagation(); navigate(`/country/${code}`) }}>{code}</span>
                        ))}
                      </div>}
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Cyber */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div style={s.card}>
                <div style={s.sectionTitle}>Threat Actor Attribution</div>
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={attributionData.slice(0, 10)} margin={{ left: 10, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                    <XAxis dataKey="country" tick={{ fontSize: 10, fontWeight: '600' }} />
                    <YAxis tick={{ fontSize: 9 }} />
                    <RTooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="count" fill="#2c5282" radius={[2, 2, 0, 0]}>
                      {attributionData.slice(0, 10).map((entry, i) => (
                        <Cell key={i} fill={entry.country === 'CHN' ? '#c53030' : entry.country === 'RUS' ? '#dd6b20' : entry.country === 'IRN' ? '#975a16' : entry.country === 'PRK' ? '#6b46c1' : '#2c5282'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div style={s.card}>
                <div style={s.sectionTitle}>Threat Types</div>
                {(cyberStats?.by_type || []).slice(0, 6).map(t => {
                  const total = cyberStats?.total || 1
                  const pct = ((t.count / total) * 100).toFixed(1)
                  return (
                    <div key={t.type} style={{ marginBottom: '8px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10px', marginBottom: '2px' }}>
                        <span style={{ fontWeight: '600', color: '#1a202c', textTransform: 'capitalize' }}>{t.type}</span>
                        <span style={{ fontFamily: 'monospace', color: '#718096' }}>{fmtNum(t.count)} ({pct}%)</span>
                      </div>
                      <div style={{ height: '6px', background: '#f1f3f5', borderRadius: '3px', overflow: 'hidden' }}>
                        <div style={{ height: '100%', width: `${Math.min(pct, 100)}%`, background: '#6b46c1', borderRadius: '3px' }} />
                      </div>
                    </div>
                  )
                })}
              </div>

              <div style={s.card}>
                <div style={s.sectionTitle}>Top Actors</div>
                <div style={{ maxHeight: '200px', overflow: 'auto' }}>
                  {cyberActors.filter(a => a.country).slice(0, 15).map((a, i) => (
                    <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '3px 0', borderBottom: '1px solid #f7fafc' }}>
                      <span style={{ fontFamily: 'monospace', fontSize: '9px', fontWeight: '700', color: '#2c5282', width: '28px' }}>{a.country}</span>
                      <span style={{ fontSize: '10px', color: '#1a202c', flex: 1 }}>{a.name}</span>
                      <span style={{ fontSize: '8px', color: '#a0aec0' }}>{a.type || 'apt'}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Cyber Risk by Country */}
          {cyberRisk && cyberRisk.length > 0 && (
            <div style={{ ...s.card, marginTop: '16px' }}>
              <div style={{ background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', margin: '-14px -16px 14px -16px', padding: '12px 16px', borderRadius: '4px 4px 0 0' }}>
                <div style={{ fontSize: '11px', fontWeight: '700', color: '#fff', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Cyber Risk by Country</div>
                <div style={{ fontSize: '9px', color: '#cbd5e0', marginTop: '2px' }}>{cyberRisk.length} countries assessed — threat volume, severity, sector exposure, attribution</div>
              </div>
              <ResponsiveContainer width="100%" height={Math.max(300, Math.min(cyberRisk.length, 20) * 28 + 40)}>
                <BarChart data={cyberRisk.slice(0, 20).map(c => ({
                  name: c.country_code,
                  risk: Math.round((c.risk_score || 0) * 100),
                  source: c.source_threats || 0,
                  target: c.target_threats || 0,
                }))} layout="vertical" margin={{ left: 40, right: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                  <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 9 }} />
                  <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fontWeight: '700' }} width={40} />
                  <RTooltip contentStyle={tooltipStyle} formatter={(v, name) => [`${v}${name === 'risk' ? '%' : ''}`, name === 'risk' ? 'Risk Score' : name === 'source' ? 'Source Threats' : 'Target Threats']} />
                  <Legend wrapperStyle={{ fontSize: '9px' }} />
                  <Bar dataKey="risk" fill="#c53030" name="Risk Score" radius={[0, 2, 2, 0]} />
                </BarChart>
              </ResponsiveContainer>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '8px', marginTop: '12px' }}>
                {cyberRisk.slice(0, 12).map(c => (
                  <div key={c.country_code} style={{ padding: '8px 10px', border: '1px solid #e2e8f0', borderRadius: '4px', borderLeft: `3px solid ${(c.risk_score || 0) >= 0.5 ? '#c53030' : (c.risk_score || 0) >= 0.3 ? '#dd6b20' : '#38a169'}` }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                      <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                        onClick={() => navigate(`/country/${c.country_code}`)}>{c.country_code}</span>
                      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '14px', fontWeight: '800', color: (c.risk_score || 0) >= 0.5 ? '#c53030' : (c.risk_score || 0) >= 0.3 ? '#dd6b20' : '#38a169' }}>
                        {Math.round((c.risk_score || 0) * 100)}
                      </span>
                    </div>
                    <div style={{ fontSize: '9px', color: '#718096', display: 'flex', gap: '8px' }}>
                      <span>{c.total_threats || 0} threats</span>
                      <span>{c.attribution_groups || 0} groups</span>
                    </div>
                    {c.top_actors?.length > 0 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px', marginTop: '4px' }}>
                        {c.top_actors.slice(0, 3).map((a, i) => (
                          <span key={i} style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282', fontWeight: '600' }}>{a}</span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Threat Landscape */}
          {threatLandscape && (threatLandscape.active_groups?.length > 0 || threatLandscape.threat_summary?.length > 0) && (
            <div style={{ ...s.card, marginTop: '16px' }}>
              <div style={{ background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', margin: '-14px -16px 14px -16px', padding: '12px 16px', borderRadius: '4px 4px 0 0' }}>
                <div style={{ fontSize: '11px', fontWeight: '700', color: '#fff', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Threat Landscape</div>
                <div style={{ fontSize: '9px', color: '#cbd5e0', marginTop: '2px' }}>Active threat groups, severity distribution, and sector targeting</div>
              </div>

              {/* Severity distribution strip */}
              {threatLandscape.severity_distribution && Object.keys(threatLandscape.severity_distribution).length > 0 && (
                <div style={{ display: 'flex', gap: '1px', background: '#e2e8f0', borderRadius: '4px', overflow: 'hidden', marginBottom: '16px' }}>
                  {[
                    { key: 'critical', label: 'Critical', color: '#c53030' },
                    { key: 'high', label: 'High', color: '#dd6b20' },
                    { key: 'medium', label: 'Medium', color: '#d69e2e' },
                    { key: 'low', label: 'Low', color: '#38a169' },
                  ].map(sev => (
                    <div key={sev.key} style={{ flex: 1, background: '#fff', padding: '10px 12px', textAlign: 'center' }}>
                      <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '700', color: sev.color }}>
                        {fmtNum(threatLandscape.severity_distribution[sev.key] || 0)}
                      </div>
                      <div style={{ fontSize: '8px', fontWeight: '600', color: '#a0aec0', textTransform: 'uppercase' }}>{sev.label}</div>
                    </div>
                  ))}
                </div>
              )}

              {/* Active groups */}
              {threatLandscape.active_groups?.length > 0 && (
                <div style={{ marginBottom: '16px' }}>
                  <div style={{ ...s.sectionTitle, marginBottom: '8px' }}>Active Threat Groups</div>
                  <div style={{ maxHeight: '400px', overflow: 'auto' }}>
                    {threatLandscape.active_groups.slice(0, 20).map((g, i) => (
                      <div key={i} style={{ padding: '8px 10px', borderBottom: '1px solid #f1f3f5', display: 'flex', gap: '10px', alignItems: 'flex-start' }}>
                        <div style={{ minWidth: '100px' }}>
                          <div style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c' }}>{g.actor}</div>
                          <div style={{ display: 'flex', gap: '4px', marginTop: '2px' }}>
                            {g.country_code && <span style={{ fontSize: '8px', fontFamily: 'monospace', fontWeight: '700', color: '#2c5282' }}>{g.country_code}</span>}
                            {g.motivation && <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#f7fafc', color: '#718096' }}>{g.motivation}</span>}
                          </div>
                        </div>
                        <div style={{ flex: 1 }}>
                          <div style={{ display: 'flex', gap: '8px', fontSize: '9px', color: '#718096', marginBottom: '4px' }}>
                            <span>{g.observed_threats} threats</span>
                            <span style={{ color: g.avg_severity >= 0.7 ? '#c53030' : g.avg_severity >= 0.4 ? '#dd6b20' : '#38a169' }}>
                              severity {(g.avg_severity * 10).toFixed(1)}
                            </span>
                            {g.last_seen && <span>last seen {g.last_seen.split('T')[0]}</span>}
                          </div>
                          {g.ttps?.length > 0 && (
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px' }}>
                              {g.ttps.slice(0, 8).map((ttp, j) => (
                                <span key={j} style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#fff5f5', color: '#c53030', fontFamily: 'monospace' }}>{ttp}</span>
                              ))}
                              {g.ttps.length > 8 && <span style={{ fontSize: '7px', color: '#a0aec0' }}>+{g.ttps.length - 8}</span>}
                            </div>
                          )}
                        </div>
                        {g.target_sectors?.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px', maxWidth: '120px' }}>
                            {g.target_sectors.slice(0, 4).map((sec, j) => (
                              <span key={j} style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282' }}>{sec}</span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Sector Risk Matrix */}
              {threatLandscape.sector_risk_matrix?.length > 0 && (
                <div>
                  <div style={{ ...s.sectionTitle, marginBottom: '8px' }}>Sector Risk Matrix</div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', gap: '8px' }}>
                    {threatLandscape.sector_risk_matrix.slice(0, 12).map((sec, i) => (
                      <div key={i} style={{ padding: '8px 10px', border: '1px solid #e2e8f0', borderRadius: '4px', borderLeft: `3px solid ${sec.is_critical ? '#c53030' : '#2c5282'}` }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                          <span style={{ fontSize: '10px', fontWeight: '700', color: '#1a202c', textTransform: 'capitalize' }}>{sec.sector}</span>
                          {sec.is_critical && <span style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#fff5f5', color: '#c53030', fontWeight: '700' }}>CRITICAL</span>}
                        </div>
                        <div style={{ fontSize: '9px', color: '#718096' }}>
                          <span style={{ fontFamily: 'monospace', fontWeight: '600' }}>{sec.total_threats}</span> threats, avg severity <span style={{ fontFamily: 'monospace', fontWeight: '600', color: sec.avg_severity >= 0.7 ? '#c53030' : '#1a202c' }}>{(sec.avg_severity * 10).toFixed(1)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Known Exploited Vulnerabilities (CISA KEV) */}
          {kevVulns && kevVulns.length > 0 && (
            <div style={{ ...s.card, marginTop: '16px' }}>
              <div style={{ background: 'linear-gradient(135deg, #c53030 0%, #9b2c2c 100%)', margin: '-14px -16px 14px -16px', padding: '12px 16px', borderRadius: '4px 4px 0 0' }}>
                <div style={{ fontSize: '11px', fontWeight: '700', color: '#fff', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Known Exploited Vulnerabilities</div>
                <div style={{ fontSize: '9px', color: '#feb2b2', marginTop: '2px' }}>CISA KEV — {kevVulns.length} actively exploited vulnerabilities tracked</div>
              </div>
              <div style={{ maxHeight: '400px', overflow: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '9px' }}>
                  <thead style={{ position: 'sticky', top: 0, zIndex: 2 }}>
                    <tr>
                      {['CVE', 'Vendor', 'Product', 'Vulnerability', 'Date Added', 'Due Date'].map(h => (
                        <th key={h} style={{ padding: '6px 8px', textAlign: 'left', fontSize: '8px', fontWeight: '700', color: '#4a5568', borderBottom: '2px solid #e2e8f0', textTransform: 'uppercase', background: '#fff' }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {kevVulns.slice(0, 30).map((v, i) => (
                      <tr key={i} onMouseOver={e => e.currentTarget.style.background = '#fff5f5'} onMouseOut={e => e.currentTarget.style.background = 'transparent'}>
                        <td style={{ padding: '5px 8px', borderBottom: '1px solid #f7fafc', fontFamily: 'monospace', fontWeight: '700', color: '#c53030' }}>{v.cve_id || v.cveID}</td>
                        <td style={{ padding: '5px 8px', borderBottom: '1px solid #f7fafc', fontWeight: '600', color: '#2d3748' }}>{v.vendor || v.vendorProject}</td>
                        <td style={{ padding: '5px 8px', borderBottom: '1px solid #f7fafc', color: '#4a5568' }}>{v.product}</td>
                        <td style={{ padding: '5px 8px', borderBottom: '1px solid #f7fafc', color: '#4a5568', maxWidth: '300px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{v.vulnerability_name || v.vulnerabilityName || ''}</td>
                        <td style={{ padding: '5px 8px', borderBottom: '1px solid #f7fafc', fontFamily: 'monospace', color: '#718096', whiteSpace: 'nowrap' }}>{(v.date_added || v.dateAdded || '').split('T')[0]}</td>
                        <td style={{ padding: '5px 8px', borderBottom: '1px solid #f7fafc', fontFamily: 'monospace', color: '#718096', whiteSpace: 'nowrap' }}>{(v.due_date || v.dueDate || '').split('T')[0]}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Attack Campaign Clusters */}
          {attackCampaigns && attackCampaigns.length > 0 && (
            <div style={{ ...s.card, marginTop: '16px' }}>
              <div style={{ background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', margin: '-14px -16px 14px -16px', padding: '12px 16px', borderRadius: '4px 4px 0 0' }}>
                <div style={{ fontSize: '11px', fontWeight: '700', color: '#fff', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Attack Campaign Clusters</div>
                <div style={{ fontSize: '9px', color: '#cbd5e0', marginTop: '2px' }}>{attackCampaigns.length} campaigns identified via TTP Jaccard similarity</div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: '10px' }}>
                {attackCampaigns.slice(0, 8).map((camp, i) => (
                  <div key={i} style={{ padding: '10px 12px', border: '1px solid #e2e8f0', borderRadius: '4px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                      <span style={{ fontSize: '10px', fontWeight: '700', color: '#1a202c' }}>{camp.campaign_name || `Campaign ${i + 1}`}</span>
                      <span style={{ fontSize: '9px', fontFamily: 'monospace', color: '#718096' }}>{camp.members?.length || 0} actors</span>
                    </div>
                    {camp.members?.length > 0 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginBottom: '6px' }}>
                        {camp.members.map((m, j) => (
                          <span key={j} style={{ fontSize: '9px', padding: '2px 6px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282', fontWeight: '600' }}>
                            {m.name || m}{m.country ? ` (${m.country})` : ''}
                          </span>
                        ))}
                      </div>
                    )}
                    {camp.shared_ttps?.length > 0 && (
                      <div>
                        <div style={{ fontSize: '8px', color: '#718096', marginBottom: '3px', fontWeight: '600' }}>SHARED TTPs</div>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px' }}>
                          {camp.shared_ttps.slice(0, 10).map((ttp, j) => (
                            <span key={j} style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#fff5f5', color: '#c53030', fontFamily: 'monospace' }}>{ttp}</span>
                          ))}
                          {camp.shared_ttps.length > 10 && <span style={{ fontSize: '7px', color: '#a0aec0' }}>+{camp.shared_ttps.length - 10}</span>}
                        </div>
                      </div>
                    )}
                    {camp.target_sectors?.length > 0 && (
                      <div style={{ marginTop: '4px', display: 'flex', flexWrap: 'wrap', gap: '3px' }}>
                        {camp.target_sectors.slice(0, 5).map((sec, j) => (
                          <span key={j} style={{ fontSize: '7px', padding: '1px 4px', borderRadius: '2px', background: '#f0fff4', color: '#276749' }}>{sec}</span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ═══════════ TAB 6: POLICY ═══════════ */}
      {tab === 5 && (() => { try {
        if (policyLoading) return <div style={{ padding: '40px', textAlign: 'center', color: '#718096' }}>Loading policy data...</div>
        if (!policyData) return <div style={{ padding: '40px', textAlign: 'center', color: '#718096' }}>No policy data loaded</div>

        const POLICY_COLORS = {
          sanctions: '#c53030', sanction: '#c53030', tariff: '#dd6b20', trade_agreement: '#38a169', diplomatic: '#2c5282',
          ceasefire: '#6b46c1', alliance: '#2c7a7b', legislation: '#975a16', defense_pact: '#1a365d',
          policy: '#718096', treaty: '#553c9a', peace_agreement: '#276749', arms_deal: '#9b2c2c',
          embargo: '#e53e3e', aid_package: '#38a169', military_aid: '#2d3748', export_control: '#c05621',
          regulation: '#4a5568', executive_order: '#2b6cb0', immigration_policy: '#b7791f',
          fiscal_policy: '#285e61', monetary_policy: '#44337a', defense: '#1a365d',
        }
        const typeLabel = t => (t || 'policy').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
        const d = policyData
        const typeSummary = d.type_summary || {}
        const typeChartData = Object.entries(typeSummary)
          .sort((a, b) => (b[1]?.total || 0) - (a[1]?.total || 0))
          .slice(0, 12)
          .map(([k, v]) => ({ name: typeLabel(k), value: v?.total || 0, key: k }))

        const timelineData = Object.entries(d.timeline || {}).sort().map(([month, types]) => {
          const entry = { month }
          let total = 0
          if (types && typeof types === 'object') {
            Object.entries(types).forEach(([t, c]) => { entry[typeLabel(t)] = c; total += c })
          }
          entry.total = total
          return entry
        })

        const topTypes = Object.entries(typeSummary).sort((a, b) => (b[1]?.total || 0) - (a[1]?.total || 0)).slice(0, 5).map(([k]) => typeLabel(k))

        const impacts = d.policy_impacts || []
        const sectorData = Object.entries(d.sector_exposure || {}).filter(([, v]) => v && typeof v.total === 'number').sort((a, b) => b[1].total - a[1].total)
        const recent = d.recent_policies || []

        return (
        <div>
          <div style={{ display: 'flex', gap: '10px', marginBottom: '16px', flexWrap: 'wrap', alignItems: 'center' }}>
            <select value={policyCountry} onChange={e => setPolicyCountry(e.target.value)}
              style={{ fontSize: '11px', padding: '6px 10px', borderRadius: '3px', border: '1px solid #e2e8f0', minWidth: '180px' }}>
              <option value="">All Countries</option>
              {allCountries.map(c => <option key={c.code} value={c.code}>{c.name}</option>)}
            </select>
            <span style={{ fontSize: '10px', color: '#718096', marginLeft: 'auto' }}>
              {d.total_policies || 0} policy actions tracked
            </span>
          </div>

          {/* Summary row */}
          <div style={{ display: 'flex', gap: '1px', background: '#e2e8f0', borderRadius: '4px', overflow: 'hidden', marginBottom: '16px' }}>
            {[
              { label: 'Total Policies', value: d.total_policies || 0 },
              { label: 'Sanctions', value: typeSummary.sanction?.total || typeSummary.sanctions?.total || 0 },
              { label: 'Trade Agreements', value: typeSummary.trade_agreement?.total || 0 },
              { label: 'Legislation', value: typeSummary.legislation?.total || 0 },
              { label: 'Diplomatic', value: typeSummary.diplomatic?.total || 0 },
              { label: 'Treaties', value: typeSummary.treaty?.total || 0 },
            ].map((st, i) => (
              <div key={i} style={{ flex: 1, background: '#fff', padding: '10px 12px', textAlign: 'center' }}>
                <div style={{ fontSize: '16px', fontWeight: '800', color: '#1a202c' }}>{st.value}</div>
                <div style={{ fontSize: '8px', fontWeight: '600', color: '#a0aec0', textTransform: 'uppercase', letterSpacing: '0.5px' }}>{st.label}</div>
              </div>
            ))}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
            {/* Policy type distribution */}
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Policy Type Distribution</span>
              </div>
              <div style={{ height: '250px' }}>
                <ResponsiveContainer>
                  <BarChart data={typeChartData} layout="vertical" margin={{ left: 100, right: 20, top: 5, bottom: 5 }}>
                    <XAxis type="number" tick={{ fontSize: 9 }} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 9 }} width={95} />
                    <RTooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="value" radius={[0, 2, 2, 0]}>
                      {typeChartData.map((entry, i) => (
                        <Cell key={i} fill={POLICY_COLORS[entry.key] || PIE_COLORS[i % PIE_COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Policy timeline */}
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Policy Activity Timeline</span>
              </div>
              <div style={{ height: '250px' }}>
                <ResponsiveContainer>
                  <AreaChart data={timelineData} margin={{ left: 10, right: 10, top: 5, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                    <XAxis dataKey="month" tick={{ fontSize: 8 }} />
                    <YAxis tick={{ fontSize: 9 }} />
                    <RTooltip contentStyle={tooltipStyle} />
                    {topTypes.map((t, i) => (
                      <Area key={t} type="monotone" dataKey={t} stackId="1"
                        fill={Object.values(POLICY_COLORS)[i] || PIE_COLORS[i]}
                        stroke={Object.values(POLICY_COLORS)[i] || PIE_COLORS[i]}
                        fillOpacity={0.6} />
                    ))}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
            {/* Cross-country policy impacts */}
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Cross-Country Policy Impacts</span>
              </div>
              <div style={{ maxHeight: '300px', overflow: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '10px' }}>
                  <thead>
                    <tr style={{ position: 'sticky', top: 0, background: '#fafbfc' }}>
                      <th style={{ ...s.th, textAlign: 'left' }}>Issuer</th>
                      <th style={{ ...s.th, textAlign: 'left' }}>Affected</th>
                      <th style={s.th}>Type</th>
                      <th style={s.th}>Count</th>
                    </tr>
                  </thead>
                  <tbody>
                    {impacts.map((im, i) => (
                      <tr key={i} style={{ borderBottom: '1px solid #f1f3f5' }}>
                        <td style={{ ...s.td, textAlign: 'left', cursor: 'pointer', color: '#2c5282', fontWeight: '600' }}
                          onClick={() => navigate(`/country/${im.issuer}`)}>{im.issuer_name}</td>
                        <td style={{ ...s.td, textAlign: 'left', cursor: 'pointer', color: '#2c5282' }}
                          onClick={() => navigate(`/country/${im.affected}`)}>{im.affected_name}</td>
                        <td style={s.td}>
                          <span style={{ fontSize: '8px', padding: '1px 6px', borderRadius: '2px',
                            background: POLICY_COLORS[im.policy_type] ? `${POLICY_COLORS[im.policy_type]}18` : '#f7fafc',
                            color: POLICY_COLORS[im.policy_type] || '#4a5568', fontWeight: '600',
                          }}>{typeLabel(im.policy_type)}</span>
                        </td>
                        <td style={{ ...s.td, fontWeight: '700', fontFamily: 'monospace' }}>{im.count}</td>
                      </tr>
                    ))}
                    {impacts.length === 0 && <tr><td colSpan={4} style={{ ...s.td, color: '#a0aec0' }}>No cross-country impacts found</td></tr>}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Sector exposure */}
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Sector Exposure</span>
              </div>
              <div style={{ height: '300px' }}>
                <ResponsiveContainer>
                  <BarChart data={sectorData.map(([sector, data]) => ({ name: sector.charAt(0).toUpperCase() + sector.slice(1), value: data.total }))}
                    layout="vertical" margin={{ left: 80, right: 20, top: 5, bottom: 5 }}>
                    <XAxis type="number" tick={{ fontSize: 9 }} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 9 }} width={75} />
                    <RTooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="value" fill="#2c5282" radius={[0, 2, 2, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Recent policy actions */}
          <div style={s.card}>
            <div style={s.cardHead}>
              <span style={s.sectionTitle}>Recent Policy Actions</span>
              <span style={s.muted}>Latest {recent.length} policy events</span>
            </div>
            <div style={{ maxHeight: '400px', overflow: 'auto' }}>
              {recent.map((p, i) => (
                <div key={p.id || i} style={{
                  padding: '10px 12px', borderBottom: '1px solid #f1f3f5',
                  display: 'flex', gap: '10px', alignItems: 'flex-start',
                  cursor: p.source_url ? 'pointer' : 'default',
                }} onClick={() => p.source_url && window.open(p.source_url, '_blank')}>
                  <div style={{ minWidth: '70px' }}>
                    <span style={{
                      fontSize: '8px', padding: '2px 6px', borderRadius: '2px', fontWeight: '700',
                      background: POLICY_COLORS[p.policy_type] ? `${POLICY_COLORS[p.policy_type]}18` : '#f7fafc',
                      color: POLICY_COLORS[p.policy_type] || '#4a5568',
                      textTransform: 'uppercase',
                    }}>{typeLabel(p.policy_type)}</span>
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: '11px', fontWeight: '600', color: '#1a202c', marginBottom: '2px', lineHeight: '1.3' }}>
                      {p.title || 'Untitled policy action'}
                    </div>
                    <div style={{ display: 'flex', gap: '8px', fontSize: '9px', color: '#718096' }}>
                      {p.issuing_country && (
                        <span style={{ cursor: 'pointer', color: '#2c5282', fontWeight: '600' }}
                          onClick={e => { e.stopPropagation(); navigate(`/country/${p.issuing_country}`) }}>
                          {p.country_name || p.issuing_country}
                        </span>
                      )}
                      {p.effective_date && <span>{new Date(p.effective_date).toLocaleDateString()}</span>}
                      <span style={{
                        padding: '0 4px', borderRadius: '2px', fontWeight: '600',
                        background: p.status === 'enacted' ? '#f0fff4' : p.status === 'proposed' ? '#fffff0' : '#fff5f5',
                        color: p.status === 'enacted' ? '#276749' : p.status === 'proposed' ? '#975a16' : '#c53030',
                      }}>{p.status}</span>
                      {Array.isArray(p.affected_countries) && p.affected_countries.length > 0 && (
                        <span>Affects: {p.affected_countries.join(', ')}</span>
                      )}
                    </div>
                  </div>
                  {p.source_url && <span style={{ fontSize: '9px', color: '#a0aec0' }}>&rsaquo;</span>}
                </div>
              ))}
            </div>
          </div>
        </div>
        )
      } catch (err) { return <div style={{ padding: '20px', color: '#c53030' }}>Policy tab error: {String(err)}</div> }
      })()}

      {/* ═══════════ TAB 5: FORECASTING ═══════════ */}
      {tab === 4 && (() => {
        const fcSearchUpper = fcCountrySearch.toUpperCase().trim()
        const data = (fcData || []).filter(e => !fcSearchUpper || e.country_code?.includes(fcSearchUpper) || (e.country_name || '').toUpperCase().includes(fcSearchUpper))
        const sel = fcSelected
        const FACTOR_LABELS = {
          profile_risk: 'Country Profile', conflict_events: 'Conflict Events', news_signal: 'News Sentiment',
          gdelt_signal: 'Event Intelligence', conflict_zone: 'Conflict Zone', sanctions_pressure: 'Sanctions',
          volume_spike: 'Volume Spike', economic_stress: 'Economic Stress', dependency_risk: 'External Dependency',
          pressure_signal: 'Pressure Index', market_volatility: 'Market Volatility', policy_activity: 'Policy Activity',
        }
        const FACTOR_COLORS = {
          profile_risk: '#2c5282', conflict_events: '#9b2c2c', news_signal: '#6b46c1', gdelt_signal: '#975a16',
          conflict_zone: '#c53030', sanctions_pressure: '#dd6b20', volume_spike: '#d69e2e',
          economic_stress: '#e53e3e', dependency_risk: '#2c7a7b', pressure_signal: '#805ad5',
          market_volatility: '#2b6cb0', policy_activity: '#553c9a',
        }
        const factorChartData = sel ? Object.entries(FACTOR_LABELS).map(([key, label]) => ({
          factor: label, value: Math.round((sel.factors?.[key] || 0) * 100), fill: FACTOR_COLORS[key],
        })) : []

        const topRisks = data.slice(0, 20).map(e => ({
          name: e.country_code,
          risk: Math.round((e.risk_score || 0) * 100),
          profile: Math.round((e.factors?.profile_risk || 0) * 100),
          news: Math.round((e.factors?.news_signal || 0) * 100),
          conflict: Math.round((e.factors?.conflict_zone || 0) * 100),
          economic: Math.round((e.factors?.economic_stress || 0) * 100),
          sanctions: Math.round((e.factors?.sanctions_pressure || 0) * 100),
        }))

        return (
        <div>
          {/* Controls bar */}
          <div style={{ ...s.card, marginBottom: '16px' }}>
            <div style={{ display: 'flex', gap: '16px', alignItems: 'center', flexWrap: 'wrap' }}>
              <div>
                <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '3px' }}>REGION</div>
                <select value={fcRegion} onChange={e => setFcRegion(e.target.value)}
                  style={{ padding: '4px 8px', fontSize: '11px', border: '1px solid #e2e8f0', borderRadius: '3px' }}>
                  <option value="">All Regions</option>
                  <option value="middle_east">Middle East & N. Africa</option>
                  <option value="sub_saharan_africa">Sub-Saharan Africa</option>
                  <option value="europe">Europe</option>
                  <option value="east_asia">East & SE Asia</option>
                  <option value="south_asia">South & Central Asia</option>
                  <option value="americas">Americas</option>
                </select>
              </div>
              <div>
                <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '3px' }}>RISK LEVEL</div>
                <select value={fcTrend} onChange={e => setFcTrend(e.target.value)}
                  style={{ padding: '4px 8px', fontSize: '11px', border: '1px solid #e2e8f0', borderRadius: '3px' }}>
                  <option value="">All Levels</option>
                  <option value="escalating">Escalating</option>
                  <option value="elevated">Elevated</option>
                  <option value="moderate">Moderate</option>
                  <option value="stable">Stable</option>
                  <option value="escalating,elevated">Elevated+</option>
                  <option value="escalating,elevated,moderate">Moderate+</option>
                </select>
              </div>
              <div>
                <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '3px' }}>LOOKBACK</div>
                <div style={{ display: 'flex', gap: '4px' }}>
                  {[7, 14, 30, 60, 90].map(d => (
                    <button key={d} onClick={() => setFcDays(d)}
                      style={{ ...s.filterBtn, ...(fcDays === d ? { background: '#ebf8ff', color: '#2c5282', borderColor: '#90cdf4' } : {}) }}>
                      {d}d
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '3px' }}>SORT BY</div>
                <select value={fcSort} onChange={e => setFcSort(e.target.value)}
                  style={{ padding: '4px 8px', fontSize: '11px', border: '1px solid #e2e8f0', borderRadius: '3px' }}>
                  <option value="risk_score">Risk Score</option>
                  <option value="news_count">News Volume</option>
                  <option value="event_count">Event Volume</option>
                  <option value="country_name">Country Name</option>
                </select>
              </div>
              <div>
                <div style={{ fontSize: '9px', color: '#718096', fontWeight: '600', marginBottom: '3px' }}>COUNTRY</div>
                <input type="text" placeholder="Search country..." value={fcCountrySearch} onChange={e => setFcCountrySearch(e.target.value)}
                  style={{ padding: '4px 8px', fontSize: '11px', border: '1px solid #e2e8f0', borderRadius: '3px', width: '130px' }} />
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: '4px', fontSize: '10px', color: '#4a5568', marginTop: '14px', cursor: 'pointer' }}>
                <input type="checkbox" checked={fcConflictOnly} onChange={e => setFcConflictOnly(e.target.checked)} />
                Active conflicts only
              </label>
              <button onClick={runForecast} disabled={fcLoading}
                style={{ padding: '6px 20px', fontSize: '11px', fontWeight: '700', background: fcLoading ? '#a0aec0' : '#2c5282', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', marginTop: '14px' }}>
                {fcLoading ? 'LOADING...' : 'RUN FORECAST'}
              </button>
            </div>
          </div>

          {/* Summary strip */}
          <div style={s.statStrip}>
            {[
              { label: 'Countries Assessed', value: data.length, color: '#1a202c' },
              { label: 'Escalating', value: data.filter(e => e.trend === 'escalating').length, color: '#c53030' },
              { label: 'Elevated', value: data.filter(e => e.trend === 'elevated').length, color: '#dd6b20' },
              { label: 'Moderate', value: data.filter(e => e.trend === 'moderate').length, color: '#d69e2e' },
              { label: 'Active Conflicts', value: data.filter(e => e.has_active_conflict).length, color: '#c53030' },
              { label: 'Avg Risk', value: data.length ? Math.round(data.reduce((s2, e) => s2 + (e.risk_score || 0), 0) / data.length * 100) : 0, color: '#2c5282' },
              { label: 'Data Sources', value: 8, color: '#38a169' },
            ].map(item => (
              <div key={item.label} style={s.statCell}>
                <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '16px', fontWeight: '700', color: item.color }}>{item.value}</div>
                <div style={s.statLabel}>{item.label}</div>
              </div>
            ))}
          </div>

          {/* Top risks stacked bar chart */}
          {topRisks.length > 0 && (
            <div style={{ ...s.card, marginBottom: '16px' }}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Risk Factor Breakdown — Top {topRisks.length}</span>
                <span style={s.muted}>8-factor composite model</span>
              </div>
              <ResponsiveContainer width="100%" height={Math.max(240, topRisks.length * 22 + 40)}>
                <BarChart data={topRisks} layout="vertical" margin={{ left: 40, right: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                  <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 9 }} />
                  <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fontWeight: '700' }} width={40} />
                  <RTooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: '9px' }} />
                  <Bar dataKey="profile" stackId="a" fill="#2c5282" name="Profile" />
                  <Bar dataKey="news" stackId="a" fill="#6b46c1" name="News" />
                  <Bar dataKey="conflict" stackId="a" fill="#c53030" name="Conflict" />
                  <Bar dataKey="economic" stackId="a" fill="#e53e3e" name="Economic" />
                  <Bar dataKey="sanctions" stackId="a" fill="#dd6b20" name="Sanctions" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
            {/* Country list */}
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Escalation Forecasts</span>
                <span style={s.muted}>{data.length} countries</span>
              </div>
              <div style={{ maxHeight: '600px', overflow: 'auto' }}>
                {data.map(e => {
                  const riskPct = Math.round((e.risk_score || 0) * 100)
                  const color = riskPct >= 55 ? '#c53030' : riskPct >= 40 ? '#dd6b20' : riskPct >= 25 ? '#d69e2e' : '#38a169'
                  const isSelected = sel?.country_code === e.country_code
                  return (
                    <div key={e.country_code}
                      style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '6px 8px', borderBottom: '1px solid #f1f3f5', cursor: 'pointer',
                        background: isSelected ? '#ebf8ff' : '', borderLeft: isSelected ? '3px solid #2c5282' : '3px solid transparent',
                      }}
                      onClick={() => setFcSelected(e)}>
                      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '700', color: '#2c5282', width: '28px' }}>{e.country_code}</span>
                      <span style={{ fontSize: '10px', color: '#1a202c', fontWeight: isSelected ? '700' : '400', width: '100px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{e.country_name}</span>
                      <div style={{ flex: 1, height: '6px', background: '#f1f3f5', borderRadius: '3px', overflow: 'hidden' }}>
                        <div style={{ height: '100%', width: `${riskPct}%`, background: color, borderRadius: '3px', transition: 'width 0.3s' }} />
                      </div>
                      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '12px', fontWeight: '700', color, width: '28px', textAlign: 'right' }}>{riskPct}</span>
                      <span style={{
                        fontSize: '7px', fontWeight: '700', padding: '2px 6px', borderRadius: '2px', textTransform: 'uppercase', width: '56px', textAlign: 'center',
                        background: e.trend === 'escalating' ? '#fff5f5' : e.trend === 'elevated' ? '#fffff0' : e.trend === 'moderate' ? '#fefcbf' : '#f0fff4',
                        color: e.trend === 'escalating' ? '#c53030' : e.trend === 'elevated' ? '#975a16' : e.trend === 'moderate' ? '#744210' : '#276749',
                      }}>{e.trend}</span>
                      <div style={{ display: 'flex', gap: '2px', width: '40px' }}>
                        {e.has_active_conflict && <span style={{ fontSize: '7px', padding: '1px 3px', borderRadius: '2px', background: '#fff5f5', color: '#c53030', fontWeight: '700' }}>WAR</span>}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Detail panel */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {sel ? (
                <>
                  {/* Country header */}
                  <div style={{ ...s.card, borderTop: `3px solid ${((sel.risk_score || 0) > 0.55) ? '#c53030' : ((sel.risk_score || 0) > 0.4) ? '#dd6b20' : '#2c5282'}` }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                      <div>
                        <div style={{ fontSize: '16px', fontWeight: '800', color: '#1a202c' }}>{sel.country_name}</div>
                        <div style={{ fontSize: '10px', color: '#718096', marginTop: '2px' }}>
                          {sel.country_code} | {sel.event_count} events | {sel.news_count} news articles | {sel.has_active_conflict ? 'Active conflict' : 'No active conflict'}
                        </div>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '32px', fontWeight: '900', color: riskColor(Math.round((sel.risk_score || 0) * 100)) }}>
                          {Math.round((sel.risk_score || 0) * 100)}
                        </div>
                        <div style={{ fontSize: '8px', fontWeight: '700', textTransform: 'uppercase', letterSpacing: '1px',
                          color: sel.trend === 'escalating' ? '#c53030' : sel.trend === 'elevated' ? '#dd6b20' : '#718096',
                        }}>{sel.trend}</div>
                      </div>
                    </div>
                    <button onClick={() => navigate(`/country/${sel.country_code}`)}
                      style={{ fontSize: '10px', fontWeight: '600', padding: '4px 12px', background: '#2c5282', color: '#fff', border: 'none', borderRadius: '3px', cursor: 'pointer' }}>
                      View Country Profile
                    </button>
                  </div>

                  {/* Factor breakdown chart */}
                  <div style={s.card}>
                    <div style={s.sectionTitle}>Risk Factor Analysis (12 sources)</div>
                    <ResponsiveContainer width="100%" height={220}>
                      <BarChart data={factorChartData} layout="vertical" margin={{ left: 100, right: 30 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                        <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 9 }} />
                        <YAxis type="category" dataKey="factor" tick={{ fontSize: 9 }} width={100} />
                        <RTooltip contentStyle={tooltipStyle} formatter={v => `${v}%`} />
                        <Bar dataKey="value" radius={[0, 3, 3, 0]}>
                          {factorChartData.map((entry, i) => <Cell key={i} fill={entry.fill} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  {/* Economic & Dependency detail */}
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                    <div style={s.card}>
                      <div style={s.sectionTitle}>Economic Indicators</div>
                      <div style={{ marginTop: '6px' }}>
                        {[
                          { label: 'Inflation', value: sel.economic_detail?.inflation, unit: '%', warn: 15 },
                          { label: 'Debt/GDP', value: sel.economic_detail?.debt_to_gdp, unit: '%', warn: 80 },
                          { label: 'Unemployment', value: sel.economic_detail?.unemployment, unit: '%', warn: 15 },
                          { label: 'GDP Growth', value: sel.economic_detail?.gdp_growth, unit: '%', warn: null, invert: true },
                          { label: 'Current Acct', value: sel.economic_detail?.current_account, unit: '%', warn: null, invert: true },
                        ].map(row => (
                          <div key={row.label} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '4px 0', borderBottom: '1px solid #f7fafc' }}>
                            <span style={{ fontSize: '10px', color: '#4a5568' }}>{row.label}</span>
                            <span style={{
                              fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', fontWeight: '700',
                              color: row.value == null ? '#a0aec0'
                                : row.invert ? (row.value < 0 ? '#c53030' : row.value < 1 ? '#dd6b20' : '#38a169')
                                : (row.warn && Math.abs(row.value) > row.warn) ? '#c53030' : '#1a202c',
                            }}>
                              {row.value != null ? `${row.value > 0 && row.invert ? '+' : ''}${row.value}${row.unit}` : 'N/A'}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div style={s.card}>
                      <div style={s.sectionTitle}>External Dependencies</div>
                      <div style={{ marginTop: '6px' }}>
                        {[
                          { label: 'Energy Dependency', value: sel.dependency_detail?.energy_dependency_pct, color: '#dd6b20' },
                          { label: 'Trade Exposure', value: sel.dependency_detail?.trade_exposure, color: '#2c5282' },
                        ].map(row => (
                          <div key={row.label} style={{ marginBottom: '10px' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10px', marginBottom: '3px' }}>
                              <span style={{ color: '#4a5568' }}>{row.label}</span>
                              <span style={{ fontFamily: 'monospace', fontWeight: '700', color: (row.value || 0) > 50 ? '#c53030' : '#1a202c' }}>
                                {(row.value || 0).toFixed(0)}%
                              </span>
                            </div>
                            <div style={{ height: '8px', background: '#f1f3f5', borderRadius: '4px', overflow: 'hidden' }}>
                              <div style={{ height: '100%', width: `${Math.min(100, row.value || 0)}%`, background: row.color, borderRadius: '4px', transition: 'width 0.3s' }} />
                            </div>
                          </div>
                        ))}
                      </div>
                      <div style={{ marginTop: '8px' }}>
                        <div style={s.sectionTitle}>Supplementary Data</div>
                        <div style={{ marginTop: '4px', fontSize: '10px', color: '#718096' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', padding: '3px 0' }}>
                            <span>Avg News Sentiment</span>
                            <span style={{ fontFamily: 'monospace', fontWeight: '600', color: (sel.factors?.avg_news_sentiment || 0) < -0.2 ? '#c53030' : '#38a169' }}>
                              {(sel.factors?.avg_news_sentiment || 0).toFixed(3)}
                            </span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', padding: '3px 0' }}>
                            <span>Stability Index</span>
                            <span style={{ fontFamily: 'monospace', fontWeight: '600' }}>{(sel.factors?.avg_goldstein || 0).toFixed(2)}</span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', padding: '3px 0' }}>
                            <span>Event Conflict Ratio</span>
                            <span style={{ fontFamily: 'monospace', fontWeight: '600' }}>{((sel.factors?.gdelt_conflict_ratio || 0) * 100).toFixed(1)}%</span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', padding: '3px 0' }}>
                            <span>News Conflict Ratio</span>
                            <span style={{ fontFamily: 'monospace', fontWeight: '600' }}>{((sel.factors?.news_conflict_ratio || 0) * 100).toFixed(1)}%</span>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Country Pressures */}
                  {countryPressure?.pressures?.length > 0 && (
                    <div style={s.card}>
                      <div style={s.cardHead}>
                        <span style={s.sectionTitle}>Active Pressures — {sel.country_name}</span>
                        <span style={s.muted}>{countryPressure.total_articles} articles</span>
                      </div>
                      {countryPressure.pressures.map(p => {
                        const pColors = { migration: '#6b46c1', fiscal: '#c53030', conflict: '#e53e3e', public_sentiment: '#dd6b20', trade: '#2c5282', political_instability: '#975a16', energy: '#d69e2e', food_security: '#38a169', health: '#319795', information: '#4a5568' }
                        return (
                          <div key={p.tag} style={{ marginBottom: '10px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '3px' }}>
                              <span style={{ fontSize: '8px', fontWeight: '700', padding: '2px 6px', borderRadius: '2px', textTransform: 'uppercase', background: pColors[p.tag] || '#718096', color: '#fff' }}>{p.label}</span>
                              <span style={{ fontFamily: 'monospace', fontSize: '10px', fontWeight: '700', color: '#1a202c' }}>{p.count}</span>
                              <span style={{ fontSize: '9px', fontFamily: 'monospace', color: p.avg_sentiment < -0.15 ? '#c53030' : p.avg_sentiment > 0.15 ? '#38a169' : '#718096', marginLeft: 'auto' }}>
                                {p.avg_sentiment > 0 ? '+' : ''}{p.avg_sentiment.toFixed(2)}
                              </span>
                            </div>
                            <div style={{ maxHeight: '100px', overflow: 'auto' }}>
                              {p.articles.slice(0, 3).map((a, ai) => (
                                <div key={ai} style={{ fontSize: '9px', color: '#4a5568', padding: '2px 0', borderBottom: '1px solid #f7fafc', cursor: a.url ? 'pointer' : 'default', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                                  onClick={() => a.url && window.open(a.url, '_blank')}>
                                  {a.title}
                                </div>
                              ))}
                            </div>
                          </div>
                        )
                      })}
                    </div>
                  )}
                </>
              ) : (
                <div style={{ ...s.card, textAlign: 'center', padding: '40px', color: '#a0aec0' }}>
                  Select a country from the list to view detailed forecast breakdown
                </div>
              )}
            </div>
          </div>

          {/* Global Pressure Landscape */}
          {pressureData?.pressures?.length > 0 && (
            <div style={{ ...s.card, marginBottom: '16px' }}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Global Pressure Landscape ({fcDays}d)</span>
                <span style={s.muted}>{pressureData.total_articles_analyzed} articles analyzed</span>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: '10px', marginBottom: '16px' }}>
                {pressureData.pressures.map(p => {
                  const pColors = { migration: '#6b46c1', fiscal: '#c53030', conflict: '#e53e3e', public_sentiment: '#dd6b20', trade: '#2c5282', political_instability: '#975a16', energy: '#d69e2e', food_security: '#38a169', health: '#319795', information: '#4a5568' }
                  const maxCount = Math.max(...pressureData.pressures.map(x => x.count), 1)
                  return (
                    <div key={p.tag} style={{ padding: '10px 12px', border: '1px solid #e2e8f0', borderRadius: '4px', borderLeft: `3px solid ${pColors[p.tag] || '#718096'}` }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                        <span style={{ fontSize: '10px', fontWeight: '700', color: '#1a202c', textTransform: 'uppercase' }}>{p.label}</span>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '14px', fontWeight: '800', color: pColors[p.tag] || '#718096' }}>{p.count}</span>
                      </div>
                      <div style={{ height: '4px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden', marginBottom: '4px' }}>
                        <div style={{ height: '100%', width: `${(p.count / maxCount) * 100}%`, background: pColors[p.tag] || '#718096', borderRadius: '2px' }} />
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '9px' }}>
                        <span style={{ color: p.avg_sentiment < -0.15 ? '#c53030' : p.avg_sentiment > 0.15 ? '#38a169' : '#718096' }}>
                          Sentiment: {p.avg_sentiment > 0 ? '+' : ''}{p.avg_sentiment.toFixed(2)}
                        </span>
                        <span style={{ color: '#a0aec0' }}>{p.trend_direction}</span>
                      </div>
                      {p.top_articles?.length > 0 && (
                        <div style={{ marginTop: '6px', borderTop: '1px solid #f1f3f5', paddingTop: '4px' }}>
                          {p.top_articles.slice(0, 2).map((a, i) => (
                            <div key={i} style={{ fontSize: '8px', color: '#718096', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', padding: '1px 0', cursor: a.url ? 'pointer' : 'default' }}
                              onClick={() => a.url && window.open(a.url, '_blank')}>
                              <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', marginRight: '4px' }}>{a.country}</span>{a.title}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
              {pressureData.country_breakdown?.length > 0 && (
                <div>
                  <div style={{ ...s.sectionTitle, marginBottom: '8px' }}>Pressure by Country</div>
                  <ResponsiveContainer width="100%" height={Math.min(400, pressureData.country_breakdown.length * 24 + 40)}>
                    <BarChart data={pressureData.country_breakdown.slice(0, 15).map(c => {
                      const row = { name: c.country_code }
                      Object.entries(c.pressures).forEach(([k, v]) => { row[k] = v })
                      return row
                    })} layout="vertical" margin={{ left: 40, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                      <XAxis type="number" tick={{ fontSize: 9 }} />
                      <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fontWeight: '700' }} width={40} />
                      <RTooltip contentStyle={tooltipStyle} />
                      <Legend wrapperStyle={{ fontSize: '8px' }} />
                      {['conflict', 'public_sentiment', 'political_instability', 'fiscal', 'trade', 'migration', 'energy', 'food_security', 'health', 'information'].map(tag => {
                        const pColors = { migration: '#6b46c1', fiscal: '#c53030', conflict: '#e53e3e', public_sentiment: '#dd6b20', trade: '#2c5282', political_instability: '#975a16', energy: '#d69e2e', food_security: '#38a169', health: '#319795', information: '#4a5568' }
                        if (!pressureData.country_breakdown.some(c => c.pressures[tag])) return null
                        return <Bar key={tag} dataKey={tag} stackId="a" fill={pColors[tag]} name={tag.replace(/_/g, ' ')} />
                      })}
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          )}

          {/* CAMEO Escalation Sequences */}
          {fcEscalation && fcEscalation.length > 0 && (() => {
            const CAMEO_LABELS = { '01': 'Statement', '02': 'Appeal', '03': 'Intent', '04': 'Consult', '05': 'Cooperate', '06': 'Aid', '07': 'Concede', '08': 'Agree', '09': 'Investigate', '10': 'Demand', '11': 'Disapprove', '12': 'Reject', '13': 'Threaten', '14': 'Protest', '15': 'Exhibit Force', '16': 'Restrict', '17': 'Coerce', '18': 'Assault', '19': 'Fight', '20': 'Mass Violence' }
            const PHASE_COLORS = { cooperative: '#38a169', hostile_verbal: '#dd6b20', hostile_action: '#c53030' }
            const searchUpper = fcCountrySearch.toUpperCase().trim()
            const matchesSearch = seq => !searchUpper || seq.country_a.includes(searchUpper) || seq.country_b.includes(searchUpper) || (allCountries.find(c => c.code === seq.country_a)?.name || '').toUpperCase().includes(searchUpper) || (allCountries.find(c => c.code === seq.country_b)?.name || '').toUpperCase().includes(searchUpper)
            const escalating = fcEscalation.filter(e => (e.pattern === 'escalating' || e.pattern === 'volatile') && matchesSearch(e))
            const deescalating = fcEscalation.filter(e => e.pattern === 'de-escalating' && matchesSearch(e))
            const allFiltered = fcEscalation.filter(matchesSearch)
            return (
              <div style={{ ...s.card, marginBottom: '16px' }}>
                <div style={{ background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', margin: '-14px -16px 14px -16px', padding: '12px 16px', borderRadius: '4px 4px 0 0', display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: '11px', fontWeight: '700', color: '#fff', textTransform: 'uppercase', letterSpacing: '0.5px' }}>CAMEO Escalation Sequences</div>
                    <div style={{ fontSize: '9px', color: '#cbd5e0', marginTop: '2px' }}>
                      {escalating.length} escalating/volatile, {deescalating.length} de-escalating{searchUpper ? ` (filtered from ${fcEscalation.length})` : ''} — CAMEO event code trajectory
                    </div>
                  </div>
                  <input type="text" placeholder="Search country..." value={fcCountrySearch} onChange={e => setFcCountrySearch(e.target.value)}
                    style={{ padding: '5px 10px', fontSize: '10px', border: '1px solid #4a5568', borderRadius: '3px', background: '#2d3748', color: '#e2e8f0', width: '160px', outline: 'none' }} />
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                  <div>
                    <div style={{ fontSize: '9px', fontWeight: '700', color: '#c53030', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '8px' }}>Escalating / Volatile</div>
                    <div style={{ maxHeight: '500px', overflow: 'auto' }}>
                      {escalating.slice(0, 15).map((seq, i) => {
                        const phaseColor = PHASE_COLORS[seq.current_phase] || '#718096'
                        return (
                          <div key={i} style={{ padding: '10px', borderBottom: '1px solid #f1f3f5' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                                  onClick={() => navigate(`/country/${seq.country_a}`)}>{seq.country_a}</span>
                                <span style={{ fontSize: '10px', color: phaseColor, fontWeight: '700' }}>&#x21C4;</span>
                                <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                                  onClick={() => navigate(`/country/${seq.country_b}`)}>{seq.country_b}</span>
                              </div>
                              <div style={{ display: 'flex', gap: '4px' }}>
                                <span style={{ fontSize: '7px', fontWeight: '700', padding: '2px 5px', borderRadius: '2px', background: seq.pattern === 'escalating' ? '#fff5f5' : '#fffff0', color: seq.pattern === 'escalating' ? '#c53030' : '#975a16', textTransform: 'uppercase' }}>{seq.pattern}</span>
                                <span style={{ fontSize: '7px', fontWeight: '700', padding: '2px 5px', borderRadius: '2px', background: `${phaseColor}18`, color: phaseColor }}>{(seq.current_phase || '').replace(/_/g, ' ')}</span>
                              </div>
                            </div>
                            <div style={{ display: 'flex', gap: '12px', fontSize: '9px', color: '#718096', marginBottom: '6px' }}>
                              <span>Prob: <span style={{ fontFamily: 'monospace', fontWeight: '700', color: (seq.escalation_probability || 0) >= 0.7 ? '#c53030' : '#1a202c' }}>{((seq.escalation_probability || 0) * 100).toFixed(0)}%</span></span>
                              <span>Vel: <span style={{ fontFamily: 'monospace', fontWeight: '700' }}>{(seq.velocity || 0).toFixed(2)}</span></span>
                              <span>Accel: <span style={{ fontFamily: 'monospace', fontWeight: '700', color: (seq.acceleration || 0) > 0.5 ? '#c53030' : '#1a202c' }}>{(seq.acceleration || 0).toFixed(2)}</span></span>
                              <span>{seq.event_count} events</span>
                            </div>
                            {seq.code_sequence?.length > 0 && (
                              <div style={{ display: 'flex', gap: '2px', alignItems: 'flex-end' }}>
                                {seq.code_sequence.map((code, j) => {
                                  const codeNum = parseInt(code, 10)
                                  const isHostile = codeNum >= 10
                                  const height = Math.max(8, (codeNum / 20) * 32)
                                  return (
                                    <div key={j} style={{ flex: 1, textAlign: 'center' }} title={`${code}: ${CAMEO_LABELS[code] || code}`}>
                                      <div style={{ height: '32px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center' }}>
                                        <div style={{ width: '100%', maxWidth: '16px', height: `${height}px`, background: isHostile ? (codeNum >= 17 ? '#c53030' : '#dd6b20') : '#38a169', borderRadius: '2px 2px 0 0' }} />
                                      </div>
                                      <div style={{ fontSize: '6px', color: '#a0aec0', marginTop: '1px' }}>{code}</div>
                                    </div>
                                  )
                                })}
                              </div>
                            )}
                          </div>
                        )
                      })}
                      {escalating.length === 0 && <div style={{ padding: '20px', textAlign: 'center', color: '#a0aec0', fontSize: '10px' }}>No escalation sequences detected</div>}
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '9px', fontWeight: '700', color: '#38a169', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '8px' }}>De-escalating</div>
                    <div style={{ maxHeight: '500px', overflow: 'auto' }}>
                      {deescalating.slice(0, 15).map((seq, i) => (
                        <div key={i} style={{ padding: '10px', borderBottom: '1px solid #f1f3f5' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                              <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                                onClick={() => navigate(`/country/${seq.country_a}`)}>{seq.country_a}</span>
                              <span style={{ fontSize: '10px', color: '#38a169', fontWeight: '700' }}>&#x21C4;</span>
                              <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                                onClick={() => navigate(`/country/${seq.country_b}`)}>{seq.country_b}</span>
                            </div>
                            <span style={{ fontSize: '7px', fontWeight: '700', padding: '2px 5px', borderRadius: '2px', background: '#f0fff4', color: '#38a169' }}>{(seq.current_phase || '').replace(/_/g, ' ')}</span>
                          </div>
                          <div style={{ display: 'flex', gap: '12px', fontSize: '9px', color: '#718096' }}>
                            <span>Vel: <span style={{ fontFamily: 'monospace', fontWeight: '700', color: '#38a169' }}>{(seq.velocity || 0).toFixed(2)}</span></span>
                            <span>{seq.event_count} events</span>
                          </div>
                          {seq.code_sequence?.length > 0 && (
                            <div style={{ display: 'flex', gap: '2px', marginTop: '4px' }}>
                              {seq.code_sequence.map((code, j) => (
                                <span key={j} style={{ fontSize: '7px', padding: '1px 3px', borderRadius: '2px', background: parseInt(code) >= 10 ? '#fff5f5' : '#f0fff4', color: parseInt(code) >= 10 ? '#c53030' : '#38a169', fontFamily: 'monospace' }}>{code}</span>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                      {deescalating.length === 0 && <div style={{ padding: '20px', textAlign: 'center', color: '#a0aec0', fontSize: '10px' }}>No de-escalation sequences detected</div>}
                    </div>
                  </div>
                </div>
              </div>
            )
          })()}

          {/* Economic Stress Overlay */}
          {fcEconStress && fcEconStress.length > 0 && (() => {
            const stressSearchUpper = fcCountrySearch.toUpperCase().trim()
            const filteredStress = stressSearchUpper ? fcEconStress.filter(c => c.country_code?.includes(stressSearchUpper) || (allCountries.find(ac => ac.code === c.country_code)?.name || '').toUpperCase().includes(stressSearchUpper)) : fcEconStress
            const topStressed = filteredStress.slice(0, 20)
            const escalatingCodes = new Set((fcEscalation || []).filter(e => e.pattern === 'escalating' || e.pattern === 'volatile').flatMap(e => [e.country_a, e.country_b]))
            const compoundRiskCountries = topStressed.filter(c => escalatingCodes.has(c.country_code))
            return (
              <div style={{ ...s.card, marginBottom: '16px' }}>
                <div style={{ background: 'linear-gradient(135deg, #2d3748 0%, #4a5568 100%)', margin: '-14px -16px 14px -16px', padding: '12px 16px', borderRadius: '4px 4px 0 0', display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: '11px', fontWeight: '700', color: '#fff', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Economic Stress Index</div>
                    <div style={{ fontSize: '9px', color: '#cbd5e0', marginTop: '2px' }}>
                      {stressSearchUpper ? `${filteredStress.length} of ${fcEconStress.length}` : fcEconStress.length} countries scored — GDP, inflation, unemployment, debt, sanctions, trade, market performance
                      {compoundRiskCountries.length > 0 && <span style={{ color: '#fc8181' }}> | {compoundRiskCountries.length} compound risk (economic + escalation)</span>}
                    </div>
                  </div>
                  <input type="text" placeholder="Search country..." value={fcCountrySearch} onChange={e => setFcCountrySearch(e.target.value)}
                    style={{ padding: '5px 10px', fontSize: '10px', border: '1px solid #4a5568', borderRadius: '3px', background: '#2d3748', color: '#e2e8f0', width: '160px', outline: 'none' }} />
                </div>
                <ResponsiveContainer width="100%" height={Math.max(300, topStressed.length * 24 + 40)}>
                  <BarChart data={topStressed.map(c => ({
                    name: c.country_code,
                    stress: Math.round((c.stress_score || 0) * 100),
                    gdp: Math.round((c.factors?.gdp_signal || 0) * 100),
                    inflation: Math.round((c.factors?.inflation_signal || 0) * 100),
                    debt: Math.round((c.factors?.debt_signal || 0) * 100),
                    sanctions: Math.round((c.factors?.sanctions_pressure || 0) * 100),
                    compound: escalatingCodes.has(c.country_code),
                  }))} layout="vertical" margin={{ left: 40, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                    <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 9 }} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fontWeight: '700' }} width={40} />
                    <RTooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: '8px' }} />
                    <Bar dataKey="gdp" stackId="a" fill="#2c5282" name="GDP Stress" />
                    <Bar dataKey="inflation" stackId="a" fill="#dd6b20" name="Inflation" />
                    <Bar dataKey="debt" stackId="a" fill="#6b46c1" name="Debt" />
                    <Bar dataKey="sanctions" stackId="a" fill="#c53030" name="Sanctions" />
                  </BarChart>
                </ResponsiveContainer>

                {compoundRiskCountries.length > 0 && (
                  <div style={{ marginTop: '12px', padding: '10px 12px', background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: '4px' }}>
                    <div style={{ fontSize: '9px', fontWeight: '700', color: '#c53030', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '6px' }}>
                      Compound Risk — Economic Stress + Escalation
                    </div>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                      {compoundRiskCountries.map(c => (
                        <div key={c.country_code} style={{ padding: '6px 10px', background: '#fff', border: '1px solid #feb2b2', borderRadius: '4px', cursor: 'pointer' }}
                          onClick={() => navigate(`/country/${c.country_code}`)}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                            <span style={{ fontFamily: 'monospace', fontSize: '11px', fontWeight: '700', color: '#c53030' }}>{c.country_code}</span>
                            <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '14px', fontWeight: '800', color: '#c53030' }}>
                              {Math.round((c.stress_score || 0) * 100)}
                            </span>
                          </div>
                          <div style={{ fontSize: '8px', color: '#718096', marginTop: '2px' }}>
                            {c.factors?.inflation ? `${c.factors.inflation.toFixed(1)}% infl` : ''}{c.factors?.unemployment ? ` | ${c.factors.unemployment.toFixed(1)}% unemp` : ''}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )
          })()}

          {/* Entity resolution + Narratives */}
          <div style={{ display: 'grid', gridTemplateColumns: '300px 1fr', gap: '16px' }}>
            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Entity Knowledge Graph</span>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', marginBottom: '8px' }}>
                <div style={{ background: '#ebf8ff', padding: '8px', borderRadius: '4px', textAlign: 'center' }}>
                  <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '800', color: '#2c5282' }}>{fmtNum(entityStats?.active_entities || 0)}</div>
                  <div style={{ fontSize: '7px', color: '#4a5568', fontWeight: '600' }}>ENTITIES</div>
                </div>
                <div style={{ background: '#f0fff4', padding: '8px', borderRadius: '4px', textAlign: 'center' }}>
                  <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '800', color: '#38a169' }}>{fmtNum(entityStats?.merged || 0)}</div>
                  <div style={{ fontSize: '7px', color: '#4a5568', fontWeight: '600' }}>DEDUPED</div>
                </div>
              </div>
              {(entityStats?.by_type || []).map(t => {
                const maxCount = Math.max(...(entityStats?.by_type || []).map(x => x.count), 1)
                const typeColors = { organization: '#2c5282', person: '#6b46c1', location: '#38a169', group: '#dd6b20', event: '#c53030' }
                return (
                  <div key={t.type} style={{ marginBottom: '5px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10px', marginBottom: '2px' }}>
                      <span style={{ fontWeight: '600', color: '#4a5568', textTransform: 'capitalize' }}>{t.type}</span>
                      <span style={{ fontFamily: 'monospace', color: '#718096' }}>{fmtNum(t.count)}</span>
                    </div>
                    <div style={{ height: '4px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${(t.count / maxCount) * 100}%`, background: typeColors[t.type] || '#718096', borderRadius: '2px' }} />
                    </div>
                  </div>
                )
              })}
            </div>

            <div style={s.card}>
              <div style={s.cardHead}>
                <span style={s.sectionTitle}>Evolving Narratives</span>
                <span style={s.muted}>{narratives.filter(n => n.status === 'growing' || n.status === 'declining').length} tracked</span>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))', gap: '6px', maxHeight: '400px', overflow: 'auto' }}>
                {narratives.filter(n => n.status === 'growing' || n.status === 'declining' || (n.article_count || 0) >= 4).slice(0, 20).map((n, i) => {
                  const statusColor = n.status === 'growing' ? '#c53030' : n.status === 'declining' ? '#38a169' : n.status === 'new' ? '#2c5282' : '#718096'
                  return (
                    <div key={i} style={{ padding: '6px 8px', border: '1px solid #f1f3f5', borderRadius: '4px', borderLeft: `3px solid ${statusColor}` }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '2px' }}>
                        <span style={{ fontSize: '7px', fontWeight: '700', padding: '1px 4px', borderRadius: '2px', textTransform: 'uppercase',
                          background: n.status === 'growing' ? '#fff5f5' : n.status === 'declining' ? '#f0fff4' : '#ebf8ff', color: statusColor,
                        }}>{n.status}</span>
                        {(n.countries || []).slice(0, 3).map(cc => (
                          <span key={cc} style={{ fontSize: '7px', fontFamily: 'monospace', fontWeight: '700', color: '#2c5282', cursor: 'pointer' }}
                            onClick={() => navigate(`/country/${cc}`)}>{cc}</span>
                        ))}
                        <span style={{ fontSize: '8px', fontFamily: 'monospace', color: '#a0aec0', marginLeft: 'auto' }}>
                          {n.article_count || 0}
                          {n.article_count_change != null && n.article_count_change !== 0 && (
                            <span style={{ color: n.article_count_change > 0 ? '#c53030' : '#38a169', fontWeight: '700' }}> {n.article_count_change > 0 ? '+' : ''}{n.article_count_change}</span>
                          )}
                        </span>
                      </div>
                      <div style={{ fontSize: '10px', color: '#1a202c', fontWeight: '500', lineHeight: '1.3', overflow: 'hidden', textOverflow: 'ellipsis', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' }}>
                        {n.narrative}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </div>
        </div>
        )
      })()}

    </div>
  )
}

const s = {
  page: { maxWidth: '1440px', margin: '0 auto', padding: '12px 16px', fontFamily: "'Inter', -apple-system, sans-serif", background: '#ffffff', minHeight: '100vh' },
  topBar: { display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '12px' },
  backBtn: { background: 'none', border: 'none', color: '#2b6cb0', cursor: 'pointer', fontSize: '11px', fontWeight: '600', padding: 0 },
  title: { fontSize: '14px', fontWeight: '800', letterSpacing: '1px', color: '#1a202c' },
  statStrip: { display: 'flex', gap: '1px', background: '#e2e8f0', borderRadius: '4px', overflow: 'hidden', marginBottom: '16px' },
  statCell: { flex: 1, background: '#fff', padding: '10px 12px', textAlign: 'center' },
  statLabel: { fontSize: '8px', fontWeight: '600', color: '#a0aec0', textTransform: 'uppercase', letterSpacing: '0.5px', marginTop: '1px' },
  tabs: { display: 'flex', gap: 0, borderBottom: '1px solid #e2e8f0', marginBottom: '16px', overflowX: 'auto' },
  tab: { padding: '8px 14px', fontSize: '10px', fontWeight: '700', cursor: 'pointer', letterSpacing: '0.5px', transition: 'color 0.2s', whiteSpace: 'nowrap' },
  sectionTitle: { fontSize: '11px', fontWeight: '700', color: '#1a202c', textTransform: 'uppercase', letterSpacing: '0.5px' },
  muted: { fontSize: '9px', color: '#a0aec0' },
  card: { border: '1px solid #e2e8f0', borderRadius: '4px', padding: '14px 16px', background: '#fafbfc' },
  cardHead: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' },
  filterBtn: { fontSize: '9px', fontWeight: '600', padding: '3px 8px', borderRadius: '2px', border: '1px solid #e2e8f0', background: '#f7fafc', color: '#4a5568', cursor: 'pointer' },
  th: { padding: '6px 10px', fontSize: '9px', fontWeight: '700', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', textAlign: 'center', borderBottom: '1px solid #e2e8f0' },
  td: { padding: '6px 10px', fontSize: '11px', textAlign: 'center' },
}
