import React, { useState, useEffect, useMemo, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { MapContainer, TileLayer, CircleMarker, Popup, useMap, Circle, Marker } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { BarChart, Bar, PieChart, Pie, Cell, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer, AreaChart, Area, CartesianGrid } from 'recharts'
import { fmtNum } from '../utils'

const TILE_LAYERS = {
  street:    { url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', label: 'Street', sub: false },
  topo:      { url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}', label: 'Topo', sub: false },
  satellite: { url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', label: 'Satellite', sub: false, dark: true },
  gray:      { url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', label: 'Gray', sub: false },
  humanitarian: { url: 'https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', label: 'Humanitarian', sub: true },
}

function MapController({ flyTo }) {
  const map = useMap()
  useEffect(() => {
    if (flyTo) map.flyTo(flyTo.center, flyTo.zoom || 7, { duration: 1.2 })
  }, [flyTo, map])
  return null
}

function MapZoomTracker({ onZoom }) {
  const map = useMap()
  useEffect(() => {
    const handler = () => onZoom(map.getZoom())
    map.on('zoomend', handler)
    onZoom(map.getZoom())
    return () => map.off('zoomend', handler)
  }, [map, onZoom])
  return null
}

const EVENT_SYMBOLS = {
  battle: '\u2694',
  explosion_remote_violence: '\uD83D\uDCA5',
  violence_against_civilians: '\u26A0',
  protest: '\u270A',
  riot: '\uD83D\uDD25',
  strategic_development: '\uD83D\uDCCC',
}

function createEventIcon(ev, zoom) {
  const color = EVENT_TYPE_COLORS[ev.type] || '#718096'
  const city = normalizeLocation(ev.location)?.split(',')[0]?.trim() || ''
  const symbol = EVENT_SYMBOLS[ev.type] || '\u25CF'
  const fat = ev.fatalities || 0
  const size = fat > 50 ? 14 : fat > 10 ? 11 : 8
  const glow = fat > 10 ? 8 : 4
  const showLabel = zoom >= 5

  const html = `<div style="display:flex;align-items:center;gap:5px;white-space:nowrap;">
    <div style="width:${size}px;height:${size}px;border-radius:50%;background:${color};border:1.5px solid rgba(255,255,255,0.6);box-shadow:0 0 ${glow}px ${color};flex-shrink:0;"></div>
    ${showLabel && city ? `<span style="font-size:10px;font-weight:600;color:#1a202c;text-shadow:0 0 3px rgba(255,255,255,0.9),0 0 6px rgba(255,255,255,0.7);white-space:nowrap;pointer-events:none;max-width:180px;overflow:hidden;text-overflow:ellipsis;font-family:Inter,sans-serif;letter-spacing:0.2px;">${symbol} ${city}</span>` : ''}
  </div>`

  return L.divIcon({
    className: '',
    html,
    iconSize: showLabel ? [200, size + 6] : [size + 6, size + 6],
    iconAnchor: [(size + 6) / 2, (size + 6) / 2],
  })
}

const CONFLICT_COORDS = {
  UKR: [37.0, 48.5], PSE: [34.4, 31.5], SDN: [32.5, 15.6], MMR: [96.0, 19.8],
  SYR: [38.0, 35.0], MLI: [-2.0, 17.6], BFA: [-1.5, 12.4], NER: [8.0, 17.6],
  SOM: [45.3, 5.2], COD: [29.0, -1.7], AFG: [67.7, 33.9], TWN: [121.0, 23.7],
  YEM: [44.2, 15.5], ETH: [39.5, 13.5], KHM: [104.9, 11.6], ISR: [35.2, 31.8],
  IRQ: [44.4, 33.3], LBY: [17.2, 32.9], NGA: [7.5, 9.1], MOZ: [35.5, -15.4],
  PAK: [74.4, 34.0], IND: [76.0, 34.1], RUS: [37.6, 55.8], CHN: [121.5, 25.0],
  PHL: [117.0, 14.6], VNM: [112.0, 10.0], AZE: [47.0, 39.8],
  HTI: [-72.3, 18.5], LBN: [35.5, 33.9], VEN: [-66.9, 10.5],
}

const ISO3_TO_ISO2 = {
  AFG:'AF',ALB:'AL',DZA:'DZ',AGO:'AO',ARG:'AR',ARM:'AM',AUS:'AU',AUT:'AT',AZE:'AZ',
  BHR:'BH',BGD:'BD',BLR:'BY',BEL:'BE',BEN:'BJ',BTN:'BT',BOL:'BO',BIH:'BA',BWA:'BW',
  BRA:'BR',BRN:'BN',BGR:'BG',BFA:'BF',BDI:'BI',KHM:'KH',CMR:'CM',CAN:'CA',CAF:'CF',
  TCD:'TD',CHL:'CL',CHN:'CN',COL:'CO',COD:'CD',COG:'CG',CRI:'CR',HRV:'HR',CUB:'CU',
  CYP:'CY',CZE:'CZ',DNK:'DK',DJI:'DJ',DOM:'DO',ECU:'EC',EGY:'EG',SLV:'SV',GNQ:'GQ',
  ERI:'ER',EST:'EE',ETH:'ET',FJI:'FJ',FIN:'FI',FRA:'FR',GAB:'GA',GMB:'GM',GEO:'GE',
  DEU:'DE',GHA:'GH',GRC:'GR',GTM:'GT',GIN:'GN',GUY:'GY',HTI:'HT',HND:'HN',HUN:'HU',
  ISL:'IS',IND:'IN',IDN:'ID',IRN:'IR',IRQ:'IQ',IRL:'IE',ISR:'IL',ITA:'IT',JAM:'JM',
  JPN:'JP',JOR:'JO',KAZ:'KZ',KEN:'KE',PRK:'KP',KOR:'KR',KWT:'KW',KGZ:'KG',LAO:'LA',
  LVA:'LV',LBN:'LB',LSO:'LS',LBR:'LR',LBY:'LY',LTU:'LT',LUX:'LU',MDG:'MG',MWI:'MW',
  MYS:'MY',MLI:'ML',MRT:'MR',MEX:'MX',MDA:'MD',MNG:'MN',MNE:'ME',MAR:'MA',MOZ:'MZ',
  MMR:'MM',NAM:'NA',NPL:'NP',NLD:'NL',NZL:'NZ',NIC:'NI',NER:'NE',NGA:'NG',NOR:'NO',
  OMN:'OM',PAK:'PK',PAN:'PA',PNG:'PG',PRY:'PY',PER:'PE',PHL:'PH',POL:'PL',PRT:'PT',
  QAT:'QA',ROU:'RO',RUS:'RU',RWA:'RW',SAU:'SA',SEN:'SN',SRB:'RS',SLE:'SL',SGP:'SG',
  SVK:'SK',SVN:'SI',SOM:'SO',ZAF:'ZA',SSD:'SS',ESP:'ES',LKA:'LK',SDN:'SD',SUR:'SR',
  SWZ:'SZ',SWE:'SE',CHE:'CH',SYR:'SY',TWN:'TW',TJK:'TJ',TZA:'TZ',THA:'TH',TGO:'TG',
  TTO:'TT',TUN:'TN',TUR:'TR',TKM:'TM',UGA:'UG',UKR:'UA',ARE:'AE',GBR:'GB',USA:'US',
  URY:'UY',UZB:'UZ',VEN:'VE',VNM:'VN',YEM:'YE',ZMB:'ZM',ZWE:'ZW',PSE:'PS',XKX:'XK',
}

const M49_TO_ISO2 = {
  '004':'AF','008':'AL','012':'DZ','024':'AO','032':'AR','036':'AU','040':'AT',
  '050':'BD','056':'BE','064':'BT','068':'BO','070':'BA','072':'BW','076':'BR',
  '100':'BG','104':'MM','108':'BI','112':'BY','116':'KH','120':'CM','124':'CA',
  '140':'CF','144':'LK','148':'TD','152':'CL','156':'CN','170':'CO','178':'CG',
  '180':'CD','188':'CR','191':'HR','192':'CU','196':'CY','203':'CZ','204':'BJ',
  '208':'DK','214':'DO','218':'EC','222':'SV','231':'ET','232':'ER','233':'EE',
  '242':'FJ','246':'FI','250':'FR','262':'DJ','266':'GA','268':'GE','270':'GM',
  '275':'PS','276':'DE','288':'GH','300':'GR','320':'GT','324':'GN','332':'HT',
  '340':'HN','348':'HU','352':'IS','356':'IN','360':'ID','364':'IR','368':'IQ',
  '372':'IE','376':'IL','380':'IT','388':'JM','392':'JP','398':'KZ','400':'JO',
  '404':'KE','408':'KP','410':'KR','414':'KW','417':'KG','418':'LA','422':'LB',
  '426':'LS','428':'LV','430':'LR','434':'LY','440':'LT','442':'LU','450':'MG',
  '454':'MW','458':'MY','466':'ML','470':'MT','478':'MR','484':'MX','492':'MC',
  '496':'MN','498':'MD','499':'ME','504':'MA','508':'MZ','512':'OM','516':'NA',
  '520':'NR','524':'NP','528':'NL','554':'NZ','558':'NI','562':'NE','566':'NG',
  '578':'NO','586':'PK','591':'PA','598':'PG','600':'PY','604':'PE','608':'PH',
  '616':'PL','620':'PT','624':'GW','626':'TL','634':'QA','642':'RO','643':'RU',
  '646':'RW','682':'SA','686':'SN','688':'RS','694':'SL','702':'SG','703':'SK',
  '704':'VN','705':'SI','706':'SO','710':'ZA','716':'ZW','720':'YE','724':'ES',
  '728':'SS','729':'SD','740':'SR','748':'SZ','752':'SE','756':'CH','760':'SY',
  '762':'TJ','764':'TH','768':'TG','780':'TT','784':'AE','788':'TN','792':'TR',
  '795':'TM','800':'UG','804':'UA','807':'MK','818':'EG','826':'GB','834':'TZ',
  '840':'US','854':'BF','858':'UY','860':'UZ','862':'VE','882':'WS','887':'YE',
  '894':'ZM','-99':'XK','158':'TW',
}

/* ---------- SVG icon paths per conflict type ---------- */

const CONFLICT_ICONS = {
  interstate_war: {
    // Crossed swords
    label: 'Interstate War',
    paths: [
      'M3 21L13 11M13 11L17 7L21 3M13 11L9 7L3 3M21 21L11 11',
    ],
    render: (color, size) => (
      <g>
        <line x1="-9" y1="9" x2="9" y2="-9" stroke={color} strokeWidth="2.5" strokeLinecap="round" />
        <line x1="9" y1="9" x2="-9" y2="-9" stroke={color} strokeWidth="2.5" strokeLinecap="round" />
        <line x1="-9" y1="9" x2="-5" y2="5" stroke={color} strokeWidth="3" strokeLinecap="round" />
        <line x1="9" y1="9" x2="5" y2="5" stroke={color} strokeWidth="3" strokeLinecap="round" />
        <polygon points="-9,-9 -6,-7 -7,-6" fill={color} />
        <polygon points="9,-9 6,-7 7,-6" fill={color} />
        <circle cx="0" cy="0" r="2" fill={color} />
      </g>
    ),
  },
  civil_war: {
    // Fire/flame
    label: 'Civil War',
    render: (color) => (
      <g>
        <path d="M0-10C-2-6-7-3-7 2C-7 6-4 9 0 10C4 9 7 6 7 2C7-3 2-6 0-10Z" fill={color} opacity="0.9" />
        <path d="M0-4C-1-2-3.5-0.5-3.5 2C-3.5 4-2 6 0 7C2 6 3.5 4 3.5 2C3.5-0.5 1-2 0-4Z" fill="#fff" opacity="0.5" />
      </g>
    ),
  },
  insurgency: {
    // Crosshair/target
    label: 'Insurgency',
    render: (color) => (
      <g>
        <circle cx="0" cy="0" r="8" fill="none" stroke={color} strokeWidth="2" />
        <circle cx="0" cy="0" r="3.5" fill={color} opacity="0.6" />
        <line x1="0" y1="-11" x2="0" y2="-5" stroke={color} strokeWidth="1.5" />
        <line x1="0" y1="5" x2="0" y2="11" stroke={color} strokeWidth="1.5" />
        <line x1="-11" y1="0" x2="-5" y2="0" stroke={color} strokeWidth="1.5" />
        <line x1="5" y1="0" x2="11" y2="0" stroke={color} strokeWidth="1.5" />
      </g>
    ),
  },
  territorial_dispute: {
    // Flag
    label: 'Territorial Dispute',
    render: (color) => (
      <g>
        <line x1="-5" y1="-10" x2="-5" y2="10" stroke={color} strokeWidth="2" strokeLinecap="round" />
        <path d="M-5-10L9-7L-5-2Z" fill={color} opacity="0.85" />
        <circle cx="-5" cy="10" r="1.5" fill={color} />
      </g>
    ),
  },
  hybrid: {
    // Shield with lightning bolt
    label: 'Hybrid Warfare',
    render: (color) => (
      <g>
        <path d="M0-10L-8-5L-7 3L0 10L7 3L8-5Z" fill={color} opacity="0.2" stroke={color} strokeWidth="1.5" />
        <path d="M1-6L-3 0L1 0L-1 6L5 0L1 0Z" fill={color} />
      </g>
    ),
  },
  ethnic_conflict: {
    // Broken chain
    label: 'Ethnic Conflict',
    render: (color) => (
      <g>
        <ellipse cx="-5" cy="0" rx="4.5" ry="6" fill="none" stroke={color} strokeWidth="2" />
        <ellipse cx="5" cy="0" rx="4.5" ry="6" fill="none" stroke={color} strokeWidth="2" />
        <line x1="-1" y1="-3" x2="1" y2="-5" stroke="#fff" strokeWidth="4" />
        <line x1="-1" y1="3" x2="1" y2="5" stroke="#fff" strokeWidth="4" />
        <line x1="-1" y1="-3" x2="2" y2="-6" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
        <line x1="-1" y1="3" x2="2" y2="6" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      </g>
    ),
  },
  separatist: {
    // Split/divide symbol
    label: 'Separatist',
    render: (color) => (
      <g>
        <path d="M-8-8L0 0L-8 8" fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M8-8L0 0L8 8" fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        <line x1="0" y1="-10" x2="0" y2="10" stroke={color} strokeWidth="1" strokeDasharray="2 2" />
      </g>
    ),
  },
  proxy_war: {
    label: 'Proxy War',
    render: (color) => (
      <g>
        <line x1="-7" y1="-8" x2="7" y2="-8" stroke={color} strokeWidth="2.5" strokeLinecap="round" />
        <line x1="0" y1="-8" x2="0" y2="-5" stroke={color} strokeWidth="2" />
        <line x1="-7" y1="-8" x2="-4" y2="2" stroke={color} strokeWidth="1" strokeDasharray="1.5 1.5" />
        <line x1="7" y1="-8" x2="4" y2="2" stroke={color} strokeWidth="1" strokeDasharray="1.5 1.5" />
        <line x1="0" y1="-5" x2="0" y2="4" stroke={color} strokeWidth="1" strokeDasharray="1.5 1.5" />
        <circle cx="0" cy="5" r="3" fill={color} opacity="0.7" />
        <line x1="-3" y1="8" x2="-5" y2="11" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
        <line x1="3" y1="8" x2="5" y2="11" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      </g>
    ),
  },
  cyber_conflict: {
    label: 'Cyber',
    render: (color) => (
      <g>
        <rect x="-8" y="-6" width="16" height="12" rx="2" fill={color} opacity="0.2" stroke={color} strokeWidth="1.5" />
        <text x="0" y="2" textAnchor="middle" fill={color} fontSize="8" fontWeight="bold" fontFamily="monospace">{'<>'}</text>
        <line x1="-3" y1="6" x2="3" y2="6" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      </g>
    ),
  },
}

/* default fallback icon: diamond with exclamation */
const DEFAULT_ICON = {
  label: 'Conflict',
  render: (color) => (
    <g>
      <polygon points="0,-10 10,0 0,10 -10,0" fill={color} opacity="0.3" stroke={color} strokeWidth="1.5" />
      <line x1="0" y1="-4" x2="0" y2="2" stroke={color} strokeWidth="2" strokeLinecap="round" />
      <circle cx="0" cy="5" r="1.5" fill={color} />
    </g>
  ),
}

/* ---------- attack type icons (small inline) ---------- */
const ATTACK_TYPE_ICONS = {
  drones: { label: 'Drones', symbol: 'D', color: '#6b46c1' },
  artillery: { label: 'Artillery', symbol: 'A', color: '#c53030' },
  skirmish: { label: 'Skirmish', symbol: 'S', color: '#dd6b20' },
  cyber_attack: { label: 'Cyber', symbol: 'C', color: '#2c5282' },
  naval: { label: 'Naval', symbol: 'N', color: '#2b6cb0' },
  territorial: { label: 'Territorial', symbol: 'T', color: '#975a16' },
  airstrikes: { label: 'Airstrikes', symbol: 'AS', color: '#e53e3e' },
  missiles: { label: 'Missiles', symbol: 'M', color: '#c53030' },
  ied: { label: 'IED', symbol: 'I', color: '#dd6b20' },
  ambush: { label: 'Ambush', symbol: 'Am', color: '#975a16' },
  siege: { label: 'Siege', symbol: 'Sg', color: '#6b46c1' },
  suicide_bombing: { label: 'Suicide Bombing', symbol: 'SB', color: '#c53030' },
  shelling: { label: 'Shelling', symbol: 'Sh', color: '#e53e3e' },
  sniper: { label: 'Sniper', symbol: 'Sn', color: '#975a16' },
  naval_blockade: { label: 'Naval Blockade', symbol: 'NB', color: '#2c5282' },
  ground_offensive: { label: 'Ground Offensive', symbol: 'GO', color: '#c53030' },
  guerrilla: { label: 'Guerrilla', symbol: 'G', color: '#38a169' },
  ethnic_cleansing: { label: 'Ethnic Cleansing', symbol: 'EC', color: '#c53030' },
  occupation: { label: 'Occupation', symbol: 'Oc', color: '#2c5282' },
  ransomware: { label: 'Ransomware', symbol: 'RW', color: '#e53e3e' },
  data_exfiltration: { label: 'Data Exfil', symbol: 'DX', color: '#c53030' },
  supply_chain: { label: 'Supply Chain', symbol: 'SC', color: '#dd6b20' },
  phishing: { label: 'Phishing', symbol: 'Ph', color: '#975a16' },
  zero_day: { label: 'Zero-Day', symbol: '0D', color: '#6b46c1' },
  APT: { label: 'APT', symbol: 'AP', color: '#2c5282' },
  espionage: { label: 'Espionage', symbol: 'Es', color: '#2b6cb0' },
  infrastructure_attack: { label: 'Infra Attack', symbol: 'IA', color: '#c53030' },
  influence_operations: { label: 'Influence Ops', symbol: 'IO', color: '#6b46c1' },
  kidnapping: { label: 'Kidnapping', symbol: 'Kd', color: '#dd6b20' },
  raids: { label: 'Raids', symbol: 'Rd', color: '#975a16' },
  IEDs: { label: 'IEDs', symbol: 'IE', color: '#e53e3e' },
  cattle_rustling: { label: 'Cattle Rustling', symbol: 'CR', color: '#975a16' },
}

/* ---------- event-level marker colors (ACLED/UCDP) ---------- */
const EVENT_TYPE_COLORS = {
  battle: '#c53030',
  explosion_remote_violence: '#dd6b20',
  violence_against_civilians: '#9b2c2c',
  protest: '#d69e2e',
  riot: '#975a16',
  strategic_development: '#2c5282',
}
const EVENT_TYPE_LABELS = {
  battle: 'Battle',
  explosion_remote_violence: 'Explosions / Remote',
  violence_against_civilians: 'Violence vs Civilians',
  protest: 'Protest',
  riot: 'Riot',
  strategic_development: 'Strategic Dev.',
}

/* ---------- location normalizer ---------- */
const LOCATION_FIXES = {
  "Dnipropetrovs'ka Oblast'": 'Dnipropetrovsk Oblast',
  "L'vivs'ka Oblast'": 'Lviv Oblast',
  "Cherkas'ka Oblast'": 'Cherkasy Oblast',
  "Poltavs'ka Oblast'": 'Poltava Oblast',
  "Kyyivs'ka Oblast'": 'Kyiv Oblast',
  "Kyyiv, Misto": 'Kyiv',
  "Odes'ka Oblast": 'Odesa Oblast',
  "Kaliningradskaya Oblast'": 'Kaliningrad Oblast',
  "Samarskaya Oblast'": 'Samara Oblast',
  "Tverskaya Oblast'": 'Tver Oblast',
  "Kabol": 'Kabul Province',
  "Moskva": 'Moscow',
}

function normalizeLocation(loc) {
  if (!loc) return loc
  let s = loc
  for (const [pattern, replacement] of Object.entries(LOCATION_FIXES)) {
    s = s.replaceAll(pattern, replacement)
  }
  s = s.replace(/'([a-z])/g, '$1')
  s = s.replace(/'$/g, '')
  s = s.replace(/, Republic Of$/i, '')
  s = s.replace(/ \(general\)/gi, '')
  s = s.replace(/, Misto/gi, '')
  s = s.replace(/ {2,}/g, ' ')
  s = s.replace(/,\s*,/g, ',')
  s = s.replace(/,\s*$/g, '')
  return s.trim()
}

/* ---------- helpers ---------- */

const GENERIC_ACTORS = new Set([
  '', 'GOVERNMENT', 'GOVERNMENT FORCES', 'MILITARY', 'POLICE', 'CIVILIAN', 'CIVILIANS',
  'PROTESTERS', 'ARMED GROUP', 'ARMED FORCES', 'SECURITY FORCES', 'SOLDIER', 'SOLDIERS',
  'FARMER', 'VILLAGE', 'VILLAGERS', 'WORKER', 'WORKERS', 'HOSPITAL', 'INDUSTRY',
  'INTELLIGENCE', 'EDUCATION', 'BUSINESS', 'MEDIA', 'OPPOSITION', 'CITIZEN', 'CITIZENS',
  'REFUGEE', 'REFUGEES', 'CRIMINAL', 'REBEL', 'REBELS', 'INSURGENT', 'INSURGENTS',
  'PARAMILITARY', 'MILITANT', 'MILITANTS', 'FOREIGN', 'DOMESTIC', 'NATIONAL',
  'INTERNATIONAL', 'LOCAL', 'REGIONAL', 'MINISTRY', 'AGENCY', 'DEPARTMENT', 'PARTY',
  'GROUP', 'FORCE', 'FORCES', 'ORGANIZATION', 'INSTITUTION', 'COMPANY', 'CORPORATION',
  'COURT', 'JUDGE', 'LAWYER', 'ATTORNEY', 'HEAD OF GOVERNMENT', 'PRESIDENT', 'GOVERNOR',
  'MAYOR', 'MINISTER', 'SENATOR', 'LEGISLATOR', 'DIPLOMAT', 'ACTIVIST', 'PROTESTER',
  'MEDICAL', 'DOCTOR', 'NURSE', 'JOURNALIST', 'REPORTER', 'SPOKESPERSON', 'OFFICIAL',
  'LEADER', 'COMMANDER', 'FIGHTER', 'COMBATANT', 'SPY', 'AGENT', 'OPERATIVE',
  'ELITE', 'MODERATE', 'RADICAL', 'DISSIDENT', 'EXILE', 'IMMIGRANT', 'MIGRANT',
  'STUDENT', 'TEACHER', 'PROFESSOR', 'SCHOLAR', 'CLERIC', 'RELIGIOUS',
  'TERRORIST', 'TERRORISTS', 'EXTREMIST', 'EXTREMISTS', 'GUNMAN', 'GUNMEN',
  'ATTACKER', 'ATTACKERS', 'SUSPECT', 'SUSPECTS', 'VICTIM', 'VICTIMS',
  'TRIBE', 'TRIBAL', 'MILITIA', 'GANG', 'BANDIT', 'BANDITS', 'PIRATE', 'PIRATES',
  'AUTHORITIES', 'ADMINISTRATION', 'REGIME', 'JUNTA', 'COUNCIL', 'COMMITTEE',
  'COALITION', 'ALLIANCE', 'FRONT', 'MOVEMENT', 'ASSEMBLY', 'PARLIAMENT',
  'THE UN', 'THE EU', 'THE DRC', 'NATO', 'AIR FORCE', 'NAVY', 'ARMY',
  'FIGHTER JET', 'HEALTH MINIST', 'TARA', 'JOE BIDEN', 'DONALD TRUMP',
  'VLADIMIR PUTIN', 'XI JINPING', 'VOLODYMYR ZELENSKY', 'BENJAMIN NETANYAHU',
  'PRIME MINISTER', 'FOREIGN MINISTER', 'DEFENSE MINISTER', 'SECRETARY',
  'AMBASSADOR', 'ENVOY', 'NEGOTIATOR', 'ANALYST', 'EXPERT', 'ADVISOR',
  'SUPREME LEADER', 'AYATOLLAH', 'KING', 'QUEEN', 'PRINCE', 'PRINCESS',
  'CHANCELLOR', 'CHIEF', 'DIRECTOR', 'GENERAL', 'ADMIRAL', 'COLONEL',
  'CAPTAIN', 'LIEUTENANT', 'SERGEANT', 'CORPORAL', 'PRIVATE',
  'CONGRESSMAN', 'CONGRESSWOMAN', 'REPRESENTATIVE', 'DELEGATE',
  'UN', 'EU', 'DRC', 'AFGHAN', 'CONGO',
])

const COUNTRY_NAMES = new Set([
  'AFGHANISTAN', 'ALBANIA', 'ALGERIA', 'ANGOLA', 'ARGENTINA', 'ARMENIA', 'AUSTRALIA',
  'AUSTRIA', 'AZERBAIJAN', 'BAHRAIN', 'BANGLADESH', 'BELARUS', 'BELGIUM', 'BENIN',
  'BHUTAN', 'BOLIVIA', 'BOSNIA', 'BOTSWANA', 'BRAZIL', 'BRUNEI', 'BULGARIA',
  'BURKINA FASO', 'BURUNDI', 'CAMBODIA', 'CAMEROON', 'CANADA', 'CENTRAL AFRICAN REPUBLIC',
  'CHAD', 'CHILE', 'CHINA', 'CHINESE', 'COLOMBIA', 'CONGO', 'COSTA RICA', 'CROATIA',
  'CUBA', 'CYPRUS', 'CZECH', 'DENMARK', 'DJIBOUTI', 'DOMINICAN', 'DR CONGO', 'ECUADOR',
  'EGYPT', 'EGYPTIAN', 'EL SALVADOR', 'EQUATORIAL GUINEA', 'ERITREA', 'ESTONIA',
  'ETHIOPIA', 'ETHIOPIAN', 'FIJI', 'FINLAND', 'FRANCE', 'FRENCH', 'GABON', 'GAMBIA',
  'GEORGIA', 'GEORGIAN', 'GERMANY', 'GERMAN', 'GHANA', 'GREECE', 'GREEK', 'GUATEMALA',
  'GUINEA', 'GUYANA', 'HAITI', 'HAITIAN', 'HONDURAS', 'HUNGARY', 'HUNGARIAN', 'ICELAND',
  'INDIA', 'INDIAN', 'INDONESIA', 'INDONESIAN', 'IRAN', 'IRANIAN', 'IRAQ', 'IRAQI',
  'IRELAND', 'IRISH', 'ISRAEL', 'ISRAELI', 'ITALY', 'ITALIAN', 'IVORY COAST', 'JAMAICA',
  'JAPAN', 'JAPANESE', 'JORDAN', 'JORDANIAN', 'KAZAKHSTAN', 'KENYA', 'KENYAN', 'KOREA',
  'KOREAN', 'NORTH KOREA', 'NORTH KOREAN', 'SOUTH KOREA', 'SOUTH KOREAN', 'KUWAIT',
  'KUWAITI', 'KYRGYZSTAN', 'LAOS', 'LATVIA', 'LEBANON', 'LEBANESE', 'LESOTHO', 'LIBERIA',
  'LIBYA', 'LIBYAN', 'LITHUANIA', 'LUXEMBOURG', 'MADAGASCAR', 'MALAWI', 'MALAYSIA',
  'MALI', 'MALIAN', 'MALTA', 'MAURITANIA', 'MEXICO', 'MEXICAN', 'MOLDOVA', 'MONGOLIA',
  'MONGOLIAN', 'MONTENEGRO', 'MOROCCO', 'MOROCCAN', 'MOZAMBIQUE', 'MYANMAR', 'NAMIBIA',
  'NEPAL', 'NETHERLANDS', 'NEW ZEALAND', 'NICARAGUA', 'NIGER', 'NIGERIA', 'NIGERIAN',
  'NORWAY', 'NORWEGIAN', 'OMAN', 'PAKISTAN', 'PAKISTANI', 'PALESTINE', 'PALESTINIAN',
  'PANAMA', 'PAPUA NEW GUINEA', 'PARAGUAY', 'PERU', 'PERUVIAN', 'PHILIPPINES', 'FILIPINO',
  'POLAND', 'POLISH', 'PORTUGAL', 'PORTUGUESE', 'QATAR', 'ROMANIA', 'ROMANIAN', 'RUSSIA',
  'RUSSIAN', 'RWANDA', 'RWANDAN', 'SAUDI', 'SAUDI ARABIA', 'SENEGAL', 'SENEGALESE',
  'SERBIA', 'SERBIAN', 'SIERRA LEONE', 'SINGAPORE', 'SLOVAKIA', 'SLOVENIA', 'SOMALIA',
  'SOMALI', 'SOMALIAN', 'SOUTH AFRICA', 'SOUTH AFRICAN', 'SOUTH SUDAN', 'SPAIN', 'SPANISH',
  'SRI LANKA', 'SUDAN', 'SUDANESE', 'SURINAME', 'SWAZILAND', 'SWEDEN', 'SWEDISH',
  'SWITZERLAND', 'SWISS', 'SYRIA', 'SYRIAN', 'TAIWAN', 'TAIWANESE', 'TAJIKISTAN',
  'TANZANIA', 'TANZANIAN', 'THAILAND', 'THAI', 'TOGO', 'TRINIDAD', 'TUNISIA', 'TUNISIAN',
  'TURKEY', 'TURKISH', 'TURKMENISTAN', 'UGANDA', 'UGANDAN', 'UKRAINE', 'UKRAINIAN',
  'UNITED ARAB EMIRATES', 'UNITED KINGDOM', 'UNITED STATES', 'URUGUAY', 'UZBEKISTAN',
  'VENEZUELA', 'VENEZUELAN', 'VIETNAM', 'VIETNAMESE', 'YEMEN', 'YEMENI', 'ZAMBIA',
  'ZAMBIAN', 'ZIMBABWE', 'EUROPE', 'EUROPEAN', 'AFRICA', 'AFRICAN', 'ASIA', 'ASIAN',
  'ARAB', 'AMERICAN', 'BRITISH', 'CANADIAN', 'AUSTRALIAN',
])

const GENERIC_PLACES = new Set([
  'NEW YORK', 'WASHINGTON', 'FLORIDA', 'CALIFORNIA', 'TEXAS', 'PITTSBURGH', 'BUFFALO',
  'CHARLESTON', 'SOUTH CAROLINA', 'NORTH CAROLINA', 'VIRGINIA', 'OHIO', 'MICHIGAN',
  'ILLINOIS', 'GEORGIA', 'ARIZONA', 'COLORADO', 'OREGON', 'NEVADA', 'CONNECTICUT',
  'MOSCOW', 'KYIV', 'KIEV', 'LONDON', 'PARIS', 'BERLIN', 'BEIJING', 'TOKYO', 'BAGHDAD',
  'DAMASCUS', 'KABUL', 'TEHRAN', 'JERUSALEM', 'TEL AVIV', 'GAZA', 'CAIRO', 'RIYADH',
  'ANKARA', 'ISLAMABAD', 'NAIROBI', 'KINSHASA', 'MOGADISHU', 'KHARTOUM', 'TRIPOLI',
  'FEDERAL COURT', 'SUPREME COURT', 'CONGRESS', 'SENATE', 'DEPUTIES', 'HOSPITAL',
  'UNIVERSITY', 'SCHOOL', 'CHURCH', 'MOSQUE', 'MARKET', 'AIRPORT', 'PORT', 'PRISON',
  'EMBASSY', 'CONSULATE', 'NEWSPAPER', 'TELEVISION', 'RADIO', 'FACEBOOK', 'TWITTER',
  'FARS NEWS', 'TASS', 'REUTERS', 'AP', 'BBC', 'CNN', 'FOX NEWS',
])

function isGenericActor(name) {
  if (!name) return true
  const upper = name.toUpperCase().trim()
  if (GENERIC_ACTORS.has(upper)) return true
  if (COUNTRY_NAMES.has(upper)) return true
  if (GENERIC_PLACES.has(upper)) return true
  if (/^[A-Z][A-Z ]{0,14}$/.test(name.trim()) && name.trim().split(' ').length === 1 && name.trim().length <= 12) return true
  return false
}

const statusColors = {
  active_combat:  { bg: '#fff5f5', fg: '#c53030' },
  active:         { bg: '#fff5f5', fg: '#e53e3e' },
  escalating:     { bg: '#fffff0', fg: '#975a16' },
  tensions:       { bg: '#fffff0', fg: '#d69e2e' },
  ceasefire:      { bg: '#fffff0', fg: '#d69e2e' },
  frozen:         { bg: '#ebf8ff', fg: '#2c5282' },
  resolved:       { bg: '#f0fff4', fg: '#276749' },
}

const typeColors = {
  interstate_war: '#c53030',
  civil_war:      '#dd6b20',
  insurgency:     '#975a16',
  territorial_dispute: '#6b46c1',
  hybrid:         '#2c5282',
  ethnic_conflict:'#c53030',
  separatist:     '#dd6b20',
  proxy_war:      '#6b46c1',
  cyber_conflict: '#2b6cb0',
  political_crisis:      '#975a16',
  geopolitical_tensions: '#2c5282',
  gang_violence:         '#dd6b20',
}

const trendMap = {
  escalating:        { arrow: '↑', color: '#e53e3e', label: 'Escalating' },
  critical:          { arrow: '↑↑', color: '#9b2c2c', label: 'Critical' },
  stable:            { arrow: '→', color: '#d69e2e', label: 'Stable' },
  moderate:          { arrow: '↗', color: '#d69e2e', label: 'Moderate' },
  'de-escalating':   { arrow: '↓', color: '#38a169', label: 'De-escalating' },
  'de_escalating':   { arrow: '↓', color: '#38a169', label: 'De-escalating' },
  ceasefire:         { arrow: '■', color: '#2c5282', label: 'Ceasefire' },
  stalemate:         { arrow: '■', color: '#2c5282', label: 'Stalemate' },
  ongoing:           { arrow: '→', color: '#dd6b20', label: 'Ongoing' },
  unknown:           { arrow: '-', color: '#4a5568', label: 'Unknown' },
}

const fatalityColor = v => {
  if (v > 100000) return '#c53030'
  if (v > 10000) return '#e53e3e'
  if (v > 1000) return '#dd6b20'
  if (v > 100) return '#d69e2e'
  return '#38a169'
}

const intensityPct = (val) => {
  if (val == null) return 0
  if (val <= 1) return val * 100
  return Math.min(val * 10, 100)
}

const intensityDisplay = (val) => {
  if (val == null) return '-'
  if (val <= 1) return (val * 10).toFixed(1)
  return val.toFixed(1)
}

function getConflictCoords(conflict) {
  const primary = conflict.primary_country
  if (primary && CONFLICT_COORDS[primary]) return CONFLICT_COORDS[primary]
  const codes = Array.isArray(conflict.countries) ? conflict.countries : []
  for (const c of codes) {
    if (CONFLICT_COORDS[c]) return CONFLICT_COORDS[c]
  }
  return null
}

const formatDate = d => {
  if (!d) return '-'
  try { return new Date(d).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }) }
  catch { return d }
}

const formatDateShort = d => {
  if (!d) return '-'
  try { return new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: '2-digit' }) }
  catch { return d }
}

const formatDateTime = d => {
  if (!d) return '-'
  try {
    const dt = new Date(d)
    return dt.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' ' +
           dt.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false })
  } catch { return d }
}

