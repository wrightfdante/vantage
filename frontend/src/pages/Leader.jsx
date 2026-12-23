import React, { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer } from 'recharts'
import { riskColor, sentimentColor, fmtDate, timeAgo } from '../utils'

const TABS = ['OVERVIEW', 'NEWS & ARTICLES', 'CORRELATIONS', 'POLITICAL EVENTS', 'SENTIMENT']

const CATEGORY_COLORS = {
  head_of_state: { bg: '#ebf8ff', fg: '#2c5282' },
  business: { bg: '#faf5ff', fg: '#6b46c1' },
  military: { bg: '#fff5f5', fg: '#c53030' },
  intelligence: { bg: '#1a202c', fg: '#ffffff' },
  central_bank: { bg: '#fffff0', fg: '#975a16' },
  tech_leader: { bg: '#f0fff4', fg: '#38a169' },
}

export default function LeaderPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [tab, setTab] = useState(0)

  useEffect(() => {
    fetch(`/api/political/leaders/${id}`).then(r => r.json()).then(setData).catch(console.error)
  }, [id])

  if (!data?.leader) return (
    <div style={s.page}><div style={{ padding: '40px 16px', color: '#4a5568', fontSize: '13px' }}>Loading leader profile...</div></div>
  )

  const { leader, articles = [], sentiment_avg, article_count, political_events = [], country_risk, correlations = [], sentiment_trend = [], country_profile } = data

  const catStyle = CATEGORY_COLORS[leader.category] || CATEGORY_COLORS.head_of_state
  const yearsInOffice = leader.in_office_since
    ? ((Date.now() - new Date(leader.in_office_since).getTime()) / (365.25 * 86400000)).toFixed(1)
    : null

  const riskItems = country_risk ? [
    { label: 'Overall', value: country_risk.overall },
    { label: 'Conflict', value: country_risk.conflict },
    { label: 'Cyber', value: country_risk.cyber },
    { label: 'Economic', value: country_risk.economic },
    { label: 'Political', value: country_risk.political },
  ] : []

  return (
    <div style={s.page}>
      {/* Navigation */}
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/actors')}>{'<-'} PEOPLE</button>
        <span style={{ fontSize: '11px', color: '#a0aec0' }}>|</span>
        <button style={s.backBtn} onClick={() => navigate(`/country/${leader.country_code}`)}>
          {leader.country_code} Country Profile {'->'}
        </button>
      </div>

      {/* Header */}
      <div style={s.header}>
        <div style={{ flex: 1 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '6px', flexWrap: 'wrap' }}>
            <span style={s.countryBadge} onClick={() => navigate(`/country/${leader.country_code}`)}
              title={`View ${leader.country} profile`}>{leader.country_code}</span>
            <h1 style={s.name}>{leader.name}</h1>
            <span style={{ ...s.categoryBadge, background: catStyle.bg, color: catStyle.fg }}>
              {(leader.category || 'head_of_state').replace(/_/g, ' ')}
            </span>
            {leader.ideology && (
              <span style={s.ideologyTag}>{leader.ideology}</span>
            )}
          </div>
          <div style={s.subtitle}>
            <span>{leader.title}</span>
            {leader.party && <><span style={{ color: '#cbd5e0' }}>|</span><span>{leader.party}</span></>}
            <span style={{ color: '#cbd5e0' }}>|</span>
            <span style={{ cursor: 'pointer', color: '#2c5282', textDecoration: 'underline' }}
              onClick={() => navigate(`/country/${leader.country_code}`)}>{leader.country}</span>
          </div>
          <div style={s.metaRow}>
            {leader.in_office_since && (
              <span>In office since {fmtDate(leader.in_office_since)}
                {yearsInOffice && <span style={{ color: '#a0aec0' }}> ({yearsInOffice} years)</span>}
              </span>
            )}
            <span style={{ color: '#a0aec0', fontSize: '10px' }}>Source: Vantage Intelligence Database</span>
          </div>
        </div>
        <div style={s.approvalBox}>
          <div style={s.approvalLabel}>APPROVAL RATING</div>
          <div style={{ ...s.approvalValue, color: leader.approval_rating != null ? riskColor(100 - leader.approval_rating) : '#a0aec0' }}>
            {leader.approval_rating != null ? `${leader.approval_rating}%` : 'N/A'}
          </div>
          {leader.approval_rating != null && (
            <div style={s.approvalBar}>
              <div style={{ width: `${leader.approval_rating}%`, height: '100%', background: riskColor(100 - leader.approval_rating), borderRadius: '2px', transition: 'width 0.5s' }} />
            </div>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div style={s.tabBar}>
        {TABS.map((t, i) => (
          <button key={t} style={{ ...s.tabBtn, ...(tab === i ? s.tabActive : {}) }} onClick={() => setTab(i)}>{t}</button>
        ))}
      </div>

      {/* Tab content */}
      {tab === 0 && <OverviewTab leader={leader} articles={articles} correlations={correlations}
        sentimentAvg={sentiment_avg} articleCount={article_count} riskItems={riskItems}
        countryRisk={country_risk} navigate={navigate} />}
      {tab === 1 && <ArticlesTab articles={articles} leader={leader} navigate={navigate} />}
      {tab === 2 && <CorrelationsTab correlations={correlations} navigate={navigate} />}
      {tab === 3 && <EventsTab events={political_events} leader={leader} />}
      {tab === 4 && <SentimentTab trend={sentiment_trend} sentimentAvg={sentiment_avg} leader={leader} />}
    </div>
  )
}

/* ---- OVERVIEW TAB ---- */
function OverviewTab({ leader, articles, correlations, sentimentAvg, articleCount, riskItems, countryRisk, navigate }) {
  const stats = [
    { label: 'Articles', value: articleCount, color: '#2c5282' },
    { label: 'Correlations', value: correlations.length, color: '#6b46c1' },
    { label: 'Avg Sentiment', value: sentimentAvg != null ? (sentimentAvg > 0 ? '+' : '') + sentimentAvg.toFixed(2) : 'N/A', color: sentimentColor(sentimentAvg || 0) },
  ]

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginTop: '12px' }}>
      {/* Left: Stats + Risk */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        {/* Key Stats */}
        <div style={s.panel}>
          <div style={s.panelHead}>Key Statistics</div>
          <div style={{ display: 'flex', gap: '0' }}>
            {stats.map(st => (
              <div key={st.label} style={s.statCell}>
                <div style={{ fontSize: '22px', fontWeight: '800', fontFamily: "'JetBrains Mono', monospace", color: st.color }}>{st.value}</div>
                <div style={{ fontSize: '10px', fontWeight: '600', color: '#718096', textTransform: 'uppercase', letterSpacing: '0.5px', marginTop: '2px' }}>{st.label}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Country Risk */}
        {riskItems.length > 0 && (
          <div style={s.panel}>
            <div style={s.panelHead}>
              Country Risk Summary -- {leader.country_code}
              <span style={{ float: 'right', fontWeight: '400', fontSize: '10px', color: '#2c5282', cursor: 'pointer' }}
                onClick={() => navigate(`/country/${leader.country_code}`)}>View Full Profile {'->'}</span>
            </div>
            <div style={{ padding: '12px 16px' }}>
              {riskItems.map(r => (
                <div key={r.label} style={s.riskRow}>
                  <span style={s.riskLabel}>{r.label}</span>
                  <div style={s.riskBarOuter}>
                    <div style={{ ...s.riskBarInner, width: `${r.value || 0}%`, background: riskColor(r.value || 0) }} />
                  </div>
                  <span style={{ ...s.riskVal, color: riskColor(r.value || 0) }}>{(r.value || 0).toFixed(0)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Recent Articles Preview */}
        <div style={s.panel}>
          <div style={s.panelHead}>Recent Articles (top 5)</div>
          {articles.slice(0, 5).map((a, i) => (
            <a key={i} href={a.url} target="_blank" rel="noopener noreferrer" style={s.articleRow}>
              <span style={{ fontSize: '12px', fontWeight: '600', color: '#1a202c', flex: 1 }}>{a.title}</span>
              <span style={{ fontSize: '10px', color: '#a0aec0', whiteSpace: 'nowrap' }}>{timeAgo(a.date)}</span>
              {a.sentiment != null && a.sentiment !== 0 && (
                <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", color: sentimentColor(a.sentiment), whiteSpace: 'nowrap' }}>
                  {a.sentiment > 0 ? '+' : ''}{a.sentiment.toFixed(2)}
                </span>
              )}
            </a>
          ))}
          {articles.length === 0 && <div style={s.emptyState}>No articles found</div>}
        </div>
      </div>

      {/* Right: Quick Links + Correlations Preview */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        {/* Quick Links */}
        <div style={s.panel}>
          <div style={s.panelHead}>Quick Links</div>
          <div style={{ padding: '8px 12px' }}>
            <div style={s.quickLink} onClick={() => navigate(`/country/${leader.country_code}`)}>
              View {leader.country} Country Profile {'->'}
            </div>
            <div style={s.quickLink} onClick={() => navigate(`/explore?q=${encodeURIComponent(leader.name)}`)}>
              Search "{leader.name}" in Explorer {'->'}
            </div>
            <div style={s.quickLink} onClick={() => navigate(`/explore?q=${encodeURIComponent(leader.country || leader.country_code)}`)}>
              Search "{leader.country || leader.country_code}" in Explorer {'->'}
            </div>
            <div style={s.quickLink} onClick={() => navigate('/actors')}>
              {'<-'} Back to People & Power
            </div>
          </div>
        </div>

        {/* Correlations Preview */}
        {correlations.length > 0 && (
          <div style={s.panel}>
            <div style={s.panelHead}>Top Correlations (top 5)</div>
            {correlations.slice(0, 5).map((c, i) => (
              <div key={i} style={{ padding: '8px 12px', borderBottom: '1px solid #f1f3f5' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '3px' }}>
                  <span style={s.domainBadge}>{c.domain_a}</span>
                  <span style={{ fontSize: '10px', color: '#a0aec0' }}>{'<->'}</span>
                  <span style={s.domainBadge}>{c.domain_b}</span>
                  {c.country_code && (
                    <span style={{ ...s.codeBadge, cursor: 'pointer' }} onClick={() => navigate(`/country/${c.country_code}`)}>{c.country_code}</span>
                  )}
                  <span style={{ marginLeft: 'auto', fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: riskColor((c.strength || 0) * 100) }}>
                    {((c.strength || 0) * 100).toFixed(0)}%
                  </span>
                </div>
                <div style={{ fontSize: '11px', color: '#4a5568', lineHeight: '1.3' }}>{(c.description || '').slice(0, 120)}{(c.description || '').length > 120 ? '...' : ''}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

/* ---- NEWS & ARTICLES TAB ---- */
function ArticlesTab({ articles, leader, navigate }) {
  return (
    <div style={{ marginTop: '12px' }}>
      <div style={s.panel}>
        <div style={s.panelHead}>
          Articles mentioning {leader.name}
          <span style={{ marginLeft: '8px', fontSize: '10px', color: '#a0aec0', fontWeight: '400' }}>{articles.length} results</span>
        </div>
        <div style={{ maxHeight: '600px', overflow: 'auto' }}>
          {articles.length === 0 && <div style={s.emptyState}>No articles found mentioning {leader.name}</div>}
          {articles.map((a, i) => (
            <div key={i} style={s.articleCard}>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: '10px' }}>
                <div style={{ flex: 1 }}>
                  <a href={a.url} target="_blank" rel="noopener noreferrer"
                    style={{ fontSize: '12px', fontWeight: '600', color: '#1a202c', textDecoration: 'none', lineHeight: '1.4' }}>
                    {a.title}
                  </a>
                  <div style={{ display: 'flex', gap: '10px', marginTop: '4px', flexWrap: 'wrap', alignItems: 'center' }}>
                    <span style={{ fontSize: '10px', color: '#718096' }}>{a.source}</span>
                    <span style={{ fontSize: '10px', color: '#a0aec0' }}>{fmtDate(a.date)}</span>
                    {a.event_type && (
                      <span style={{ fontSize: '9px', fontWeight: '600', padding: '1px 6px', borderRadius: '2px', background: '#f7fafc', border: '1px solid #e2e8f0', color: '#4a5568', textTransform: 'uppercase' }}>
                        {a.event_type.replace(/_/g, ' ')}
                      </span>
                    )}
                    {a.url && (
                      <a href={a.url} target="_blank" rel="noopener noreferrer"
                        style={{ fontSize: '9px', color: '#2c5282', textDecoration: 'underline' }}>source</a>
                    )}
                  </div>
                </div>
                <div style={{ textAlign: 'right', minWidth: '60px' }}>
                  {a.sentiment != null && (
                    <div style={{
                      fontSize: '13px', fontWeight: '700', fontFamily: "'JetBrains Mono', monospace",
                      color: sentimentColor(a.sentiment),
                    }}>
                      {a.sentiment > 0 ? '+' : ''}{a.sentiment.toFixed(2)}
                    </div>
                  )}
                  {a.sentiment != null && (
                    <div style={{ fontSize: '9px', color: sentimentColor(a.sentiment), textTransform: 'uppercase', fontWeight: '600' }}>
                      {a.sentiment > 0.3 ? 'positive' : a.sentiment > 0 ? 'lean pos' : a.sentiment > -0.3 ? 'lean neg' : 'negative'}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

/* ---- CORRELATIONS TAB ---- */
function CorrelationsTab({ correlations, navigate }) {
  if (correlations.length === 0) return (
    <div style={{ marginTop: '12px' }}><div style={s.panel}><div style={s.emptyState}>No correlations found for this leader</div></div></div>
  )

  return (
    <div style={{ marginTop: '12px' }}>
      <div style={s.panel}>
        <div style={s.panelHead}>Correlations ({correlations.length})</div>
        <div style={{ maxHeight: '600px', overflow: 'auto' }}>
          {correlations.map((c, i) => (
            <div key={i} style={s.corrCard}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px', flexWrap: 'wrap' }}>
                <span style={{ ...s.corrTypeBadge }}>{(c.correlation_type || 'unknown').replace(/_/g, ' ')}</span>
                <span style={s.domainBadge}>{c.domain_a}</span>
                <span style={{ fontSize: '10px', color: '#a0aec0' }}>{'<->'}</span>
                <span style={s.domainBadge}>{c.domain_b}</span>
                {c.country_code && (
                  <span style={{ ...s.codeBadge, cursor: 'pointer' }} onClick={() => navigate(`/country/${c.country_code}`)}>
                    {c.country_code}
                  </span>
                )}
              </div>
              <div style={{ fontSize: '11px', color: '#4a5568', lineHeight: '1.4', marginBottom: '8px' }}>
                {c.description || 'No description available'}
              </div>
              <div style={{ display: 'flex', gap: '16px', alignItems: 'center' }}>
                <div style={{ flex: 1 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '2px' }}>
                    <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600', textTransform: 'uppercase' }}>Strength</span>
                    <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: riskColor((c.strength || 0) * 100) }}>
                      {((c.strength || 0) * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div style={s.riskBarOuter}>
                    <div style={{ ...s.riskBarInner, width: `${(c.strength || 0) * 100}%`, background: riskColor((c.strength || 0) * 100) }} />
                  </div>
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '2px' }}>
                    <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600', textTransform: 'uppercase' }}>Confidence</span>
                    <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: '#2c5282' }}>
                      {((c.confidence || 0) * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div style={s.riskBarOuter}>
                    <div style={{ ...s.riskBarInner, width: `${(c.confidence || 0) * 100}%`, background: '#2c5282' }} />
                  </div>
                </div>
                {c.lag_hours != null && (
                  <div style={{ fontSize: '10px', color: '#718096', fontFamily: "'JetBrains Mono', monospace", whiteSpace: 'nowrap' }}>
                    Lag: {c.lag_hours}h
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

/* ---- POLITICAL EVENTS TAB ---- */
function EventsTab({ events, leader }) {
  if (events.length === 0) return (
    <div style={{ marginTop: '12px' }}><div style={s.panel}><div style={s.emptyState}>No political events recorded for {leader.country}</div></div></div>
  )

  return (
    <div style={{ marginTop: '12px' }}>
      <div style={s.panel}>
        <div style={s.panelHead}>Political Events in {leader.country} ({events.length})</div>
        <div style={{ maxHeight: '600px', overflow: 'auto' }}>
          {events.map((e, i) => (
            <div key={i} style={s.eventCard}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px', flexWrap: 'wrap' }}>
                {e.date && (
                  <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", color: '#718096' }}>
                    {fmtDate(e.date)}
                  </span>
                )}
                {e.event_type && (
                  <span style={s.eventTypeBadge}>{e.event_type.replace(/_/g, ' ')}</span>
                )}
                {e.severity != null && (
                  <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <span style={{ fontSize: '9px', color: '#718096', fontWeight: '600' }}>SEVERITY</span>
                    <div style={{ width: '60px', height: '5px', background: '#f1f3f5', borderRadius: '3px' }}>
                      <div style={{ width: `${(e.severity || 0) * 100}%`, height: '100%', borderRadius: '3px', background: riskColor((e.severity || 0) * 100) }} />
                    </div>
                    <span style={{ fontSize: '10px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: riskColor((e.severity || 0) * 100) }}>
                      {((e.severity || 0) * 100).toFixed(0)}
                    </span>
                  </div>
                )}
              </div>
              <div style={{ fontSize: '12px', fontWeight: '600', color: '#1a202c', marginBottom: '4px', lineHeight: '1.3' }}>{e.title}</div>
              {e.description && (
                <div style={{ fontSize: '11px', color: '#4a5568', lineHeight: '1.4' }}>{e.description}</div>
              )}
              {e.impact_assessment && (
                <div style={{ fontSize: '10px', color: '#718096', marginTop: '4px', fontStyle: 'italic', borderLeft: '2px solid #e2e8f0', paddingLeft: '8px' }}>
                  Impact: {e.impact_assessment}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

/* ---- SENTIMENT TAB ---- */
function SentimentTab({ trend, sentimentAvg, leader }) {
  const chartData = (trend || []).map(t => ({
    week: t.week ? new Date(t.week).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : '',
    sentiment: t.avg_sentiment,
    articles: t.article_count,
  }))

  return (
    <div style={{ marginTop: '12px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
      {/* Explanation */}
      <div style={{ ...s.panel, background: '#f8f9fa' }}>
        <div style={{ padding: '12px 16px', fontSize: '11px', color: '#4a5568', lineHeight: '1.5' }}>
          Sentiment is computed from NLP analysis of news articles mentioning this leader.
          Range: <span style={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: '600' }}>-1.0</span> (very negative) to{' '}
          <span style={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: '600' }}>+1.0</span> (very positive).
          Current average:{' '}
          <span style={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: sentimentColor(sentimentAvg || 0) }}>
            {sentimentAvg != null ? (sentimentAvg > 0 ? '+' : '') + sentimentAvg.toFixed(3) : 'N/A'}
          </span>
        </div>
      </div>

      {/* Chart */}
      <div style={s.panel}>
        <div style={s.panelHead}>Sentiment Over Time -- {leader.name}</div>
        <div style={{ padding: '16px' }}>
          {chartData.length > 0 ? (
            <ResponsiveContainer width="100%" height={300}>
              <LineChart data={chartData} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
                <XAxis dataKey="week" tick={{ fontSize: 10, fill: '#718096' }} axisLine={{ stroke: '#e2e8f0' }} tickLine={false} />
                <YAxis domain={[-1, 1]} tick={{ fontSize: 10, fill: '#718096' }} axisLine={{ stroke: '#e2e8f0' }} tickLine={false}
                  tickFormatter={v => v.toFixed(1)} />
                <RTooltip
                  contentStyle={{ fontSize: '11px', fontFamily: "'Inter', sans-serif", border: '1px solid #e2e8f0', borderRadius: '4px', background: '#ffffff' }}
                  formatter={(v, name) => [v?.toFixed(3), name === 'sentiment' ? 'Avg Sentiment' : 'Articles']}
                  labelStyle={{ fontWeight: '600', color: '#1a202c' }} />
                <Line type="monotone" dataKey="sentiment" stroke="#2c5282" strokeWidth={2} dot={{ r: 3, fill: '#2c5282' }}
                  activeDot={{ r: 5, fill: '#2c5282', stroke: '#fff', strokeWidth: 2 }} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div style={s.emptyState}>No sentiment trend data available</div>
          )}
        </div>
      </div>

      {/* Article Volume */}
      {chartData.length > 0 && (
        <div style={s.panel}>
          <div style={s.panelHead}>Article Volume Per Week</div>
          <div style={{ padding: '16px' }}>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={chartData} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
                <XAxis dataKey="week" tick={{ fontSize: 10, fill: '#718096' }} axisLine={{ stroke: '#e2e8f0' }} tickLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#718096' }} axisLine={{ stroke: '#e2e8f0' }} tickLine={false} allowDecimals={false} />
                <RTooltip
                  contentStyle={{ fontSize: '11px', fontFamily: "'Inter', sans-serif", border: '1px solid #e2e8f0', borderRadius: '4px', background: '#ffffff' }}
                  formatter={(v) => [v, 'Articles']}
                  labelStyle={{ fontWeight: '600', color: '#1a202c' }} />
                <Bar dataKey="articles" fill="#2c5282" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Weekly data table */}
      {(trend || []).length > 0 && (
        <div style={s.panel}>
          <div style={s.panelHead}>Weekly Sentiment Data</div>
          <div style={{ overflow: 'auto', maxHeight: '300px' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '11px' }}>
              <thead>
                <tr style={{ background: '#f8f9fa' }}>
                  <th style={s.th}>Week</th>
                  <th style={s.th}>Avg Sentiment</th>
                  <th style={s.th}>Articles</th>
                </tr>
              </thead>
              <tbody>
                {(trend || []).slice().reverse().map((t, i) => (
                  <tr key={i} style={{ borderBottom: '1px solid #f1f3f5' }}>
                    <td style={s.td}>{fmtDate(t.week)}</td>
                    <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace", fontWeight: '600', color: sentimentColor(t.avg_sentiment) }}>
                      {t.avg_sentiment > 0 ? '+' : ''}{t.avg_sentiment.toFixed(3)}
                    </td>
                    <td style={{ ...s.td, fontFamily: "'JetBrains Mono', monospace" }}>{t.article_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

/* ---- STYLES ---- */
const s = {
  page: { maxWidth: '1400px', margin: '0 auto', padding: '12px 16px', fontFamily: "'Inter', -apple-system, sans-serif", background: '#ffffff', minHeight: '100vh' },
  topBar: { display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '16px' },
  backBtn: { background: 'none', border: 'none', color: '#2c5282', cursor: 'pointer', fontSize: '11px', fontWeight: '600', padding: 0 },

  header: { display: 'flex', alignItems: 'flex-start', gap: '24px', padding: '20px 0', borderBottom: '1px solid #e2e8f0', marginBottom: '0' },
  countryBadge: { fontSize: '11px', fontWeight: '700', fontFamily: "'JetBrains Mono', monospace", color: '#ffffff', background: '#2c5282', padding: '2px 8px', borderRadius: '3px', cursor: 'pointer' },
  name: { fontSize: '24px', fontWeight: '700', color: '#1a202c', margin: 0 },
  categoryBadge: { fontSize: '9px', fontWeight: '700', padding: '2px 8px', borderRadius: '3px', textTransform: 'uppercase', letterSpacing: '0.5px' },
  ideologyTag: { fontSize: '10px', fontWeight: '600', padding: '2px 8px', borderRadius: '10px', background: '#ebf8ff', color: '#2c5282', textTransform: 'uppercase', letterSpacing: '0.5px' },
  subtitle: { fontSize: '13px', color: '#4a5568', display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' },
  metaRow: { fontSize: '11px', color: '#718096', marginTop: '6px', display: 'flex', gap: '12px', alignItems: 'center' },
  approvalBox: { textAlign: 'right', minWidth: '140px' },
  approvalLabel: { fontSize: '9px', fontWeight: '700', letterSpacing: '1px', color: '#a0aec0', marginBottom: '4px' },
  approvalValue: { fontSize: '32px', fontWeight: '800', fontFamily: "'JetBrains Mono', monospace", lineHeight: '1' },
  approvalBar: { width: '140px', height: '4px', background: '#f1f3f5', borderRadius: '2px', marginTop: '6px' },

  tabBar: { display: 'flex', gap: '0', borderBottom: '2px solid #e2e8f0', marginBottom: '0', background: '#f8f9fa' },
  tabBtn: { background: 'none', border: 'none', borderBottom: '2px solid transparent', padding: '10px 16px', fontSize: '11px', fontWeight: '600', color: '#718096', cursor: 'pointer', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '-2px', transition: 'all 0.15s' },
  tabActive: { color: '#2c5282', borderBottomColor: '#2c5282', background: '#ffffff' },

  panel: { border: '1px solid #e2e8f0', borderRadius: '4px', background: '#ffffff' },
  panelHead: { padding: '10px 16px', fontSize: '11px', fontWeight: '700', color: '#1a202c', textTransform: 'uppercase', letterSpacing: '0.5px', borderBottom: '1px solid #f1f3f5' },

  statCell: { flex: 1, textAlign: 'center', padding: '16px 12px', borderRight: '1px solid #f1f3f5' },

  riskRow: { display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' },
  riskLabel: { fontSize: '11px', color: '#4a5568', width: '70px' },
  riskBarOuter: { flex: 1, height: '6px', background: '#f1f3f5', borderRadius: '3px' },
  riskBarInner: { height: '100%', borderRadius: '3px', transition: 'width 0.5s' },
  riskVal: { fontSize: '11px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', width: '28px', textAlign: 'right' },

  articleRow: { display: 'flex', alignItems: 'center', gap: '10px', padding: '8px 16px', borderBottom: '1px solid #f1f3f5', textDecoration: 'none', cursor: 'pointer' },
  articleCard: { padding: '10px 16px', borderBottom: '1px solid #f1f3f5' },

  corrCard: { padding: '12px 16px', borderBottom: '1px solid #e2e8f0' },
  corrTypeBadge: { fontSize: '9px', fontWeight: '700', padding: '2px 6px', borderRadius: '2px', background: '#faf5ff', color: '#6b46c1', textTransform: 'uppercase', letterSpacing: '0.3px' },
  domainBadge: { fontSize: '9px', fontWeight: '600', padding: '1px 5px', borderRadius: '2px', background: '#f7fafc', border: '1px solid #e2e8f0', color: '#4a5568' },
  codeBadge: { fontSize: '9px', fontWeight: '700', fontFamily: "'JetBrains Mono', monospace", padding: '1px 5px', borderRadius: '2px', background: '#ebf8ff', color: '#2c5282' },

  eventCard: { padding: '12px 16px', borderBottom: '1px solid #e2e8f0' },
  eventTypeBadge: { fontSize: '8px', fontWeight: '700', textTransform: 'uppercase', letterSpacing: '0.5px', padding: '2px 6px', borderRadius: '2px', background: '#fff5f5', color: '#c53030' },

  quickLink: { fontSize: '11px', color: '#2c5282', cursor: 'pointer', padding: '6px 0', borderBottom: '1px solid #f1f3f5' },

  emptyState: { padding: '24px', color: '#a0aec0', fontSize: '11px', textAlign: 'center' },

  th: { padding: '8px 12px', textAlign: 'left', fontWeight: '700', color: '#4a5568', borderBottom: '1px solid #e2e8f0' },
  td: { padding: '6px 12px', color: '#1a202c' },
}
