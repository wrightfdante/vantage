import React, { memo, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { ComposableMap, Geographies, Geography, ZoomableGroup } from 'react-simple-maps'

const GEO_URL = 'https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json'

const M49_TO_ISO2 = {
  '004':'AF','008':'AL','012':'DZ','016':'AS','020':'AD','024':'AO','028':'AG',
  '031':'AZ','032':'AR','036':'AU','040':'AT','044':'BS','048':'BH','050':'BD',
  '051':'AM','052':'BB','056':'BE','060':'BM','064':'BT','068':'BO','070':'BA',
  '072':'BW','076':'BR','084':'BZ','090':'SB','092':'VG','096':'BN','100':'BG',
  '104':'MM','108':'BI','112':'BY','116':'KH','120':'CM','124':'CA','132':'CV',
  '140':'CF','144':'LK','148':'TD','152':'CL','156':'CN','158':'TW','170':'CO',
  '174':'KM','178':'CG','180':'CD','184':'CK','188':'CR','191':'HR','192':'CU',
  '196':'CY','203':'CZ','204':'BJ','208':'DK','212':'DM','214':'DO','218':'EC',
  '222':'SV','226':'GQ','231':'ET','232':'ER','233':'EE','234':'FO','238':'FK',
  '242':'FJ','246':'FI','250':'FR','254':'GF','258':'PF','260':'TF','262':'DJ',
  '266':'GA','268':'GE','270':'GM','275':'PS','276':'DE','288':'GH','296':'KI',
  '300':'GR','304':'GL','308':'GD','312':'GP','316':'GU','320':'GT','324':'GN',
  '328':'GY','332':'HT','336':'VA','340':'HN','344':'HK','348':'HU','352':'IS',
  '356':'IN','360':'ID','364':'IR','368':'IQ','372':'IE','376':'IL','380':'IT',
  '384':'CI','388':'JM','392':'JP','398':'KZ','400':'JO','404':'KE','408':'KP',
  '410':'KR','414':'KW','417':'KG','418':'LA','422':'LB','426':'LS','428':'LV',
  '430':'LR','434':'LY','438':'LI','440':'LT','442':'LU','450':'MG','454':'MW',
  '458':'MY','462':'MV','466':'ML','470':'MT','478':'MR','480':'MU','484':'MX',
  '492':'MC','496':'MN','498':'MD','499':'ME','504':'MA','508':'MZ','512':'OM',
  '516':'NA','520':'NR','524':'NP','528':'NL','540':'NC','554':'NZ','558':'NI',
  '562':'NE','566':'NG','570':'NU','574':'NF','578':'NO','580':'MP','583':'FM',
  '584':'MH','585':'PW','586':'PK','591':'PA','598':'PG','600':'PY','604':'PE',
  '608':'PH','612':'PN','616':'PL','620':'PT','624':'GW','626':'TL','630':'PR',
  '634':'QA','642':'RO','643':'RU','646':'RW','659':'KN','662':'LC','666':'PM',
  '670':'VC','674':'SM','678':'ST','682':'SA','686':'SN','688':'RS','690':'SC',
  '694':'SL','702':'SG','703':'SK','704':'VN','705':'SI','706':'SO','710':'ZA',
  '716':'ZW','720':'YE','724':'ES','728':'SS','729':'SD','740':'SR','748':'SZ',
  '752':'SE','756':'CH','760':'SY','762':'TJ','764':'TH','768':'TG','776':'TO',
  '780':'TT','784':'AE','788':'TN','792':'TR','795':'TM','798':'TV','800':'UG',
  '804':'UA','807':'MK','818':'EG','826':'GB','834':'TZ','840':'US','854':'BF',
  '858':'UY','860':'UZ','862':'VE','876':'WF','882':'WS','887':'YE','894':'ZM',
  '010':'AQ','074':'BV','086':'IO','162':'CX','166':'CC','239':'GS','248':'AX',
  '292':'GI','334':'HM','474':'MQ','175':'YT','531':'CW','534':'SX',
  '535':'BQ','652':'BL','663':'MF','832':'JE','833':'IM','831':'GG',
  '-99':'XK',
}

const VIEW_MODES = [
  { key: 'overall_risk', label: 'Overall Risk' },
  { key: 'conflict_risk', label: 'Conflict' },
  { key: 'economic_risk', label: 'Economic' },
  { key: 'cyber_risk', label: 'Cyber' },
]

const MODE_PALETTES = {
  overall_risk: ['#2d6a4f','#52b788','#d9ed92','#fee08b','#f4845f','#d00000'],
  conflict_risk: ['#284b63','#669bbc','#a8dadc','#ffd166','#ef476f','#d00000'],
  economic_risk: ['#1b4332','#40916c','#95d5b2','#ffd166','#f77f00','#d62828'],
  cyber_risk:    ['#1d3557','#457b9d','#a8dadc','#e9c46a','#e76f51','#9b2226'],
}

function colorForValue(value, mode) {
  if (value == null) return '#f1f3f5'
  const palette = MODE_PALETTES[mode] || MODE_PALETTES.overall_risk
  const t = Math.min(Math.max(value / 100, 0), 1)
  const idx = t * (palette.length - 1)
  const lo = Math.floor(idx)
  const hi = Math.min(lo + 1, palette.length - 1)
  const f = idx - lo
  const c1 = palette[lo], c2 = palette[hi]
  const r = Math.round(parseInt(c1.slice(1,3),16) * (1-f) + parseInt(c2.slice(1,3),16) * f)
  const g = Math.round(parseInt(c1.slice(3,5),16) * (1-f) + parseInt(c2.slice(3,5),16) * f)
  const b = Math.round(parseInt(c1.slice(5,7),16) * (1-f) + parseInt(c2.slice(5,7),16) * f)
  return `rgb(${r},${g},${b})`
}

function WorldMap({ data }) {
  const navigate = useNavigate()
  const [tooltip, setTooltip] = useState({ show: false, x: 0, y: 0, data: null, geoName: '' })
  const [mode, setMode] = useState('overall_risk')

  const riskMap = {}
  if (data) {
    data.forEach(d => {
      if (d.code_2) riskMap[d.code_2] = d
    })
  }

  const lookup = useCallback((geo) => {
    const iso2 = M49_TO_ISO2[geo.id] || geo.properties?.iso_a2
    return iso2 ? riskMap[iso2] : undefined
  }, [riskMap])

  const handleMove = useCallback((geo, evt) => {
    const d = lookup(geo)
    setTooltip({
      show: true,
      x: evt.clientX,
      y: evt.clientY,
      data: d || null,
      geoName: geo.properties?.name || '',
    })
  }, [lookup])

  const handleLeave = useCallback(() => {
    setTooltip(t => ({ ...t, show: false }))
  }, [])

  const palette = MODE_PALETTES[mode] || MODE_PALETTES.overall_risk

  return (
    <div style={{ width: '100%', height: '350px', background: '#ffffff', position: 'relative' }}>
      <div style={{
        position: 'absolute', top: 8, left: 8, zIndex: 10,
        display: 'flex', gap: 2, background: '#f7fafc', borderRadius: 4,
        border: '1px solid #e2e8f0', padding: 2,
      }}>
        {VIEW_MODES.map(m => (
          <button
            key={m.key}
            onClick={() => setMode(m.key)}
            style={{
              padding: '3px 8px', fontSize: 10, fontWeight: mode === m.key ? 700 : 400,
              background: mode === m.key ? '#2b6cb0' : 'transparent',
              color: mode === m.key ? '#fff' : '#4a5568',
              border: 'none', borderRadius: 3, cursor: 'pointer',
              transition: 'all 0.15s',
            }}
          >
            {m.label}
          </button>
        ))}
      </div>

      <div style={{
        position: 'absolute', bottom: 8, left: 8, zIndex: 10,
        display: 'flex', alignItems: 'center', gap: 6,
        background: 'rgba(255,255,255,0.92)', borderRadius: 4,
        border: '1px solid #e2e8f0', padding: '4px 8px',
      }}>
        <span style={{ fontSize: 9, color: '#718096', fontWeight: 600 }}>LOW</span>
        <div style={{
          width: 120, height: 8, borderRadius: 4,
          background: `linear-gradient(to right, ${palette.join(', ')})`,
        }} />
        <span style={{ fontSize: 9, color: '#718096', fontWeight: 600 }}>HIGH</span>
      </div>

      <ComposableMap
        projection="geoMercator"
        projectionConfig={{ scale: 140, center: [20, 20] }}
        style={{ width: '100%', height: '100%' }}
      >
        <ZoomableGroup>
          <Geographies geography={GEO_URL}>
            {({ geographies }) =>
              geographies.map(geo => {
                const d = lookup(geo)
                const val = d ? d[mode] : null
                return (
                  <Geography
                    key={geo.rsmKey}
                    geography={geo}
                    onMouseMove={(evt) => handleMove(geo, evt)}
                    onMouseLeave={handleLeave}
                    onClick={() => { if (d?.code) navigate(`/country/${d.code}`) }}
                    style={{
                      default: {
                        fill: colorForValue(val, mode),
                        stroke: '#ffffff', strokeWidth: 0.4, outline: 'none',
                        cursor: d ? 'pointer' : 'default',
                      },
                      hover: {
                        fill: d ? '#2b6cb0' : '#cbd5e0',
                        stroke: '#ffffff', strokeWidth: 0.6, outline: 'none', cursor: 'pointer',
                      },
                      pressed: { fill: '#2b6cb0', outline: 'none' },
                    }}
                  />
                )
              })
            }
          </Geographies>
        </ZoomableGroup>
      </ComposableMap>

      {tooltip.show && (
        <div style={{
          position: 'fixed', left: tooltip.x + 12, top: tooltip.y - 40,
          background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 4,
          padding: '6px 10px', pointerEvents: 'none', zIndex: 1000,
          fontSize: 11, color: '#1a202c', whiteSpace: 'nowrap',
          boxShadow: '0 2px 10px rgba(0,0,0,0.14)',
          minWidth: 160,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: tooltip.data ? 4 : 0 }}>
            {tooltip.data?.code && (
              <span style={{ fontFamily: 'monospace', fontWeight: 700, color: '#2b6cb0', fontSize: 10 }}>
                {tooltip.data.code}
              </span>
            )}
            <span style={{ fontWeight: 600 }}>{tooltip.data?.name || tooltip.geoName}</span>
          </div>
          {tooltip.data && (
            <div style={{ display: 'grid', gridTemplateColumns: 'auto auto', gap: '1px 10px', fontSize: 10 }}>
              {[
                ['Overall', tooltip.data.overall_risk],
                ['Conflict', tooltip.data.conflict_risk],
                ['Economic', tooltip.data.economic_risk],
                ['Cyber', tooltip.data.cyber_risk],
              ].map(([label, v]) => (
                <React.Fragment key={label}>
                  <span style={{ color: '#718096' }}>{label}</span>
                  <span style={{
                    fontFamily: 'monospace', fontWeight: 600, textAlign: 'right',
                    color: v == null ? '#a0aec0' : v >= 60 ? '#c53030' : v >= 35 ? '#c05621' : '#276749',
                  }}>
                    {v != null ? v.toFixed(1) : '--'}
                  </span>
                </React.Fragment>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default memo(WorldMap)