const typeLabel = t => (t || '-').replace(/_/g, ' ')

const PIE_COLORS = ['#c53030', '#dd6b20', '#975a16', '#6b46c1', '#2c5282', '#38a169', '#d69e2e']

function renderAttackTypeBadges(attackTypes) {
  if (!Array.isArray(attackTypes) || attackTypes.length === 0) return <span style={{ color: '#a0aec0', fontSize: '10px' }}>--</span>
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px' }}>
      {attackTypes.slice(0, 5).map(at => {
        const info = ATTACK_TYPE_ICONS[at] || { label: typeLabel(at), symbol: at.slice(0, 2).toUpperCase(), color: '#718096' }
        return (
          <span key={at} title={info.label} style={{
            display: 'inline-flex', alignItems: 'center', gap: '2px',
            padding: '1px 5px', borderRadius: '2px', fontSize: '8px', fontWeight: '700',
            background: `${info.color}12`, color: info.color, border: `1px solid ${info.color}30`,
            fontFamily: "'JetBrains Mono', monospace", textTransform: 'uppercase',
            letterSpacing: '0.3px', whiteSpace: 'nowrap',
          }}>
            {info.label}
          </span>
        )
      })}
      {attackTypes.length > 5 && (
        <span style={{ fontSize: '8px', color: '#718096', alignSelf: 'center' }}>+{attackTypes.length - 5}</span>
      )}
    </div>
  )
}

