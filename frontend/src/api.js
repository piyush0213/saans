const cfg = window.SAANS || { api: '/api', agent: '/agent' }
export const mapStyle = cfg.mapKey && `https://maps.geo.${cfg.region || 'ap-south-1'}.amazonaws.com/v2/styles/Monochrome/descriptor?key=${cfg.mapKey}&color-scheme=Light&political-view=IND`
async function j(url, opts) {
  const r = await fetch(url, opts)
  const b = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(b.error || `HTTP ${r.status}`)
  return b
}
const qs = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== '')).toString()
export const api = {
  stations: () => j(`${cfg.api}/stations`),
  plan: (p) => j(`${cfg.api}/plan?${qs(p)}`),
  compare: (places, o) => j(`${cfg.api}/compare?${qs({ ...o, places: places.map((p) => `${p.name}|${p.lat}|${p.lon}`).join(';') })}`),
  geocode: (q) => j(`${cfg.api}/geocode?${qs({ q })}`),
  cities: () => j(`${cfg.api}/cities`),
  scoreboard: () => j(`${cfg.api}/scoreboard`),
  model: () => j(`${cfg.api}/model`),
  subscribe: (b) => j(`${cfg.api}/alerts`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }),
  ask: (b) => j(cfg.agent, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }),
}
export const BANDS = [
  [30, 'Good', '#2e9d5b'], [60, 'Satisfactory', '#9bc53d'], [90, 'Moderate', '#f2c230'],
  [120, 'Poor', '#f08a24'], [250, 'Very poor', '#d8432f'], [1e9, 'Severe', '#7e1f3a'],
]
export const band = (v) => { const b = BANDS.find(([hi]) => v <= hi); return { label: b[1], colour: b[2] } }
export const PROFILES = [
  ['adult', 'Me (healthy adult)', '🙂'], ['elderly', 'Elder (60+)', '👵'], ['child', 'Kids', '🧒'],
  ['sensitive', 'Asthma / COPD / heart', '🫁'], ['pregnant', 'Pregnant', '🤰'],
]
export const ACTIVITIES = [
  ['walk', 'Walk', '🚶'], ['run', 'Run / cycle', '🏃'], ['sport', 'Cricket / sports', '🏏'],
  ['kids_play', 'Kids play', '🛝'], ['ventilate', 'Air the house', '🪟'], ['commute', 'Two-wheeler', '🛵'],
]
export const fmtHour = (iso) => { const h = +iso.slice(11, 13); return `${((h + 11) % 12) + 1} ${h < 12 ? 'AM' : 'PM'}` }
export const dayName = (d, i) => i === 0 ? 'Today' : i === 1 ? 'Tomorrow' : new Date(d + 'T00:00').toLocaleDateString('en-IN', { weekday: 'long' })
