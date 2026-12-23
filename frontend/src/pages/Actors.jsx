import React, { useState, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { BarChart, Bar, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer, Cell } from 'recharts'

const ideologyKeywords = [
  { match: ['marxist', 'leninist', 'communist', 'juche', 'bolivarian'], style: { bg: '#faf5ff', fg: '#6b46c1' } },
  { match: ['socialist', 'progressive'], style: { bg: '#ebf8ff', fg: '#2c5282' } },
  { match: ['social democrat', 'democrat socialist', 'labor'], style: { bg: '#ebf8ff', fg: '#2c5282' } },
  { match: ['liberal', 'centrist', 'technocrat', 'pragmatic'], style: { bg: '#fffff0', fg: '#975a16' } },
  { match: ['christian democrat', 'conservative liberal'], style: { bg: '#f0fff4', fg: '#276749' } },
  { match: ['conservative', 'national conservative'], style: { bg: '#fff5f5', fg: '#c53030' } },
  { match: ['nationalist', 'populist', 'dynastic'], style: { bg: '#fffff0', fg: '#dd6b20' } },
  { match: ['libertarian'], style: { bg: '#fffff0', fg: '#975a16' } },
  { match: ['islamist', 'deobandi', 'shia', 'theocrat', 'revolutionary'], style: { bg: '#f0fff4', fg: '#276749' } },
  { match: ['authoritarian', 'military', 'junta', 'monarchist', 'totalitarian'], style: { bg: '#fff5f5', fg: '#c53030' } },
  { match: ['zionist', 'revisionist'], style: { bg: '#ebf8ff', fg: '#2c5282' } },
]
function getIdeologyColor(ideology) {
  if (!ideology) return { bg: '#f7fafc', fg: '#4a5568' }
  const lower = ideology.toLowerCase()
  for (const entry of ideologyKeywords) {
    if (entry.match.some(k => lower.includes(k))) return entry.style
  }
  return { bg: '#f7fafc', fg: '#4a5568' }
}

const COUNTRY_NAMES = {
  AFG:'Afghanistan',ALB:'Albania',DZA:'Algeria',AGO:'Angola',ARG:'Argentina',ARM:'Armenia',
  AUS:'Australia',AUT:'Austria',AZE:'Azerbaijan',BHR:'Bahrain',BGD:'Bangladesh',BLR:'Belarus',
  BEL:'Belgium',BEN:'Benin',BOL:'Bolivia',BIH:'Bosnia',BWA:'Botswana',BRA:'Brazil',BRN:'Brunei',
  BGR:'Bulgaria',BFA:'Burkina Faso',BDI:'Burundi',KHM:'Cambodia',CMR:'Cameroon',CAN:'Canada',
  CAF:'Central African Republic',TCD:'Chad',CHL:'Chile',CHN:'China',COL:'Colombia',
  COD:'DR Congo',COG:'Congo',CRI:'Costa Rica',HRV:'Croatia',CUB:'Cuba',CYP:'Cyprus',
  CZE:'Czech Republic',DNK:'Denmark',DJI:'Djibouti',DOM:'Dominican Republic',ECU:'Ecuador',
  EGY:'Egypt',SLV:'El Salvador',GNQ:'Equatorial Guinea',ERI:'Eritrea',EST:'Estonia',
  ETH:'Ethiopia',FJI:'Fiji',FIN:'Finland',FRA:'France',GAB:'Gabon',GMB:'Gambia',GEO:'Georgia',
  DEU:'Germany',GHA:'Ghana',GRC:'Greece',GTM:'Guatemala',GIN:'Guinea',GUY:'Guyana',HTI:'Haiti',
  HND:'Honduras',HUN:'Hungary',ISL:'Iceland',IND:'India',IDN:'Indonesia',IRN:'Iran',IRQ:'Iraq',
  IRL:'Ireland',ISR:'Israel',ITA:'Italy',JAM:'Jamaica',JPN:'Japan',JOR:'Jordan',KAZ:'Kazakhstan',
  KEN:'Kenya',PRK:'North Korea',KOR:'South Korea',KWT:'Kuwait',KGZ:'Kyrgyzstan',LAO:'Laos',
  LVA:'Latvia',LBN:'Lebanon',LSO:'Lesotho',LBR:'Liberia',LBY:'Libya',LTU:'Lithuania',
  LUX:'Luxembourg',MDG:'Madagascar',MWI:'Malawi',MYS:'Malaysia',MLI:'Mali',MRT:'Mauritania',
  MEX:'Mexico',MDA:'Moldova',MNG:'Mongolia',MNE:'Montenegro',MAR:'Morocco',MOZ:'Mozambique',
  MMR:'Myanmar',NAM:'Namibia',NPL:'Nepal',NLD:'Netherlands',NZL:'New Zealand',NIC:'Nicaragua',
  NER:'Niger',NGA:'Nigeria',NOR:'Norway',OMN:'Oman',PAK:'Pakistan',PAN:'Panama',PNG:'Papua New Guinea',
  PRY:'Paraguay',PER:'Peru',PHL:'Philippines',POL:'Poland',PRT:'Portugal',QAT:'Qatar',
  ROU:'Romania',RUS:'Russia',RWA:'Rwanda',SAU:'Saudi Arabia',SEN:'Senegal',SRB:'Serbia',
  SLE:'Sierra Leone',SGP:'Singapore',SVK:'Slovakia',SVN:'Slovenia',SOM:'Somalia',ZAF:'South Africa',
  SSD:'South Sudan',ESP:'Spain',LKA:'Sri Lanka',SDN:'Sudan',SUR:'Suriname',SWZ:'Eswatini',
  SWE:'Sweden',CHE:'Switzerland',SYR:'Syria',TWN:'Taiwan',TJK:'Tajikistan',TZA:'Tanzania',
  THA:'Thailand',TGO:'Togo',TTO:'Trinidad and Tobago',TUN:'Tunisia',TUR:'Turkey',TKM:'Turkmenistan',
  UGA:'Uganda',UKR:'Ukraine',ARE:'UAE',GBR:'United Kingdom',USA:'United States',URY:'Uruguay',
  UZB:'Uzbekistan',VEN:'Venezuela',VNM:'Vietnam',YEM:'Yemen',ZMB:'Zambia',ZWE:'Zimbabwe',
  PSE:'Palestine',XKX:'Kosovo',MKD:'North Macedonia',
}

const REGION_MAP = {
  'North America': ['USA','CAN','MEX'],
  'Central America & Caribbean': ['GTM','HND','SLV','NIC','CRI','PAN','CUB','DOM','JAM','TTO','HTI'],
  'South America': ['BRA','ARG','CHL','COL','PER','VEN','ECU','BOL','URY','PRY','GUY','SUR'],
  'Western Europe': ['GBR','FRA','DEU','ITA','ESP','PRT','NLD','BEL','LUX','IRL','AUT','CHE'],
  'Northern Europe': ['SWE','NOR','DNK','FIN','ISL','EST','LVA','LTU'],
  'Eastern Europe': ['POL','CZE','SVK','HUN','ROU','BGR','UKR','BLR','MDA'],
  'Balkans': ['SRB','HRV','BIH','MNE','ALB','MKD','SVN','XKX','GRC','CYP'],
  'Russia & Central Asia': ['RUS','KAZ','UZB','KGZ','TJK','TKM','GEO','ARM','AZE','MNG'],
  'Middle East': ['SAU','IRN','IRQ','ISR','JOR','LBN','SYR','YEM','ARE','QAT','KWT','BHR','OMN','PSE'],
  'South Asia': ['IND','PAK','BGD','LKA','NPL','AFG'],
  'East Asia': ['CHN','JPN','KOR','PRK','TWN'],
  'Southeast Asia': ['IDN','PHL','VNM','THA','MYS','SGP','MMR','KHM','LAO','BRN'],
  'Oceania': ['AUS','NZL','FJI','PNG'],
  'North Africa': ['EGY','LBY','TUN','DZA','MAR'],
  'West Africa': ['NGA','GHA','SEN','MLI','BFA','NER','BEN','TGO','GMB','SLE','LBR','GIN','GNQ','CMR'],
  'East Africa': ['KEN','ETH','TZA','UGA','RWA','SOM','SSD','SDN','DJI','ERI','BDI'],
  'Southern Africa': ['ZAF','ZWE','ZMB','MOZ','BWA','NAM','LSO','SWZ','MWI','MDG','AGO','COD','COG'],
}

const CODE_TO_REGION = {}
for (const [region, codes] of Object.entries(REGION_MAP)) {
  for (const code of codes) CODE_TO_REGION[code] = region
}

const statusColors = {
  completed: { border: '#38a169', bg: '#f0fff4', fg: '#276749' },
  upcoming:  { border: '#3182ce', bg: '#ebf8ff', fg: '#2c5282' },
  disputed:  { border: '#e53e3e', bg: '#fff5f5', fg: '#c53030' },
  scheduled: { border: '#3182ce', bg: '#ebf8ff', fg: '#2c5282' },
  ongoing:   { border: '#d69e2e', bg: '#fffff0', fg: '#975a16' },
}
const defaultStatus = { border: '#4a5568', bg: '#ebf8ff', fg: '#2c5282' }

const TABS = ['OVERVIEW', 'LEADERS', 'ELECTIONS', 'POLITICAL EVENTS']

const CATEGORIES = [
  { key: 'all', label: 'ALL' },
  { key: 'head_of_state', label: 'HEADS OF STATE', color: '#2c5282' },
  { key: 'head_of_government', label: 'HEADS OF GOV', color: '#2b6cb0' },
  { key: 'cabinet', label: 'CABINET', color: '#2b6cb0' },
  { key: 'business', label: 'BUSINESS', color: '#975a16' },
  { key: 'tech_leader', label: 'TECH', color: '#6b46c1' },
  { key: 'military', label: 'MILITARY', color: '#c53030' },
  { key: 'intelligence', label: 'INTELLIGENCE', color: '#553c9a' },
  { key: 'central_bank', label: 'CENTRAL BANK', color: '#276749' },
  { key: 'influential', label: 'INFLUENTIAL', color: '#d69e2e' },
]

const categoryColorMap = {
  head_of_state: { bg: '#ebf8ff', fg: '#2c5282' },
  head_of_government: { bg: '#ebf8ff', fg: '#2b6cb0' },
  cabinet: { bg: '#ebf8ff', fg: '#2b6cb0' },
  business: { bg: '#fffff0', fg: '#975a16' },
  tech_leader: { bg: '#faf5ff', fg: '#6b46c1' },
  military: { bg: '#fff5f5', fg: '#c53030' },
  intelligence: { bg: '#faf5ff', fg: '#553c9a' },
  central_bank: { bg: '#f0fff4', fg: '#276749' },
  influential: { bg: '#fffff0', fg: '#d69e2e' },
}

const CATEGORY_LABELS = {
  head_of_state: 'Heads of State',
  head_of_government: 'Heads of Government',
  cabinet: 'Cabinet',
  business: 'Business',
  tech_leader: 'Technology',
  military: 'Military',
  intelligence: 'Intelligence',
  central_bank: 'Central Bank',
  influential: 'Influential',
}

const s = {
  page: { minHeight: '100vh', background: '#ffffff', color: '#4a5568', fontFamily: "'Inter', -apple-system, sans-serif", fontSize: '13px', display: 'flex', flexDirection: 'column' },

  topBar: {
    display: 'flex', alignItems: 'center', gap: '12px',
    height: '36px', padding: '0 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', fontSize: '11px', flexShrink: 0,
  },
  backBtn: { background: 'none', border: 'none', color: '#4a5568', cursor: 'pointer', fontSize: '11px', padding: '0' },
  pageTitle: { fontWeight: '700', color: '#1a202c', fontSize: '14px', letterSpacing: '1px' },

  statBar: { display: 'flex', borderBottom: '1px solid #e2e8f0', flexShrink: 0, background: '#f8f9fa' },
  statItem: (clickable) => ({
    padding: '8px 16px', borderRight: '1px solid #e2e8f0', flex: 1,
    cursor: clickable ? 'pointer' : 'default', transition: 'background 0.1s',
  }),
  statVal: { fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '600', color: '#1a202c' },
  statLbl: { fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', marginTop: '1px' },

  tabBar: {
    display: 'flex', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa', flexShrink: 0,
  },
  tab: (active) => ({
    padding: '8px 20px', fontSize: '10px', fontWeight: '600', letterSpacing: '1px',
    cursor: 'pointer', background: 'none', border: 'none',
    color: active ? '#1a202c' : '#4a5568',
    borderBottom: active ? '2px solid #2c5282' : '2px solid transparent',
    transition: 'color 0.15s',
  }),

  filterRow: {
    display: 'flex', alignItems: 'center', gap: '10px',
    padding: '6px 16px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa', flexShrink: 0,
  },
  filterLabel: { fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600' },
  filterInput: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', borderRadius: '2px',
    color: '#4a5568', padding: '4px 8px', fontSize: '11px', outline: 'none',
  },

  body: { flex: 1, overflow: 'auto', padding: '0 16px 24px' },

  grid3: { display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '1px', marginTop: '8px' },

  card: {
    background: '#f8f9fa', border: '1px solid #e2e8f0', padding: '12px',
    transition: 'background 0.1s',
  },

  badge: (bg, fg) => ({
    fontSize: '8px', padding: '1px 5px', borderRadius: '2px',
    fontWeight: '600', textTransform: 'uppercase', background: bg, color: fg,
    display: 'inline-block',
  }),
  chip: {
    fontSize: '8px', padding: '1px 5px', borderRadius: '2px', fontWeight: '500',
    background: '#e2e8f0', color: '#4a5568', display: 'inline-block',
  },

  truncate2: { overflow: 'hidden', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' },

  timelineCard: (borderColor) => ({
    background: '#f8f9fa', border: '1px solid #e2e8f0', borderLeft: '3px solid ' + borderColor,
    padding: '12px 14px', marginBottom: '1px', marginLeft: '20px', position: 'relative',
  }),
  timelineLine: {
    position: 'absolute', left: '8px', top: 0, bottom: 0, width: '2px', background: '#e2e8f0',
  },
  timelineDot: (color) => ({
    position: 'absolute', left: '5px', top: '18px', width: '8px', height: '8px',
    borderRadius: '50%', background: color, border: '2px solid #ffffff',
  }),

  feedCard: {
    display: 'flex', gap: '0', background: '#f8f9fa', border: '1px solid #e2e8f0',
    marginBottom: '1px', overflow: 'hidden',
  },
  feedBar: (color) => ({
    width: '4px', flexShrink: 0, background: color,
  }),
  feedContent: { padding: '10px 14px', flex: 1, minWidth: 0 },

  panelTitle: { fontSize: '10px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '700', fontFamily: "'JetBrains Mono', monospace" },
}

const formatDate = (d) => {
  if (!d) return '-'
  try {
    return new Date(d).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })
  } catch { return d }
}

const formatSince = (d) => {
  if (!d) return ''
  try {
    return 'Since ' + new Date(d).toLocaleDateString('en-US', { year: 'numeric', month: 'short' })
  } catch { return '' }
}

const approvalColor = (pct) => {
  if (pct > 60) return '#48bb78'
  if (pct >= 40) return '#d69e2e'
  return '#e53e3e'
}

export default function ActorsPage() {
  const navigate = useNavigate()
  const [activeTab, setActiveTab] = useState(0)
  const [overview, setOverview] = useState({})
  const [leaders, setLeaders] = useState(null)
  const [elections, setElections] = useState(null)
  const [events, setEvents] = useState(null)

  const [loadingTab, setLoadingTab] = useState(false)

  const [searchQuery, setSearchQuery] = useState('')
  const [ideologyFilter, setIdeologyFilter] = useState('all')
  const [eventTypeFilter, setEventTypeFilter] = useState('all')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [regionFilter, setRegionFilter] = useState('all')

  useEffect(() => {
    fetch('/api/political/overview').then(r => r.json()).then(d => setOverview(d)).catch(() => {})
    fetch('/api/political/leaders').then(r => r.json()).then(d => {
      setLeaders(Array.isArray(d) ? d : [])
    }).catch(() => setLeaders([]))
  }, [])

  useEffect(() => {
    if (activeTab === 2 && elections === null) {
      setLoadingTab(true)
      fetch('/api/political/elections').then(r => r.json()).then(d => {
        setElections(Array.isArray(d) ? d : [])
        setLoadingTab(false)
      }).catch(() => { setElections([]); setLoadingTab(false) })
    }
    if (activeTab === 3 && events === null) {
      setLoadingTab(true)
      fetch('/api/political/events').then(r => r.json()).then(d => {
        setEvents(Array.isArray(d) ? d : [])
        setLoadingTab(false)
      }).catch(() => { setEvents([]); setLoadingTab(false) })
    }
  }, [activeTab, elections, events])

  const leaderCount = overview.leaders_tracked || (leaders ? leaders.length : '-')
  const countriesCovered = overview.countries_covered || (leaders ? new Set(leaders.map(l => l.country_code)).size : '-')
  const electionCount = overview.upcoming_elections || '-'
  const eventCount = overview.recent_political_events || '-'

  const catCounts = useMemo(() => {
    if (!leaders) return {}
    const counts = {}
    leaders.forEach(l => { const c = l.category || 'head_of_state'; counts[c] = (counts[c] || 0) + 1 })
    return counts
  }, [leaders])

  const regionCounts = useMemo(() => {
    if (!leaders) return {}
    const counts = {}
    const seen = new Set()
    leaders.forEach(l => {
      const r = CODE_TO_REGION[l.country_code]
      if (r && !seen.has(l.country_code)) {
        seen.add(l.country_code)
        counts[r] = (counts[r] || 0) + 1
      }
    })
    return counts
  }, [leaders])

  const approvalRanked = useMemo(() => {
    if (!leaders) return { top: [], bottom: [] }
    const withApproval = leaders.filter(l =>
      typeof l.approval_rating === 'number' &&
      (l.category === 'head_of_state' || l.category === 'head_of_government')
    )
    const sorted = [...withApproval].sort((a, b) => b.approval_rating - a.approval_rating)
    return {
      top: sorted.slice(0, 8),
      bottom: sorted.slice(-8).reverse(),
    }
  }, [leaders])

  const renderOverview = () => {
    if (!leaders) return <div style={{ padding: '40px', textAlign: 'center', color: '#a0aec0' }}>Loading...</div>

    const catData = Object.entries(catCounts)
      .map(([key, count]) => ({ name: CATEGORY_LABELS[key] || key, count, key, color: (categoryColorMap[key] || {}).fg || '#4a5568' }))
      .sort((a, b) => b.count - a.count)

    const regionData = Object.entries(regionCounts)
      .map(([name, count]) => ({ name: name.length > 20 ? name.slice(0, 18) + '..' : name, fullName: name, count }))
      .sort((a, b) => b.count - a.count)

    const ideologyCounts = {}
    leaders.forEach(l => {
      if (l.ideology && l.ideology !== 'Unknown') {
        ideologyCounts[l.ideology] = (ideologyCounts[l.ideology] || 0) + 1
      }
    })
    const topIdeologies = Object.entries(ideologyCounts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 12)
      .map(([name, count]) => ({ name: name.length > 24 ? name.slice(0, 22) + '..' : name, count, style: getIdeologyColor(name) }))

    return (
      <div style={{ flex: 1, overflow: 'auto', padding: '16px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
          {/* Category Distribution */}
          <div style={{ background: '#f8f9fa', border: '1px solid #e2e8f0', padding: '16px' }}>
            <div style={{ ...s.panelTitle, marginBottom: '12px' }}>Category Distribution</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {catData.map(d => (
                <div key={d.key} style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}
                  onClick={() => { setCategoryFilter(d.key); setActiveTab(1) }}>
                  <div style={{ width: '100px', fontSize: '10px', color: '#4a5568', textAlign: 'right', flexShrink: 0 }}>
                    {d.name}
                  </div>
                  <div style={{ flex: 1, height: '16px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
                    <div style={{ width: `${(d.count / (leaders.length || 1)) * 100}%`, height: '100%', background: d.color, borderRadius: '2px', minWidth: '2px', transition: 'width 0.3s' }} />
                  </div>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', color: '#1a202c', fontWeight: '600', minWidth: '24px' }}>
                    {d.count}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Regional Coverage */}
          <div style={{ background: '#f8f9fa', border: '1px solid #e2e8f0', padding: '16px' }}>
            <div style={{ ...s.panelTitle, marginBottom: '12px' }}>Regional Coverage (Countries)</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {regionData.map(d => (
                <div key={d.fullName} style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}
                  onClick={() => { setRegionFilter(d.fullName); setActiveTab(1) }}>
                  <div style={{ width: '130px', fontSize: '10px', color: '#4a5568', textAlign: 'right', flexShrink: 0 }}>
                    {d.name}
                  </div>
                  <div style={{ flex: 1, height: '16px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
                    <div style={{ width: `${(d.count / Math.max(...regionData.map(r => r.count), 1)) * 100}%`, height: '100%', background: '#2c5282', borderRadius: '2px', minWidth: '2px', transition: 'width 0.3s' }} />
                  </div>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', color: '#1a202c', fontWeight: '600', minWidth: '18px' }}>
                    {d.count}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Highest Approval */}
          <div style={{ background: '#f8f9fa', border: '1px solid #e2e8f0', padding: '16px' }}>
            <div style={{ ...s.panelTitle, marginBottom: '12px' }}>Highest Approval Ratings</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
              {approvalRanked.top.map((l, i) => (
                <div key={l.id} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 0', cursor: 'pointer' }}
                  onClick={() => navigate(`/leader/${l.id}`)}>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', color: '#a0aec0', width: '14px' }}>{i + 1}</span>
                  <span style={{ ...s.badge('#1a202c', '#2b6cb0'), fontFamily: "'JetBrains Mono', monospace", fontSize: '8px', cursor: 'pointer' }}
                    onClick={e => { e.stopPropagation(); navigate(`/country/${l.country_code}`) }}>
                    {l.country_code}
                  </span>
                  <span style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {l.name}
                  </span>
                  <span style={{ fontSize: '9px', color: '#718096', marginRight: '4px' }}>{l.title}</span>
                  <div style={{ width: '60px', height: '4px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden', flexShrink: 0 }}>
                    <div style={{ width: `${l.approval_rating}%`, height: '100%', background: approvalColor(l.approval_rating), borderRadius: '2px' }} />
                  </div>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '600', color: approvalColor(l.approval_rating), minWidth: '30px', textAlign: 'right' }}>
                    {l.approval_rating}%
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Lowest Approval */}
          <div style={{ background: '#f8f9fa', border: '1px solid #e2e8f0', padding: '16px' }}>
            <div style={{ ...s.panelTitle, marginBottom: '12px' }}>Lowest Approval Ratings</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
              {approvalRanked.bottom.map((l, i) => (
                <div key={l.id} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 0', cursor: 'pointer' }}
                  onClick={() => navigate(`/leader/${l.id}`)}>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', color: '#a0aec0', width: '14px' }}>{i + 1}</span>
                  <span style={{ ...s.badge('#1a202c', '#2b6cb0'), fontFamily: "'JetBrains Mono', monospace", fontSize: '8px', cursor: 'pointer' }}
                    onClick={e => { e.stopPropagation(); navigate(`/country/${l.country_code}`) }}>
                    {l.country_code}
                  </span>
                  <span style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {l.name}
                  </span>
                  <span style={{ fontSize: '9px', color: '#718096', marginRight: '4px' }}>{l.title}</span>
                  <div style={{ width: '60px', height: '4px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden', flexShrink: 0 }}>
                    <div style={{ width: `${l.approval_rating}%`, height: '100%', background: approvalColor(l.approval_rating), borderRadius: '2px' }} />
                  </div>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', fontWeight: '600', color: approvalColor(l.approval_rating), minWidth: '30px', textAlign: 'right' }}>
                    {l.approval_rating}%
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Ideology Spectrum */}
          <div style={{ background: '#f8f9fa', border: '1px solid #e2e8f0', padding: '16px', gridColumn: '1 / -1' }}>
            <div style={{ ...s.panelTitle, marginBottom: '12px' }}>Ideology Spectrum</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {topIdeologies.map(d => (
                <div key={d.name} style={{ display: 'flex', alignItems: 'center', gap: '4px', padding: '4px 10px', borderRadius: '2px', background: d.style.bg, border: `1px solid ${d.style.fg}22`, cursor: 'pointer' }}
                  onClick={() => { setIdeologyFilter(d.name); setActiveTab(1) }}>
                  <span style={{ fontSize: '10px', color: d.style.fg, fontWeight: '600' }}>{d.name}</span>
                  <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '9px', color: d.style.fg, opacity: 0.7 }}>{d.count}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    )
  }

  const renderLeaders = () => {
    if (!leaders) return null
    const ideologies = [...new Set(leaders.map(l => l.ideology).filter(Boolean))].sort()
    const regions = [...new Set(Object.values(CODE_TO_REGION))].sort()

    const filtered = leaders.filter(l => {
      if (searchQuery) {
        const q = searchQuery.toLowerCase()
        const nameMatch = (l.name || '').toLowerCase().includes(q)
        const codeMatch = (l.country_code || '').toLowerCase() === q || (l.country_code || '').toLowerCase().includes(q)
        const countryMatch = (COUNTRY_NAMES[l.country_code] || '').toLowerCase().includes(q)
        const titleMatch = (l.title || '').toLowerCase().includes(q)
        if (!nameMatch && !codeMatch && !countryMatch && !titleMatch) return false
      }
      if (ideologyFilter !== 'all' && l.ideology !== ideologyFilter) return false
      if (categoryFilter !== 'all' && l.category !== categoryFilter) return false
      if (regionFilter !== 'all' && CODE_TO_REGION[l.country_code] !== regionFilter) return false
      return true
    }).sort((a, b) => (a.country_code || '').localeCompare(b.country_code || ''))

    return (
      <React.Fragment>
        <div style={{ display: 'flex', borderBottom: '1px solid #e2e8f0', background: '#ffffff', overflowX: 'auto', flexShrink: 0 }}>
          {CATEGORIES.map(cat => {
            const count = cat.key === 'all' ? leaders.length : (catCounts[cat.key] || 0)
            if (cat.key !== 'all' && count === 0) return null
            const active = categoryFilter === cat.key
            return (
              <div key={cat.key} onClick={() => setCategoryFilter(cat.key)}
                style={{ padding: '6px 14px', fontSize: '9px', fontWeight: '700', cursor: 'pointer', letterSpacing: '0.5px',
                  color: active ? (cat.color || '#1a202c') : '#a0aec0', borderBottom: active ? `2px solid ${cat.color || '#1a202c'}` : '2px solid transparent',
                  whiteSpace: 'nowrap', display: 'flex', alignItems: 'center', gap: '4px' }}>
                {cat.label}
                <span style={{ fontSize: '8px', fontFamily: "'JetBrains Mono', monospace", color: active ? (cat.color || '#1a202c') : '#cbd5e0' }}>
                  {count}
                </span>
              </div>
            )
          })}
        </div>
        <div style={s.filterRow}>
          <span style={s.filterLabel}>Search</span>
          <input
            style={{ ...s.filterInput, width: '180px' }}
            placeholder="Name, country, title..."
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
          />
          <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
          <span style={s.filterLabel}>Region</span>
          <select style={s.filterInput} value={regionFilter} onChange={e => setRegionFilter(e.target.value)}>
            <option value="all">All Regions</option>
            {regions.map(r => <option key={r} value={r}>{r}</option>)}
          </select>
          <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
          <span style={s.filterLabel}>Ideology</span>
          <select style={s.filterInput} value={ideologyFilter} onChange={e => setIdeologyFilter(e.target.value)}>
            <option value="all">All</option>
            {ideologies.map(i => <option key={i} value={i}>{i}</option>)}
          </select>
          <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#4a5568' }}>{filtered.length} leaders</span>
        </div>
        <div style={s.body}>
          <div style={s.grid3}>
            {filtered.map((leader, idx) => {
              const ic = getIdeologyColor(leader.ideology)
              const approval = typeof leader.approval_rating === 'number' ? leader.approval_rating : null
              const catStyle = categoryColorMap[leader.category] || { bg: '#f7fafc', fg: '#4a5568' }
              return (
                <div key={leader.id || idx} style={{ ...s.card, borderLeft: `3px solid ${catStyle.fg}`, cursor: 'pointer' }}
                  onClick={() => navigate(`/leader/${leader.id}`)}
                  onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'}
                  onMouseOut={e => e.currentTarget.style.background = '#f8f9fa'}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                    <span style={{ ...s.badge('#1a202c', '#2b6cb0'), fontFamily: "'JetBrains Mono', monospace", fontSize: '9px', cursor: 'pointer' }}
                      onClick={e => { e.stopPropagation(); navigate(`/country/${leader.country_code}`) }}>
                      {leader.country_code || '??'}
                    </span>
                    <span style={{ fontSize: '9px', color: '#718096' }}>{COUNTRY_NAMES[leader.country_code] || ''}</span>
                    <span style={{ flex: 1 }} />
                    <span style={s.badge(catStyle.bg, catStyle.fg)}>{(leader.category || 'head_of_state').replace(/_/g, ' ')}</span>
                  </div>
                  <div style={{ fontSize: '14px', fontWeight: '700', color: '#1a202c', marginBottom: '2px' }}>
                    {leader.name}
                  </div>
                  <div style={{ fontSize: '11px', color: '#4a5568', marginBottom: '4px' }}>
                    {leader.title}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '4px', flexWrap: 'wrap' }}>
                    {leader.party && leader.party !== 'Independent' && (
                      <span style={{ fontSize: '10px', color: '#718096' }}>{leader.party}</span>
                    )}
                    {leader.ideology && leader.ideology !== 'Unknown' && (
                      <span style={{ ...s.badge(ic.bg, ic.fg), marginLeft: 'auto' }}>{leader.ideology}</span>
                    )}
                  </div>
                  {approval !== null && (
                    <div style={{ marginBottom: '4px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <div style={{ flex: 1, height: '4px', background: '#e2e8f0', borderRadius: '2px', overflow: 'hidden' }}>
                          <div style={{ width: Math.min(approval, 100) + '%', height: '100%', background: approvalColor(approval), borderRadius: '2px' }} />
                        </div>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', color: approvalColor(approval), fontWeight: '600', minWidth: '32px', textAlign: 'right' }}>
                          {approval}%
                        </span>
                      </div>
                    </div>
                  )}
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '4px' }}>
                    {leader.in_office_since && (
                      <span style={{ fontSize: '9px', color: '#4a5568', fontFamily: "'JetBrains Mono', monospace" }}>
                        {formatSince(leader.in_office_since)}
                      </span>
                    )}
                    <span style={{ fontSize: '9px', color: '#2b6cb0', marginLeft: 'auto', cursor: 'pointer' }}
                      onClick={e => { e.stopPropagation(); navigate(`/country/${leader.country_code}`) }}>
                      View Country →
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
          {filtered.length === 0 && (
            <div style={{ padding: '40px', textAlign: 'center', color: '#a0aec0' }}>No leaders match filters</div>
          )}
        </div>
      </React.Fragment>
    )
  }

  const renderElections = () => {
    if (!elections) return null

    const sorted = [...elections].sort((a, b) => {
      const sa = (a.status || '').toLowerCase()
      const sb = (b.status || '').toLowerCase()
      const isUpA = sa === 'upcoming' || sa === 'scheduled'
      const isUpB = sb === 'upcoming' || sb === 'scheduled'
      if (isUpA && !isUpB) return -1
      if (!isUpA && isUpB) return 1
      return new Date(b.election_date || 0) - new Date(a.election_date || 0)
    })

    return (
      <div style={s.body}>
        <div style={{ position: 'relative', marginTop: '12px' }}>
          <div style={s.timelineLine} />
          {sorted.map((el, idx) => {
            const st = statusColors[(el.status || '').toLowerCase()] || defaultStatus
            return (
              <div key={el.id || idx} style={{ position: 'relative', marginBottom: '2px' }}>
                <div style={s.timelineDot(st.border)} />
                <div style={{ ...s.timelineCard(st.border), cursor: 'pointer' }}
                  onClick={() => el.country_code && navigate(`/country/${el.country_code}`)}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px', flexWrap: 'wrap' }}>
                    <span style={{ ...s.badge('#1a202c', '#2b6cb0'), fontFamily: "'JetBrains Mono', monospace", fontSize: '9px' }}>
                      {el.country_code || '??'}
                    </span>
                    <span style={{ fontSize: '9px', color: '#718096' }}>{COUNTRY_NAMES[el.country_code] || ''}</span>
                    {el.election_type && (
                      <span style={s.badge('#ebf8ff', '#2c5282')}>{el.election_type}</span>
                    )}
                    <span style={s.badge(st.bg, st.fg)}>{el.status || 'unknown'}</span>
                    <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#4a5568', fontFamily: "'JetBrains Mono', monospace" }}>
                      {formatDate(el.election_date)}
                    </span>
                  </div>
                  {el.winner_name && (
                    <div style={{ fontSize: '12px', color: '#1a202c', fontWeight: '600', marginBottom: '2px' }}>
                      {el.winner_name}
                      {el.winner_party && <span style={{ color: '#718096', fontWeight: '400' }}> ({el.winner_party})</span>}
                    </div>
                  )}
                  {el.result_summary && (
                    <div style={{ fontSize: '10px', color: '#4a5568', lineHeight: '1.4', marginBottom: '2px' }}>
                      {el.result_summary}
                    </div>
                  )}
                  {el.turnout_pct != null && (
                    <div style={{ fontSize: '10px', color: '#4a5568' }}>
                      Turnout: <span style={{ fontFamily: "'JetBrains Mono', monospace", color: '#4a5568' }}>{el.turnout_pct}%</span>
                    </div>
                  )}
                </div>
              </div>
            )
          })}
          {sorted.length === 0 && (
            <div style={{ padding: '40px', textAlign: 'center', color: '#a0aec0', marginLeft: '20px' }}>No elections data</div>
          )}
        </div>
      </div>
    )
  }

  const renderEvents = () => {
    if (!events) return null
    const eventTypes = [...new Set(events.map(e => e.event_type).filter(Boolean))].sort()

    const filtered = events.filter(e => {
      if (eventTypeFilter !== 'all' && e.event_type !== eventTypeFilter) return false
      return true
    }).sort((a, b) => new Date(b.event_date || 0) - new Date(a.event_date || 0))

    const sevColor = (sev) => {
      const v = typeof sev === 'number' ? sev : 0.5
      if (v > 0.7) return '#e53e3e'
      if (v > 0.4) return '#d69e2e'
      return '#3182ce'
    }

    return (
      <React.Fragment>
        <div style={s.filterRow}>
          <span style={s.filterLabel}>Event Type</span>
          <select style={s.filterInput} value={eventTypeFilter} onChange={e => setEventTypeFilter(e.target.value)}>
            <option value="all">All Types</option>
            {eventTypes.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
          <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#4a5568' }}>{filtered.length} events</span>
        </div>
        <div style={s.body}>
          <div style={{ marginTop: '8px' }}>
            {filtered.map((ev, idx) => (
              <div key={ev.id || idx} style={s.feedCard}>
                <div style={s.feedBar(sevColor(ev.severity))} />
                <div style={s.feedContent}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px', flexWrap: 'wrap' }}>
                    {ev.country_code && (
                      <span style={{ ...s.badge('#1a202c', '#2b6cb0'), fontFamily: "'JetBrains Mono', monospace", fontSize: '9px', cursor: 'pointer' }}
                        onClick={() => navigate(`/country/${ev.country_code}`)}>
                        {ev.country_code}
                      </span>
                    )}
                    {ev.country_code && (
                      <span style={{ fontSize: '9px', color: '#718096' }}>{COUNTRY_NAMES[ev.country_code] || ''}</span>
                    )}
                    {ev.event_type && (
                      <span style={s.badge('#faf5ff', '#6b46c1')}>{ev.event_type}</span>
                    )}
                    <span style={{ marginLeft: 'auto', fontSize: '10px', color: '#4a5568', fontFamily: "'JetBrains Mono', monospace" }}>
                      {formatDate(ev.event_date)}
                    </span>
                  </div>
                  <div style={{ fontSize: '13px', fontWeight: '600', color: '#1a202c', marginBottom: '4px' }}>
                    {ev.title}
                  </div>
                  {ev.description && (
                    <div style={{ fontSize: '11px', color: '#4a5568', lineHeight: '1.5', ...s.truncate2 }}>
                      {ev.description}
                    </div>
                  )}
                  {ev.impact_assessment && (
                    <div style={{ fontSize: '10px', color: '#718096', marginTop: '4px', fontStyle: 'italic' }}>
                      {ev.impact_assessment}
                    </div>
                  )}
                  {ev.related_leaders && ev.related_leaders.length > 0 && (
                    <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap', marginTop: '6px' }}>
                      {(Array.isArray(ev.related_leaders) ? ev.related_leaders : []).map((l, i) => (
                        <span key={i} style={s.chip}>{l}</span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {filtered.length === 0 && (
              <div style={{ padding: '40px', textAlign: 'center', color: '#a0aec0' }}>No political events</div>
            )}
          </div>
        </div>
      </React.Fragment>
    )
  }

  return (
    <div style={s.page}>
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>&larr; DASHBOARD</button>
        <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
        <span style={s.pageTitle}>PEOPLE & POWER</span>
      </div>

      <div style={s.statBar}>
        <div style={s.statItem(true)} onClick={() => setActiveTab(1)}
          onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'} onMouseOut={e => e.currentTarget.style.background = '#f8f9fa'}>
          <div style={s.statVal}>{leaderCount}</div>
          <div style={s.statLbl}>Leaders Tracked</div>
        </div>
        <div style={s.statItem(true)} onClick={() => setActiveTab(1)}
          onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'} onMouseOut={e => e.currentTarget.style.background = '#f8f9fa'}>
          <div style={{ ...s.statVal, color: '#2c5282' }}>{countriesCovered}</div>
          <div style={s.statLbl}>Countries Covered</div>
        </div>
        <div style={s.statItem(true)} onClick={() => setActiveTab(2)}
          onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'} onMouseOut={e => e.currentTarget.style.background = '#f8f9fa'}>
          <div style={{ ...s.statVal, color: '#6b46c1' }}>{electionCount}</div>
          <div style={s.statLbl}>Upcoming Elections</div>
        </div>
        <div style={{ ...s.statItem(true), borderRight: 'none' }} onClick={() => setActiveTab(3)}
          onMouseOver={e => e.currentTarget.style.background = '#f1f3f5'} onMouseOut={e => e.currentTarget.style.background = '#f8f9fa'}>
          <div style={{ ...s.statVal, color: '#c53030' }}>{eventCount}</div>
          <div style={s.statLbl}>Political Events</div>
        </div>
      </div>

      <div style={s.tabBar}>
        {TABS.map((tab, idx) => (
          <button key={tab} style={s.tab(activeTab === idx)} onClick={() => setActiveTab(idx)}>
            {tab}
          </button>
        ))}
      </div>

      {loadingTab && (
        <div style={{ padding: '40px 16px', color: '#4a5568', textAlign: 'center' }}>Loading...</div>
      )}

      {!loadingTab && activeTab === 0 && renderOverview()}
      {!loadingTab && activeTab === 1 && renderLeaders()}
      {!loadingTab && activeTab === 2 && renderElections()}
      {!loadingTab && activeTab === 3 && renderEvents()}
    </div>
  )
}