/* ---------- pulsing animation keyframes (injected once) ---------- */
const PULSE_STYLE_ID = 'vantage-conflict-pulse'
if (typeof document !== 'undefined' && !document.getElementById(PULSE_STYLE_ID)) {
  const style = document.createElement('style')
  style.id = PULSE_STYLE_ID
  style.textContent = `
    @keyframes conflictPulse {
      0% { r: 12; opacity: 0.3; }
      100% { r: 24; opacity: 0; }
    }
    @keyframes conflictGlow {
      0%, 100% { filter: drop-shadow(0 0 2px currentColor); }
      50% { filter: drop-shadow(0 0 6px currentColor); }
    }
    .leaflet-popup-content-wrapper {
      border-radius: 6px !important;
      box-shadow: 0 4px 16px rgba(0,0,0,0.3) !important;
    }
    .leaflet-popup-tip { box-shadow: none !important; }
    .leaflet-container { font-family: 'Inter', sans-serif !important; }
    .leaflet-control-attribution { font-size: 9px !important; opacity: 0.3 !important; }
    .leaflet-tile-dark { filter: invert(1) hue-rotate(180deg) brightness(0.8) contrast(1.2) saturate(0.3); }
  `
  document.head.appendChild(style)
}

/* ---------- styles ---------- */

const s = {
  page: {
    minHeight: '100vh', height: '100vh', background: '#ffffff',
    color: '#4a5568', fontFamily: "'Inter', -apple-system, sans-serif",
    fontSize: '13px', display: 'flex', flexDirection: 'column',
    overflow: 'hidden',
  },
  topBar: {
    display: 'flex', alignItems: 'center', gap: '12px',
    height: '36px', padding: '0 16px', background: '#f8f9fa',
    borderBottom: '1px solid #e2e8f0', fontSize: '11px', flexShrink: 0,
  },
  backBtn: { background: 'none', border: 'none', color: '#4a5568', cursor: 'pointer', fontSize: '11px', padding: '0' },
  title: { fontWeight: '700', color: '#1a202c', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '1px' },
  badge: { background: '#fff5f5', color: '#c53030', fontSize: '10px', padding: '1px 6px', borderRadius: '2px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '600' },

  statBar: { display: 'flex', borderBottom: '1px solid #e2e8f0', flexShrink: 0 },
  statItem: { padding: '8px 16px', borderRight: '1px solid #e2e8f0' },
  statVal: { fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '600', color: '#1a202c' },
  statLbl: { fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', marginTop: '2px' },

  tabs: {
    display: 'flex', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa', flexShrink: 0,
  },
  tab: {
    padding: '7px 20px', fontSize: '10px', fontWeight: '600', textTransform: 'uppercase',
    letterSpacing: '1px', color: '#718096', cursor: 'pointer', border: 'none',
    background: 'none', borderBottom: '2px solid transparent', transition: 'all 0.15s',
  },
  tabActive: {
    color: '#1a202c', borderBottom: '2px solid #2c5282',
  },

  bodyWrap: { flex: 1, display: 'flex', overflow: 'hidden' },
  mainArea: { flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' },
  contentArea: { flex: 1, overflow: 'auto' },

  sidebar: {
    width: '360px', background: '#f8f9fa', borderLeft: '1px solid #e2e8f0',
    display: 'flex', flexDirection: 'column', overflow: 'auto', flexShrink: 0,
  },
  sidebarHead: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '10px 14px', borderBottom: '1px solid #e2e8f0', background: '#f8f9fa',
  },
  sidebarTitle: { fontSize: '13px', color: '#1a202c', fontWeight: '700' },
  closeBtn: { background: 'none', border: 'none', color: '#4a5568', cursor: 'pointer', fontSize: '16px', padding: '0' },
  sideSection: { padding: '10px 14px', borderBottom: '1px solid #e2e8f0' },
  sideLabel: { fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', marginBottom: '4px', fontWeight: '600' },
  sideVal: { fontSize: '12px', color: '#4a5568', lineHeight: '1.5' },
  sideStat: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '4px 0', borderBottom: '1px solid #f1f3f5' },
  riskBar: { width: '100%', height: '4px', background: '#f1f3f5', borderRadius: '2px', overflow: 'hidden', marginTop: '4px' },

  statusBadge: { fontSize: '8px', padding: '1px 5px', borderRadius: '2px', fontWeight: '600', textTransform: 'uppercase', whiteSpace: 'nowrap' },
  typeBadge: { fontSize: '8px', padding: '1px 5px', borderRadius: '2px', fontWeight: '600', textTransform: 'uppercase', whiteSpace: 'nowrap', background: '#ebf8ff', color: '#2b6cb0' },

  filterBar: {
    display: 'flex', alignItems: 'center', gap: '10px',
    padding: '6px 16px', borderBottom: '1px solid #e2e8f0',
    background: '#f8f9fa', flexShrink: 0,
  },
  filterLabel: { fontSize: '9px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px' },
  filterInput: {
    background: '#f1f3f5', border: '1px solid #e2e8f0', borderRadius: '2px',
    color: '#4a5568', padding: '4px 8px', fontSize: '11px', outline: 'none',
  },

  zoomBtn: {
    width: '28px', height: '28px', background: '#ffffff', border: '1px solid #e2e8f0',
    borderRadius: '3px', cursor: 'pointer', fontSize: '16px', fontWeight: '700',
    color: '#4a5568', display: 'flex', alignItems: 'center', justifyContent: 'center',
    boxShadow: '0 1px 3px rgba(0,0,0,0.08)',
  },

  headerRow: {
    display: 'flex', alignItems: 'center', padding: '6px 16px', gap: '12px',
    background: '#f8f9fa', borderBottom: '1px solid #e2e8f0',
    position: 'sticky', top: 0, zIndex: 1, flexShrink: 0,
  },
  headerCell: { fontSize: '10px', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px', fontWeight: '600' },
  row: {
    display: 'flex', alignItems: 'center', padding: '8px 16px', gap: '12px',
    borderBottom: '1px solid #f1f3f5', cursor: 'pointer', transition: 'background 0.1s',
  },
  conflictName: { fontSize: '13px', color: '#1a202c', fontWeight: '600', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' },
  countriesCell: { fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', color: '#2b6cb0', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' },
  monoCell: { fontFamily: "'JetBrains Mono', monospace", fontSize: '12px', textAlign: 'right' },
}

const col = {
  status:     { width: '90px', minWidth: '90px', flexShrink: 0 },
  name:       { width: '160px', minWidth: '120px', flex: 1 },
  type:       { width: '90px', minWidth: '80px', flexShrink: 0 },
  countries:  { width: '110px', minWidth: '80px', flexShrink: 0 },
  attacks:    { width: '200px', minWidth: '140px', flexShrink: 0 },
  fatalities: { width: '80px', minWidth: '60px', flexShrink: 0, textAlign: 'right' },
  displaced:  { width: '80px', minWidth: '60px', flexShrink: 0, textAlign: 'right' },
  trend:      { width: '50px', minWidth: '50px', flexShrink: 0, textAlign: 'center' },
  intensity:  { width: '60px', minWidth: '50px', flexShrink: 0, textAlign: 'right' },
}

const TABS = [
  { key: 'map', label: 'Conflict Map' },
  { key: 'analysis', label: 'Analysis' },
]

/* ---------- component ---------- */

export default function ConflictsPage() {
  const navigate = useNavigate()
  const params = new URLSearchParams(window.location.search)
  const [activeTab, setActiveTab] = useState('map')
  const [conflicts, setConflicts] = useState([])
  const [events, setEvents] = useState([])
  const [news, setNews] = useState([])
  const [loading, setLoading] = useState(true)
  const [eventsLoading, setEventsLoading] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const [statusFilter, setStatusFilter] = useState(params.get('status') || 'all')
  const [typeFilter, setTypeFilter] = useState('all')
  const [sortBy, setSortBy] = useState(params.get('sort') || 'intensity')
  const [hoveredId, setHoveredId] = useState(null)
  const [collapsedSections, setCollapsedSections] = useState({})
  const [conflictEvents, setConflictEvents] = useState([])
  const [eventsVisible, setEventsVisible] = useState(true)
  const [allEvents, setAllEvents] = useState([])
  const [allEventsLoading, setAllEventsLoading] = useState(false)
  const [tileLayer, setTileLayer] = useState('street')
  const [mapZoom, setMapZoom] = useState(3)
  const [daysBack, setDaysBack] = useState(30)
  const [activeEventTypes, setActiveEventTypes] = useState(new Set(Object.keys(EVENT_TYPE_COLORS)))
  const [flyTo, setFlyTo] = useState(null)
  const [showEventFeed, setShowEventFeed] = useState(true)

  useEffect(() => {
    fetch('/api/conflicts')
      .then(r => r.json())
      .then(data => { setConflicts(Array.isArray(data) ? data : []); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (conflicts.length === 0) return
    setAllEventsLoading(true)
    fetch(`/api/conflicts/all-events?days=${daysBack}&limit=200`)
      .then(r => r.json())
      .then(data => {
        setAllEvents(Array.isArray(data) ? data : [])
        setAllEventsLoading(false)
      })
      .catch(() => { setAllEvents([]); setAllEventsLoading(false) })
  }, [conflicts, daysBack])

  useEffect(() => {
    if (activeTab === 'analysis') {
      setEventsLoading(true)
      Promise.all([
        fetch('/api/events?category=armed_conflict&days=30').then(r => r.json()).catch(() => []),
        fetch('/api/explore/stories?type=conflict&days=7').then(r => r.json()).catch(() => []),
      ]).then(([ev, nw]) => {
        setEvents(Array.isArray(ev) ? ev : [])
        setNews(Array.isArray(nw) ? nw : [])
        setEventsLoading(false)
      })
    }
  }, [activeTab])

  const uniqueTypes = useMemo(() => [...new Set(conflicts.map(c => c.type).filter(Boolean))], [conflicts])

  const filtered = useMemo(() => {
    let list = conflicts
      .filter(c => statusFilter === 'all' || c.status === statusFilter)
      .filter(c => typeFilter === 'all' || c.type === typeFilter)
    const trendOrder = { escalating: 0, stable: 1, 'de-escalating': 2 }
    const sortFns = {
      intensity: (a, b) => (b.intensity || 0) - (a.intensity || 0),
      fatalities: (a, b) => (b.fatalities || 0) - (a.fatalities || 0),
      displaced: (a, b) => (b.displaced || 0) - (a.displaced || 0),
      name: (a, b) => (a.name || '').localeCompare(b.name || ''),
      trend: (a, b) => (trendOrder[a.trend] ?? 9) - (trendOrder[b.trend] ?? 9),
    }
    return list.sort(sortFns[sortBy] || sortFns.intensity)
  }, [conflicts, statusFilter, typeFilter, sortBy])

  const filteredMapEvents = useMemo(() => {
    return allEvents.filter(ev => {
      if (ev.lat == null || ev.lon == null) return false
      if (!activeEventTypes.has(ev.type)) return false
      if (statusFilter !== 'all') {
        const conflict = conflicts.find(c => c.id === ev._conflictId)
        if (conflict && conflict.status !== statusFilter) return false
      }
      if (typeFilter !== 'all') {
        const conflict = conflicts.find(c => c.id === ev._conflictId)
        if (conflict && conflict.type !== typeFilter) return false
      }
      return true
    })
  }, [allEvents, activeEventTypes, statusFilter, typeFilter, conflicts])

  const toggleEventType = useCallback((type) => {
    setActiveEventTypes(prev => {
      const next = new Set(prev)
      if (next.has(type)) next.delete(type)
      else next.add(type)
      return next
    })
  }, [])

  const totalConflicts = conflicts.length
  const totalFatalities = conflicts.reduce((sum, c) => sum + (c.fatalities || 0), 0)
  const totalDisplaced = conflicts.reduce((sum, c) => sum + (c.displaced || 0), 0)
  const activeCombatCount = conflicts.filter(c => c.status === 'active_combat').length

  const selected = conflicts.find(c => c.id === selectedId)

  const zoomToConflict = useCallback((conflict) => {
    const coords = getConflictCoords(conflict)
    if (coords) setFlyTo({ center: [coords[1], coords[0]], zoom: 7, _ts: Date.now() })
    setSelectedId(conflict.id)
    setShowEventFeed(false)
    fetch(`/api/conflicts/${conflict.id}/events?days=90&limit=500`)
      .then(r => r.json())
      .then(data => setConflictEvents(Array.isArray(data.events) ? data.events : []))
      .catch(() => setConflictEvents([]))
  }, [])

  /* ---------- TAB: Conflict Map (Leaflet) ---------- */

  const sortedFeedEvents = useMemo(() => {
    return [...filteredMapEvents]
      .filter(ev => {
        if (ev.actor1 && ev.actor2 && ev.actor1.toUpperCase() === ev.actor2.toUpperCase()) return false
        if (ev.actor1 && isGenericActor(ev.actor1) && (!ev.actor2 || isGenericActor(ev.actor2))) return false
        return true
      })
      .sort((a, b) => new Date(b.date || 0) - new Date(a.date || 0)).slice(0, 200)
  }, [filteredMapEvents])

  const renderMapTab = () => (
    <div style={s.bodyWrap}>
      <div style={s.mainArea}>
        <div style={{ position: 'relative', flex: 1, display: 'flex', flexDirection: 'column' }}>
          {/* control bar */}
          <div style={{
            display: 'flex', alignItems: 'center', gap: '8px',
            padding: '5px 12px', background: '#f7fafc', borderBottom: '1px solid #e2e8f0',
            fontSize: '10px', flexShrink: 0, flexWrap: 'wrap',
            position: 'relative', zIndex: 1000,
          }}>
            <span style={{ color: '#e53e3e', fontWeight: '700', letterSpacing: '1px', textTransform: 'uppercase', fontSize: '9px' }}>LIVE MAP</span>
            <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />

            {Object.entries(EVENT_TYPE_COLORS).map(([key, color]) => {
              const active = activeEventTypes.has(key)
              return (
                <button key={key} onClick={() => toggleEventType(key)} style={{
                  display: 'flex', alignItems: 'center', gap: '4px',
                  padding: '2px 7px', borderRadius: '3px', fontSize: '9px', fontWeight: '600',
                  background: active ? `${color}30` : 'transparent',
                  color: active ? color : '#555',
                  border: `1px solid ${active ? color + '60' : '#cbd5e0'}`,
                  cursor: 'pointer', transition: 'all 0.15s',
                }}>
                  <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: active ? color : '#555' }} />
                  {EVENT_TYPE_LABELS[key] || key}
                </button>
              )
            })}

            <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
            <span style={{ color: '#718096', fontSize: '9px' }}>DAYS</span>
            <select
              value={daysBack}
              onChange={e => setDaysBack(Number(e.target.value))}
              style={{ background: '#fff', color: '#4a5568', border: '1px solid #cbd5e0', borderRadius: '3px', padding: '2px 4px', fontSize: '10px' }}
            >
              <option value={7}>7</option>
              <option value={14}>14</option>
              <option value={30}>30</option>
              <option value={60}>60</option>
              <option value={90}>90</option>
            </select>

            <span style={{ width: '1px', height: '14px', background: '#e2e8f0' }} />
            <span style={{ color: '#718096', fontSize: '9px' }}>MAP</span>
            <div style={{ display: 'flex', gap: '2px' }}>
              {Object.entries(TILE_LAYERS).map(([key, layer]) => (
                <button key={key} onClick={() => setTileLayer(key)} style={{
                  padding: '2px 6px', borderRadius: '3px', fontSize: '9px', fontWeight: '600',
                  background: tileLayer === key ? '#4a5568' : 'transparent',
                  color: tileLayer === key ? '#fff' : '#718096',
                  border: 'none', cursor: 'pointer',
                }}>
                  {layer.label}
                </button>
              ))}
            </div>

            <div style={{ marginLeft: 'auto', display: 'flex', gap: '8px', alignItems: 'center' }}>
              <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', color: allEventsLoading ? '#d69e2e' : '#38a169' }}>
                {allEventsLoading ? 'Loading...' : `${filteredMapEvents.length} events`}
              </span>
              <button
                onClick={() => setShowEventFeed(v => !v)}
                style={{
                  padding: '2px 7px', borderRadius: '3px', fontSize: '9px', fontWeight: '600',
                  background: showEventFeed ? '#ebf8ff' : 'transparent',
                  color: showEventFeed ? '#3182ce' : '#718096',
                  border: `1px solid ${showEventFeed ? '#90cdf4' : '#cbd5e0'}`,
                  cursor: 'pointer',
                }}
              >
                {showEventFeed ? 'FEED ON' : 'FEED OFF'}
              </button>
            </div>
          </div>

          {/* map + feed */}
          <div style={{ flex: 1, display: 'flex', minHeight: 0 }}>

            {/* event feed panel */}
            {showEventFeed && !selected && (
              <div style={{
                width: '320px', flexShrink: 0, background: '#fff', borderRight: '1px solid #e2e8f0',
                overflow: 'auto', display: 'flex', flexDirection: 'column',
              }}>
                <div style={{
                  padding: '8px 12px', borderBottom: '1px solid #e2e8f0',
                  fontSize: '9px', fontWeight: '700', color: '#e53e3e', textTransform: 'uppercase', letterSpacing: '1px',
                  display: 'flex', justifyContent: 'space-between',
                }}>
                  <span>Latest Events</span>
                  <span style={{ color: '#a0aec0', fontWeight: '400' }}>{sortedFeedEvents.length}</span>
                </div>
                {sortedFeedEvents.map((ev, i) => {
                  const evColor = EVENT_TYPE_COLORS[ev.type] || '#718096'
                  const city = normalizeLocation(ev.location)?.split(',')[0]?.trim()
                  return (
                    <div key={`feed-${ev.id}-${i}`}
                      style={{
                        padding: '7px 12px', borderBottom: '1px solid #edf2f7', cursor: 'pointer',
                        transition: 'background 0.1s', borderLeft: `3px solid ${evColor}`,
                      }}
                      onClick={() => {
                        if (ev.lat != null && ev.lon != null) setFlyTo({ center: [ev.lat, ev.lon], zoom: 10, _ts: Date.now() })
                      }}
                      onMouseEnter={e => e.currentTarget.style.background = '#f7fafc'}
                      onMouseLeave={e => e.currentTarget.style.background = 'transparent'}
                    >
                      <div style={{ display: 'flex', gap: '6px', alignItems: 'center', marginBottom: '3px' }}>
                        <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: evColor, flexShrink: 0 }} />
                        <span style={{ fontSize: '9px', color: evColor, fontWeight: '700', textTransform: 'uppercase' }}>
                          {EVENT_TYPE_LABELS[ev.type] || ev.type}
                        </span>
                        <span style={{ fontSize: '9px', color: '#a0aec0', fontFamily: "'JetBrains Mono', monospace", marginLeft: 'auto' }}>
                          {formatDateShort(ev.date)}
                        </span>
                      </div>
                      <div style={{ fontSize: '11px', color: '#2d3748', lineHeight: '1.3', marginBottom: '2px', fontWeight: '600' }}>
                        {city || normalizeLocation(ev.location) || ev._conflictName}
                      </div>
                      <div style={{ display: 'flex', gap: '8px', marginTop: '2px' }}>
                        {ev.fatalities > 0 && (
                          <span style={{ fontSize: '9px', color: '#e53e3e', fontFamily: "'JetBrains Mono', monospace", fontWeight: '600' }}>
                            {ev.fatalities} killed
                          </span>
                        )}
                        <span style={{ fontSize: '9px', color: '#a0aec0' }}>{ev._conflictName}</span>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}

            {/* leaflet map */}
            <div style={{ flex: 1, position: 'relative' }}>
              <MapContainer
                center={[25, 30]}
                zoom={3}
                minZoom={2}
                maxZoom={18}
                style={{ height: '100%', width: '100%', background: TILE_LAYERS[tileLayer].dark ? '#1a1a2e' : '#e8e8e8' }}
                zoomControl={false}
              >
                <TileLayer
                  key={tileLayer}
                  url={TILE_LAYERS[tileLayer].url}
                  {...(TILE_LAYERS[tileLayer].sub ? { subdomains: 'abc' } : {})}
                  attribution='&copy; Esri, OpenStreetMap contributors'
                />
                <MapController flyTo={flyTo} />
                <MapZoomTracker onZoom={setMapZoom} />

                {/* per-event area glow — overlapping circles build up density in active regions */}
                {eventsVisible && filteredMapEvents.map((ev, idx) => {
                  const evColor = EVENT_TYPE_COLORS[ev.type] || '#718096'
                  const fat = ev.fatalities || 0
                  const glowRadius = fat > 50 ? 40000 : fat > 10 ? 30000 : 20000
                  return (
                    <Circle
                      key={`glow-${idx}-${ev.id}`}
                      center={[ev.lat, ev.lon]}
                      radius={glowRadius}
                      pathOptions={{ stroke: false, fillColor: evColor, fillOpacity: 0.07 }}
                    />
                  )
                })}

                {/* conflict zone center markers — clickable for sidebar */}
                {filtered.map(conflict => {
                  const coords = getConflictCoords(conflict)
                  if (!coords) return null
                  const tColor = typeColors[conflict.type] || '#4a5568'
                  const isSelected = selectedId === conflict.id
                  return (
                    <CircleMarker
                      key={`zone-${conflict.id}`}
                      center={[coords[1], coords[0]]}
                      radius={isSelected ? 10 : 7}
                      pathOptions={{
                        color: isSelected ? '#fff' : tColor,
                        weight: isSelected ? 2.5 : 1.5,
                        fillColor: tColor,
                        fillOpacity: 0.8,
                      }}
                      eventHandlers={{ click: () => zoomToConflict(conflict) }}
                    >
                      <Popup>
                        <div style={{ minWidth: '220px', fontFamily: "'Inter', sans-serif" }}>
                          <div style={{ fontSize: '14px', fontWeight: '700', color: '#1a202c', marginBottom: '6px' }}>{conflict.name}</div>
                          <div style={{ display: 'flex', gap: '4px', marginBottom: '6px', flexWrap: 'wrap' }}>
                            <span style={{ ...s.statusBadge, background: (statusColors[conflict.status] || {}).bg, color: (statusColors[conflict.status] || {}).fg }}>{typeLabel(conflict.status)}</span>
                            <span style={{ ...s.typeBadge, color: tColor }}>{typeLabel(conflict.type)}</span>
                          </div>
                          <div style={{ display: 'flex', gap: '12px', fontSize: '11px', marginBottom: '4px' }}>
                            <span>Fatalities: <strong style={{ color: fatalityColor(conflict.fatalities || 0) }}>{fmtNum(conflict.fatalities)}</strong></span>
                            <span>Displaced: <strong style={{ color: '#dd6b20' }}>{fmtNum(conflict.displaced)}</strong></span>
                          </div>
                          {conflict.description && (
                            <div style={{ fontSize: '11px', color: '#4a5568', lineHeight: '1.4', marginTop: '4px' }}>
                              {conflict.description.length > 200 ? conflict.description.slice(0, 200) + '...' : conflict.description}
                            </div>
                          )}
                        </div>
                      </Popup>
                    </CircleMarker>
                  )
                })}

                {/* individual event markers */}
                {eventsVisible && filteredMapEvents.map((ev, idx) => {
                  const evColor = EVENT_TYPE_COLORS[ev.type] || '#718096'
                  const fat = ev.fatalities || 0
                  return (
                    <Marker
                      key={`ev-${idx}-${ev.id}`}
                      position={[ev.lat, ev.lon]}
                      icon={createEventIcon(ev, mapZoom)}
                    >
                      <Popup>
                        <div style={{ minWidth: '200px', fontFamily: "'Inter', sans-serif" }}>
                          <div style={{ display: 'flex', gap: '6px', alignItems: 'center', marginBottom: '4px' }}>
                            <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: evColor }} />
                            <span style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c', textTransform: 'uppercase' }}>
                              {EVENT_TYPE_LABELS[ev.type] || ev.type}
                            </span>
                          </div>
                          {ev.date && <div style={{ fontSize: '11px', color: '#718096', fontFamily: "'JetBrains Mono', monospace", marginBottom: '3px' }}>{formatDateTime(ev.date)}</div>}
                          {ev.location && <div style={{ fontSize: '12px', color: '#4a5568', marginBottom: '3px' }}>{normalizeLocation(ev.location)}</div>}
                          {fat > 0 && <div style={{ fontSize: '11px', color: '#c53030', fontWeight: '600' }}>{fat} fatalities</div>}
                          <div style={{ fontSize: '9px', color: '#a0aec0', marginTop: '4px' }}>{ev._conflictName}</div>
                        </div>
                      </Popup>
                    </Marker>
                  )
                })}
              </MapContainer>

              {/* legend overlay */}
              <div style={{
                position: 'absolute', bottom: '12px', left: '12px', zIndex: 1000,
                background: 'rgba(255,255,255,0.95)', padding: '8px 12px', borderRadius: '4px',
                border: '1px solid #e2e8f0', maxWidth: '300px', boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
              }}>
                <div style={{ fontSize: '9px', fontWeight: '700', color: '#718096', textTransform: 'uppercase', letterSpacing: '1px', marginBottom: '5px' }}>
                  Event Types ({filteredMapEvents.length})
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px 8px' }}>
                  {Object.entries(EVENT_TYPE_COLORS).map(([key, color]) => {
                    const count = filteredMapEvents.filter(e => e.type === key).length
                    return (
                      <span key={key} style={{ display: 'flex', alignItems: 'center', gap: '3px', fontSize: '9px', color: '#4a5568' }}>
                        <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: color }} />
                        {EVENT_TYPE_LABELS[key] || key} <span style={{ color: '#a0aec0', fontFamily: "'JetBrains Mono', monospace" }}>({count})</span>
                      </span>
                    )
                  })}
                </div>
                <div style={{ marginTop: '5px', paddingTop: '4px', borderTop: '1px solid #e2e8f0', display: 'flex', gap: '10px', fontSize: '9px', color: '#718096', flexWrap: 'wrap' }}>
                  <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
                    <span style={{ width: '14px', height: '14px', borderRadius: '50%', background: 'rgba(197,48,48,0.15)' }} />
                    Active region
                  </span>
                  <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
                    <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: '#c53030', border: '1.5px solid rgba(255,255,255,0.6)' }} />
                    Event
                  </span>
                  <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
                    <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#c53030', opacity: 0.8 }} />
                    Conflict zone
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* sidebar detail panel */}
      {selected && renderSidebar()}
    </div>
  )

  /* ---------- TAB: Active Conflicts ---------- */
  const toggleSection = key => setCollapsedSections(prev => ({ ...prev, [key]: !prev[key] }))
  const sectionHead = (key, title, extra) => (
    <div
      onClick={() => toggleSection(key)}
      style={{
        display: 'flex', alignItems: 'center', gap: '8px', padding: '8px 16px',
        background: '#f8f9fa', borderBottom: '1px solid #e2e8f0', cursor: 'pointer',
        fontSize: '10px', fontWeight: '700', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '1px',
      }}>
      <span style={{ fontSize: '8px', color: '#a0aec0' }}>{collapsedSections[key] ? '\u25B6' : '\u25BC'}</span>
      {title}
      {extra && <span style={{ marginLeft: 'auto', fontWeight: '400', color: '#a0aec0', textTransform: 'none', letterSpacing: '0' }}>{extra}</span>}
    </div>
  )

  const dailyActivity = useMemo(() => {
    const byDay = {}
    allEvents.forEach(ev => {
      const d = (ev.date || '').slice(0, 10)
      if (!d) return
      if (!byDay[d]) byDay[d] = { date: d, battle: 0, explosion_remote_violence: 0, violence_against_civilians: 0, protest: 0, riot: 0, strategic_development: 0, total: 0, fatalities: 0 }
      byDay[d][ev.type] = (byDay[d][ev.type] || 0) + 1
      byDay[d].total += 1
      byDay[d].fatalities += (ev.fatalities || 0)
    })
    return Object.values(byDay).sort((a, b) => a.date.localeCompare(b.date)).slice(-30)
  }, [allEvents])

  const actorFrequency = useMemo(() => {
    const actors = {}
    allEvents.forEach(ev => {
      ;[ev.actor1, ev.actor2].forEach(a => {
        if (!a || isGenericActor(a)) return
        if (!actors[a]) actors[a] = { name: a, events: 0, fatalities: 0, conflicts: new Set() }
        actors[a].events += 1
        actors[a].fatalities += (ev.fatalities || 0)
        if (ev._conflictName) actors[a].conflicts.add(ev._conflictName)
      })
    })
    return Object.values(actors)
      .map(a => ({ ...a, conflicts: [...a.conflicts] }))
      .sort((a, b) => b.events - a.events)
      .slice(0, 20)
  }, [allEvents])

  const conflictActivity = useMemo(() => {
    const byConflict = {}
    allEvents.forEach(ev => {
      const name = ev._conflictName || 'Unknown'
      if (!byConflict[name]) byConflict[name] = { name, events: 0, fatalities: 0, battles: 0, latest: '' }
      byConflict[name].events += 1
      byConflict[name].fatalities += (ev.fatalities || 0)
      if (ev.type === 'battle') byConflict[name].battles += 1
      if ((ev.date || '') > (byConflict[name].latest || '')) byConflict[name].latest = ev.date
    })
    return Object.values(byConflict).sort((a, b) => b.events - a.events)
  }, [allEvents])

  const renderAnalysisTab = () => {
    const sortedTimelineEvents = [...events].sort((a, b) => new Date(b.date) - new Date(a.date))
    const escalatingCount = conflicts.filter(c => c.trend === 'escalating').length
    const stableCount = conflicts.filter(c => c.trend === 'stable').length
    const deescalatingCount = conflicts.filter(c => c.trend === 'de_escalating' || c.trend === 'de-escalating').length
    const ceasefireCount = conflicts.filter(c => c.trend === 'ceasefire').length

    const typeCounts = {}
    conflicts.forEach(c => { const t = c.type || 'unknown'; typeCounts[t] = (typeCounts[t] || 0) + 1 })
    const byType = Object.entries(typeCounts).map(([name, value]) => ({
      name: typeLabel(name), value, fill: typeColors[name] || PIE_COLORS[Object.keys(typeCounts).indexOf(name) % PIE_COLORS.length],
    })).sort((a, b) => b.value - a.value)

    const fatalitiesData = [...conflicts]
      .sort((a, b) => (b.fatalities || 0) - (a.fatalities || 0))
      .slice(0, 12)
      .map(c => ({
        name: c.name?.length > 25 ? c.name.slice(0, 25) + '...' : c.name,
        fatalities: c.fatalities || 0,
        fill: typeColors[c.type] || '#4a5568',
      }))

    const aCard = { border: '1px solid #e2e8f0', borderRadius: '4px', padding: '14px 16px', background: '#fafbfc' }
    const aHead = { fontSize: '10px', fontWeight: '700', color: '#4a5568', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '10px' }

    return (
      <div style={s.bodyWrap}>
        <div style={s.mainArea}>
          <div style={{ flex: 1, overflow: 'auto', padding: '12px 16px' }}>
            {/* ── KPI Strip ── */}
            <div style={{ display: 'flex', gap: '1px', background: '#e2e8f0', borderRadius: '4px', overflow: 'hidden', marginBottom: '16px' }}>
              {[
                { label: 'Total Conflicts', value: totalConflicts, color: '#1a202c', action: () => setStatusFilter('all') },
                { label: 'Active Combat', value: activeCombatCount, color: '#c53030', action: () => setStatusFilter('active_combat') },
                { label: 'Total Fatalities', value: fmtNum(totalFatalities), color: '#e53e3e', action: () => setSortBy('fatalities') },
                { label: 'Displaced', value: fmtNum(totalDisplaced), color: '#975a16', action: () => setSortBy('displaced') },
                { label: 'Events (' + daysBack + 'd)', value: fmtNum(allEvents.length), color: '#2c5282' },
                { label: 'Escalating', value: escalatingCount, color: '#e53e3e', arrow: '\u2191', action: () => setSortBy('trend') },
                { label: 'Stable', value: stableCount, color: '#d69e2e', arrow: '\u2192' },
                { label: 'De-escalating', value: deescalatingCount, color: '#38a169', arrow: '\u2193' },
              ].map(item => (
                <div key={item.label} style={{ flex: 1, background: '#fff', padding: '10px 12px', textAlign: 'center', cursor: item.action ? 'pointer' : 'default', transition: 'background 0.15s' }}
                  onClick={item.action}
                  onMouseEnter={e => { if (item.action) e.currentTarget.style.background = '#f7fafc' }}
                  onMouseLeave={e => e.currentTarget.style.background = '#fff'}>
                  <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '18px', fontWeight: '700', color: item.color }}>
                    {item.arrow && <span style={{ fontSize: '13px', marginRight: '2px' }}>{item.arrow}</span>}{item.value}
                  </div>
                  <div style={{ fontSize: '8px', color: '#a0aec0', textTransform: 'uppercase', letterSpacing: '0.5px', marginTop: '1px' }}>{item.label}</div>
                </div>
              ))}
            </div>

            {/* ── Row 1: Event Activity + Escalation Matrix ── */}
            <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '16px', marginBottom: '16px' }}>
              <div style={aCard}>
                <div style={aHead}>Event Activity — Last {dailyActivity.length} Days</div>
                {dailyActivity.length > 0 ? (
                  <ResponsiveContainer width="100%" height={220}>
                    <AreaChart data={dailyActivity} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                      <XAxis dataKey="date" tick={{ fontSize: 8 }} tickFormatter={v => v?.slice(5)} />
                      <YAxis tick={{ fontSize: 9 }} width={30} />
                      <RTooltip contentStyle={{ fontSize: '10px' }} />
                      <Area type="monotone" dataKey="battle" stackId="1" stroke="#c53030" fill="#c53030" fillOpacity={0.7} name="Battle" />
                      <Area type="monotone" dataKey="explosion_remote_violence" stackId="1" stroke="#dd6b20" fill="#dd6b20" fillOpacity={0.7} name="Explosions" />
                      <Area type="monotone" dataKey="violence_against_civilians" stackId="1" stroke="#9b2c2c" fill="#9b2c2c" fillOpacity={0.7} name="Violence vs Civilians" />
                      <Area type="monotone" dataKey="protest" stackId="1" stroke="#d69e2e" fill="#d69e2e" fillOpacity={0.7} name="Protest" />
                      <Area type="monotone" dataKey="riot" stackId="1" stroke="#975a16" fill="#975a16" fillOpacity={0.7} name="Riot" />
                      <Area type="monotone" dataKey="strategic_development" stackId="1" stroke="#2c5282" fill="#2c5282" fillOpacity={0.7} name="Strategic" />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : <div style={{ height: 220, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#a0aec0', fontSize: '11px' }}>{allEventsLoading ? 'Loading events...' : 'No event data'}</div>}
              </div>

              <div style={aCard}>
                <div style={aHead}>Escalation Matrix</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                  {conflicts.filter(c => c.trend === 'escalating').map(c => {
                    const tr = trendMap[c.trend] || trendMap.unknown
                    return (
                      <div key={c.id} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '6px 8px', background: '#fff5f5', borderRadius: '3px', borderLeft: '3px solid #e53e3e', cursor: 'pointer' }} onClick={() => setSelectedId(c.id)}>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '14px', color: '#e53e3e' }}>{tr.arrow}</span>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{c.name}</div>
                          <div style={{ fontSize: '9px', color: '#718096' }}>{fmtNum(c.fatalities)} fatalities</div>
                        </div>
                        <div style={{ fontSize: '11px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: '#c53030' }}>{intensityDisplay(c.intensity)}</div>
                      </div>
                    )
                  })}
                  {conflicts.filter(c => c.trend === 'de_escalating' || c.trend === 'de-escalating').map(c => {
                    const tr = trendMap[c.trend] || trendMap.unknown
                    return (
                      <div key={c.id} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '6px 8px', background: '#f0fff4', borderRadius: '3px', borderLeft: '3px solid #38a169', cursor: 'pointer' }} onClick={() => setSelectedId(c.id)}>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '14px', color: '#38a169' }}>{tr.arrow}</span>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{ fontSize: '11px', fontWeight: '700', color: '#1a202c', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{c.name}</div>
                          <div style={{ fontSize: '9px', color: '#718096' }}>{fmtNum(c.fatalities)} fatalities</div>
                        </div>
                        <div style={{ fontSize: '11px', fontFamily: "'JetBrains Mono', monospace", fontWeight: '700', color: '#38a169' }}>{intensityDisplay(c.intensity)}</div>
                      </div>
                    )
                  })}
                  {ceasefireCount > 0 && (
                    <div style={{ marginTop: '4px', padding: '6px 8px', background: '#ebf8ff', borderRadius: '3px', fontSize: '10px', color: '#2c5282', fontWeight: '600' }}>
                      {ceasefireCount} conflict{ceasefireCount > 1 ? 's' : ''} under ceasefire
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* ── Row 2: Conflict Activity Heatmap + Actor Analysis ── */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
              <div style={aCard}>
                <div style={aHead}>Event Volume by Conflict ({daysBack}d)</div>
                {conflictActivity.length > 0 ? (
                  <ResponsiveContainer width="100%" height={Math.min(conflictActivity.length * 28 + 30, 350)}>
                    <BarChart data={conflictActivity.slice(0, 12)} layout="vertical" margin={{ left: 120, right: 20, top: 4, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f3f5" />
                      <XAxis type="number" tick={{ fontSize: 9 }} />
                      <YAxis type="category" dataKey="name" tick={{ fontSize: 9 }} width={120} tickFormatter={v => v?.length > 22 ? v.slice(0, 22) + '...' : v} />
                      <RTooltip contentStyle={{ fontSize: '10px' }} />
                      <Bar dataKey="events" fill="#2c5282" radius={[0, 2, 2, 0]} name="Events" />
                    </BarChart>
                  </ResponsiveContainer>
                ) : <div style={{ height: 200, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#a0aec0', fontSize: '11px' }}>No event data</div>}
              </div>

              <div style={aCard}>
                <div style={aHead}>Most Active Actors ({daysBack}d)</div>
                <div style={{ maxHeight: '340px', overflow: 'auto' }}>
                  {actorFrequency.map((actor, i) => (
                    <div key={actor.name} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '5px 0', borderBottom: '1px solid #f1f3f5' }}>
                      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '10px', color: '#a0aec0', width: '18px', textAlign: 'right' }}>{i + 1}</span>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: '11px', fontWeight: '600', color: '#1a202c', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{actor.name}</div>
                        <div style={{ fontSize: '9px', color: '#718096', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{actor.conflicts.join(', ')}</div>
                      </div>
                      <div style={{ textAlign: 'right', flexShrink: 0 }}>
                        <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', fontWeight: '700', color: '#2c5282' }}>{actor.events}</div>
                        {actor.fatalities > 0 && <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '9px', color: '#c53030' }}>{fmtNum(actor.fatalities)} killed</div>}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* ── Row 3: Conflicts Table ── */}
            <div style={aCard}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                <span style={aHead}>Active Conflicts — {filtered.length} zones</span>
                <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                  <span style={{ fontSize: '9px', color: '#718096' }}>STATUS</span>
                  <select style={s.filterInput} value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
                    <option value="all">All</option>
                    <option value="active_combat">Active Combat</option>
                    <option value="escalating">Escalating</option>
                    <option value="ceasefire">Ceasefire</option>
                    <option value="frozen">Frozen</option>
                  </select>
                  <span style={{ fontSize: '9px', color: '#718096' }}>TYPE</span>
                  <select style={s.filterInput} value={typeFilter} onChange={e => setTypeFilter(e.target.value)}>
                    <option value="all">All</option>
                    {uniqueTypes.map(t => <option key={t} value={t}>{typeLabel(t)}</option>)}
                  </select>
                  <span style={{ fontSize: '9px', color: '#718096' }}>SORT</span>
                  <select style={s.filterInput} value={sortBy} onChange={e => setSortBy(e.target.value)}>
                    <option value="intensity">Intensity</option>
                    <option value="fatalities">Fatalities</option>
                    <option value="displaced">Displaced</option>
                    <option value="name">Name</option>
                  </select>
                </div>
              </div>
              <div style={{ maxHeight: '500px', overflow: 'auto' }}>
                <div style={{ ...s.headerRow, background: '#f8f9fa', margin: '0 -16px', padding: '6px 16px' }}>
                  <div style={{ ...s.headerCell, ...col.status }}>STATUS</div>
                  <div style={{ ...s.headerCell, ...col.name }}>CONFLICT</div>
                  <div style={{ ...s.headerCell, ...col.type }}>TYPE</div>
                  <div style={{ ...s.headerCell, ...col.countries }}>COUNTRIES</div>
                  <div style={{ ...s.headerCell, ...col.attacks }}>ATTACK TYPES</div>
                  <div style={{ ...s.headerCell, ...col.fatalities }}>FATALITIES</div>
                  <div style={{ ...s.headerCell, ...col.displaced }}>DISPLACED</div>
                  <div style={{ ...s.headerCell, ...col.trend }}>TREND</div>
                  <div style={{ ...s.headerCell, ...col.intensity }}>INTENSITY</div>
                </div>
                {filtered.map(c => {
                  const sc = statusColors[c.status] || { bg: '#f1f3f5', fg: '#4a5568' }
                  const tr = trendMap[c.trend] || trendMap.unknown
                  const isSelected = selectedId === c.id
                  const isHovered = hoveredId === c.id
                  return (
                    <div key={c.id}
                      style={{
                        ...s.row, margin: '0 -16px', padding: '8px 16px',
                        background: isSelected ? '#fff5f5' : isHovered ? '#f7fafc' : 'transparent',
                        borderLeft: isSelected ? '3px solid #c53030' : '3px solid transparent',
                      }}
                      onClick={() => setSelectedId(c.id)}
                      onMouseEnter={() => setHoveredId(c.id)}
                      onMouseLeave={() => setHoveredId(null)}>
                      <div style={col.status}>
                        <span style={{ ...s.statusBadge, background: sc.bg, color: sc.fg }}>{typeLabel(c.status)}</span>
                      </div>
                      <div style={{ ...s.conflictName, ...col.name }}>{c.name}</div>
                      <div style={col.type}>
                        <span style={{ ...s.typeBadge, color: typeColors[c.type] || '#2b6cb0' }}>{typeLabel(c.type)}</span>
                      </div>
                      <div style={{ ...s.countriesCell, ...col.countries }}>
                        {(Array.isArray(c.countries) ? c.countries : [c.primary_country]).filter(Boolean).map(code => (
                          <span key={code} style={{ cursor: 'pointer', marginRight: '4px' }}
                            onClick={e => { e.stopPropagation(); navigate(`/country/${code}`) }}>{code}</span>
                        ))}
                      </div>
                      <div style={col.attacks}>
                        {renderAttackTypeBadges(c.attack_types)}
                      </div>
                      <div style={{ ...s.monoCell, ...col.fatalities, color: fatalityColor(c.fatalities || 0) }}>{fmtNum(c.fatalities)}</div>
                      <div style={{ ...s.monoCell, ...col.displaced, color: '#dd6b20' }}>{fmtNum(c.displaced)}</div>
                      <div style={{ ...col.trend, fontFamily: "'JetBrains Mono', monospace", fontSize: '14px', color: tr.color, textAlign: 'center' }}>{tr.arrow}</div>
                      <div style={{ ...s.monoCell, ...col.intensity, color: '#4a5568' }}>{intensityDisplay(c.intensity)}</div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* ── Row 4: Statistics + Timeline ── */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '16px', marginTop: '16px', marginBottom: '16px' }}>
              <div style={aCard}>
                <div style={aHead}>Conflicts by Type</div>
                {byType.length > 0 ? (
                  <>
                    <ResponsiveContainer width="100%" height={180}>
                      <PieChart>
                        <Pie data={byType} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={65} innerRadius={30} paddingAngle={2}>
                          {byType.map((entry, i) => <Cell key={i} fill={entry.fill || PIE_COLORS[i % PIE_COLORS.length]} />)}
                        </Pie>
                        <RTooltip contentStyle={{ fontSize: '10px' }} />
                      </PieChart>
                    </ResponsiveContainer>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '4px' }}>
                      {byType.map((entry, i) => (
                        <span key={i} style={{ display: 'flex', alignItems: 'center', gap: '3px', fontSize: '9px', color: '#4a5568' }}>
                          <span style={{ width: '7px', height: '7px', borderRadius: '2px', background: entry.fill || PIE_COLORS[i % PIE_COLORS.length] }} />
                          {entry.name} ({entry.value})
                        </span>
                      ))}
                    </div>
                  </>
                ) : <div style={{ height: 200, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#a0aec0', fontSize: '11px' }}>No data</div>}
              </div>

              <div style={aCard}>
                <div style={aHead}>Fatalities by Conflict</div>
                {fatalitiesData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={Math.min(fatalitiesData.length * 22 + 30, 250)}>
                    <BarChart data={fatalitiesData} layout="vertical" margin={{ left: 90, right: 10, top: 4, bottom: 4 }}>
                      <XAxis type="number" tick={{ fontSize: 9 }} tickFormatter={fmtNum} />
                      <YAxis type="category" dataKey="name" tick={{ fontSize: 9 }} width={90} />
                      <RTooltip contentStyle={{ fontSize: '10px' }} formatter={(v) => [fmtNum(v), 'Fatalities']} />
                      <Bar dataKey="fatalities" radius={[0, 2, 2, 0]}>
                        {fatalitiesData.map((entry, i) => <Cell key={i} fill={entry.fill} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : <div style={{ height: 200, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#a0aec0', fontSize: '11px' }}>No data</div>}
              </div>

              <div style={aCard}>
                <div style={aHead}>Status Breakdown</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {Object.entries(statusColors).map(([status, colors]) => {
                    const count = conflicts.filter(c => c.status === status).length
                    if (count === 0) return null
                    const pct = ((count / totalConflicts) * 100).toFixed(0)
                    return (
                      <div key={status}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10px', marginBottom: '3px' }}>
                          <span style={{ fontWeight: '600', color: colors.fg, textTransform: 'capitalize' }}>{typeLabel(status)}</span>
                          <span style={{ fontFamily: "'JetBrains Mono', monospace", color: '#718096' }}>{count} ({pct}%)</span>
                        </div>
                        <div style={{ height: '8px', background: '#f1f3f5', borderRadius: '4px', overflow: 'hidden' }}>
                          <div style={{ height: '100%', width: `${pct}%`, background: colors.fg, borderRadius: '4px', minWidth: count > 0 ? '4px' : 0 }} />
                        </div>
                      </div>
                    )
                  })}
                </div>
                <div style={{ marginTop: '16px' }}>
                  <div style={aHead}>Related Intelligence</div>
                  {news.slice(0, 8).map((item, i) => (
                    <div key={item.id || i} style={{ padding: '4px 0', borderBottom: '1px solid #f1f3f5' }}>
                      <div style={{ fontSize: '11px', color: '#1a202c', fontWeight: '600', lineHeight: '1.3', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.title || item.headline || item.name || 'Untitled'}</div>
                      <div style={{ display: 'flex', gap: '6px', fontSize: '9px', color: '#718096' }}>
                        {item.source && <span>{item.source}</span>}
                        {item.url && <a href={item.url} target="_blank" rel="noopener noreferrer" style={{ color: '#2c5282', textDecoration: 'none' }}>Read</a>}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
        {selected && renderSidebar()}
      </div>
    )
  }

  /* ---------- Sidebar (shared) ---------- */
  const renderSidebar = () => {
    if (!selected) return null
    const sc = statusColors[selected.status] || { bg: '#f1f3f5', fg: '#4a5568' }
    const tr = trendMap[selected.trend] || trendMap.unknown
    const iconDef = CONFLICT_ICONS[selected.type] || DEFAULT_ICON
    const tColor = typeColors[selected.type] || '#4a5568'

    return (
      <div style={s.sidebar}>
        <div style={s.sidebarHead}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <svg width="22" height="22" viewBox="-12 -12 24 24" style={{ flexShrink: 0 }}>
              <g transform="scale(0.75)">{iconDef.render(tColor)}</g>
            </svg>
            <span style={s.sidebarTitle}>{selected.name}</span>
          </div>
          <button style={s.closeBtn} onClick={() => { setSelectedId(null); setConflictEvents([]); setShowEventFeed(true) }}>{'×'}</button>
        </div>

        <div style={s.sideSection}>
          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
            <span style={{ ...s.statusBadge, background: sc.bg, color: sc.fg }}>{typeLabel(selected.status)}</span>
            {selected.type && <span style={{ ...s.typeBadge, color: typeColors[selected.type] || '#2b6cb0' }}>{typeLabel(selected.type)}</span>}
            <span style={{ fontSize: '11px', color: tr.color, fontWeight: '700' }}>{tr.arrow} {tr.label}</span>
          </div>
        </div>

        {selected.description && (
          <div style={s.sideSection}>
            <div style={s.sideLabel}>Description</div>
            <div style={{ ...s.sideVal, fontSize: '11px', lineHeight: '1.5' }}>
              {selected.description}
            </div>
          </div>
        )}

        <div style={s.sideSection}>
          <div style={s.sideLabel}>Intensity</div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '20px', fontWeight: '700', color: '#1a202c' }}>
              {intensityDisplay(selected.intensity)}
            </span>
            <span style={{ fontSize: '10px', color: '#4a5568' }}>/ 10</span>
          </div>
          <div style={s.riskBar}>
            <div style={{
              height: '100%',
              width: `${intensityPct(selected.intensity)}%`,
              background: (selected.intensity || 0) >= 0.7 ? '#c53030' : (selected.intensity || 0) >= 0.4 ? '#dd6b20' : '#d69e2e',
              borderRadius: '2px',
            }} />
          </div>
        </div>

        <div style={s.sideSection}>
          <div style={s.sideStat}>
            <span style={{ fontSize: '10px', color: '#718096' }}>Total Fatalities</span>
            <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '13px', fontWeight: '600', color: fatalityColor(selected.fatalities || 0) }}>{fmtNum(selected.fatalities)}</span>
          </div>
          <div style={s.sideStat}>
            <span style={{ fontSize: '10px', color: '#718096' }}>Civilian Casualties</span>
            <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '13px', fontWeight: '600', color: '#dd6b20' }}>{fmtNum(selected.civilians)}</span>
          </div>
          <div style={s.sideStat}>
            <span style={{ fontSize: '10px', color: '#718096' }}>Displaced Persons</span>
            <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '13px', fontWeight: '600', color: '#d69e2e' }}>{fmtNum(selected.displaced)}</span>
          </div>
          <div style={s.sideStat}>
            <span style={{ fontSize: '10px', color: '#718096' }}>Start Date</span>
            <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: '11px', color: '#4a5568' }}>{formatDate(selected.start_date)}</span>
          </div>
        </div>

        {/* Attack Types section */}
        {Array.isArray(selected.attack_types) && selected.attack_types.length > 0 && (
          <div style={s.sideSection}>
            <div style={s.sideLabel}>Attack Types</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
              {selected.attack_types.map(at => {
                const info = ATTACK_TYPE_ICONS[at] || { label: typeLabel(at), color: '#718096' }
                return (
                  <span key={at} style={{
                    display: 'inline-flex', alignItems: 'center', gap: '4px',
                    padding: '3px 8px', borderRadius: '3px', fontSize: '10px', fontWeight: '600',
                    background: `${info.color}10`, color: info.color, border: `1px solid ${info.color}25`,
                  }}>
                    {info.label}
                  </span>
                )
              })}
            </div>
          </div>
        )}

        <div style={s.sideSection}>
          <div style={s.sideLabel}>Countries Involved</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
            {(Array.isArray(selected.countries) ? selected.countries : selected.primary_country ? [selected.primary_country] : []).map(code => (
              <span key={code} style={{
                padding: '2px 8px', background: '#ebf8ff', color: '#2b6cb0',
                borderRadius: '2px', fontSize: '11px', fontFamily: "'JetBrains Mono', monospace",
                fontWeight: '600', cursor: 'pointer',
              }} onClick={e => { e.stopPropagation(); navigate(`/country/${code}`) }}>
                {code}
              </span>
            ))}
          </div>
        </div>

        {selected.belligerents && (
          <div style={s.sideSection}>
            <div style={s.sideLabel}>Belligerents</div>
            <div style={s.sideVal}>
              {Array.isArray(selected.belligerents)
                ? selected.belligerents.join(', ')
                : typeof selected.belligerents === 'object'
                  ? Object.entries(selected.belligerents).map(([side, members]) => (
                      <div key={side} style={{ marginBottom: '4px' }}>
                        <span style={{ color: '#4a5568', fontSize: '9px', textTransform: 'uppercase', letterSpacing: '1px' }}>{side}: </span>
                        <span>{Array.isArray(members)
                          ? members.map(m => typeof m === 'object' ? m.name || JSON.stringify(m) : String(m)).join(', ')
                          : String(members)}</span>
                      </div>
                    ))
                  : String(selected.belligerents)
              }
            </div>
          </div>
        )}

        <div style={s.sideSection}>
          <div style={s.sideLabel}>Related Intelligence</div>
          <button style={{
            background: '#ebf8ff', border: '1px solid #bee3f8', color: '#2b6cb0',
            fontSize: '10px', padding: '4px 10px', borderRadius: '3px', cursor: 'pointer',
            width: '100%', textAlign: 'center',
          }} onClick={() => navigate(`/explore?q=${encodeURIComponent(selected.name)}`)}>
            Search Articles {'→'}
          </button>
          {selected.primary_country && (
            <button style={{
              background: '#f0fff4', border: '1px solid #c6f6d5', color: '#276749',
              fontSize: '10px', padding: '4px 10px', borderRadius: '3px', cursor: 'pointer',
              width: '100%', textAlign: 'center', marginTop: '4px',
            }} onClick={() => navigate(`/country/${selected.primary_country}`)}>
              View Country Profile {'→'}
            </button>
          )}
        </div>
      </div>
    )
  }

  /* ---------- Render ---------- */
  return (
    <div style={s.page}>
      {/* top bar */}
      <div style={s.topBar}>
        <button style={s.backBtn} onClick={() => navigate('/')}>{'←'} DASHBOARD</button>
        <span style={{ color: '#1a202c' }}>|</span>
        <span style={s.title}>CONFLICT INTELLIGENCE</span>
        <span style={s.badge}>{totalConflicts}</span>
      </div>

      {/* stat bar */}
      <div style={s.statBar}>
        <div style={s.statItem}>
          <div style={s.statVal}>{totalConflicts}</div>
          <div style={s.statLbl}>Total Conflicts</div>
        </div>
        <div style={s.statItem}>
          <div style={{ ...s.statVal, color: '#e53e3e' }}>{fmtNum(totalFatalities)}</div>
          <div style={s.statLbl}>Total Fatalities</div>
        </div>
        <div style={s.statItem}>
          <div style={{ ...s.statVal, color: '#dd6b20' }}>{fmtNum(totalDisplaced)}</div>
          <div style={s.statLbl}>Displaced</div>
        </div>
        <div style={s.statItem}>
          <div style={{ ...s.statVal, color: '#c53030' }}>{activeCombatCount}</div>
          <div style={s.statLbl}>Active Combat</div>
        </div>
      </div>

      {/* tabs */}
      <div style={s.tabs}>
        {TABS.map(t => (
          <button
            key={t.key}
            style={{ ...s.tab, ...(activeTab === t.key ? s.tabActive : {}) }}
            onClick={() => setActiveTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* tab content */}
      {loading && <div style={{ padding: '40px', color: '#4a5568', textAlign: 'center' }}>Loading conflict data...</div>}
      {!loading && activeTab === 'map' && renderMapTab()}
      {!loading && activeTab === 'analysis' && renderAnalysisTab()}
    </div>
  )
}
