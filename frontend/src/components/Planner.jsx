import React, { useEffect, useState } from 'react'
import { api, ACTIVITIES, PROFILES, fmtHour, band } from '../api.js'
import PlaceSearch from './PlaceSearch.jsx'
import Chart from './Chart.jsx'
import Trust from './Trust.jsx'
import Alerts from './Alerts.jsx'

const today = () => new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 10)
const label = (d) => {
  const t = today(), tm = new Date(Date.parse(t) + 864e5).toISOString().slice(0, 10)
  return d === t ? 'Today' : d === tm ? 'Tomorrow' : new Date(d + 'T00:00').toLocaleDateString('en-IN', { weekday: 'long' })
}
const Chips = ({ items, value, onChange }) => (
  <div className="chips">
    {items.map(([k, l, e]) => <button key={k} className={value === k ? 'chip on' : 'chip'} onClick={() => onChange(k)}>{e} {l}</button>)}
  </div>
)

export default function Planner({ stations, place, setPlace }) {
  const [profile, setProfile] = useState('elderly')
  const [activity, setActivity] = useState('walk')
  const [duration, setDuration] = useState(1)
  const [usual, setUsual] = useState(6)
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const [day, setDay] = useState(0)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!place) return
    setLoading(true); setErr(null)
    api.plan({ lat: place.lat, lon: place.lon, name: place.name, activity, profile, duration, usual: usual === '' ? undefined : usual })
      .then((r) => { setRes(r); setDay(r.plan.days.length > 1 && r.plan.days[0].hourly.length < 6 ? 1 : 0) }).catch((e) => setErr(e.message)).finally(() => setLoading(false))
  }, [place, profile, activity, duration, usual])

  const d = res?.plan?.days?.[day]
  const limit = res?.plan?.profile?.limit
  return (
    <div className="planner">
      <section className="panel form">
        <h2>Where?</h2>
        <PlaceSearch value={place} onPick={setPlace} autoLocate />
        {!place && (
          <div className="quick">
            Try: {[['Anand Vihar, Delhi', 28.647, 77.316], ['Lodhi Road, Delhi', 28.5918, 77.2273], ['Noida Sector 62', 28.6245, 77.3575], ['Bandra, Mumbai', 19.0596, 72.8295], ['Patna', 25.5941, 85.1376]].map(([n, a, o]) =>
              <button key={n} className="link" onClick={() => setPlace({ name: n, lat: a, lon: o })}>{n}</button>)}
          </div>
        )}
        <h2>Who's going out?</h2>
        <Chips items={PROFILES} value={profile} onChange={setProfile} />
        <h2>To do what?</h2>
        <Chips items={ACTIVITIES} value={activity} onChange={setActivity} />
        <div className="row2">
          <label>For how long?
            <select value={duration} onChange={(e) => setDuration(+e.target.value)}>
              {[1, 2, 3].map((h) => <option key={h} value={h}>{h} hour{h > 1 ? 's' : ''}</option>)}
            </select>
          </label>
          <label>Usually at
            <select value={usual} onChange={(e) => setUsual(e.target.value === '' ? '' : +e.target.value)}>
              <option value="">No usual time</option>
              {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{fmtHour(`0000-00-00T${String(h).padStart(2, '0')}`)}</option>)}
            </select>
          </label>
        </div>
        {res && <Alerts place={place} activity={activity} profile={profile} duration={duration} />}
      </section>

      <section className="result">
        {!place && <Hero stations={stations} />}
        {loading && <div className="panel muted">Reading monitors near {place?.name}…</div>}
        {err && <div className="panel error">{err}</div>}
        {res && !loading && d && (
          <>
            <div className="days">
              {res.plan.days.map((x, i) => <button key={x.date} className={i === day ? 'on' : ''} onClick={() => setDay(i)}>{label(x.date)}</button>)}
            </div>
            <div className="best panel" style={{ '--c': d.best.band.colour }}>
              <div className="eyebrow">Cleanest {duration > 1 ? `${duration}-hour ` : ''}window · {label(d.date)} · {place.name}</div>
              <div className="big">{fmtHour(d.best.start)} – {fmtHour(d.best.end)}</div>
              <div className="stats">
                <span className="pill" style={{ background: d.best.band.colour }}>PM2.5 ≈ {d.best.pm25} · {d.best.band.label}</span>
                <span><b>{Math.round(d.best.chance_ok * 100)}%</b> chance it stays under {limit} µg/m³ (the limit for {res.plan.profile.name.toLowerCase()})</span>
                {d.saved_pct > 0 && <span className="save">🫁 <b>{d.saved_pct}% less</b> PM2.5 breathed than going at {fmtHour(d.usual.start)} (≈ {d.usual.pm25} µg/m³)</span>}
                {d.best.fog && <span>🌫️ Fog likely, visibility under 1 km</span>}
                {d.best.temp_c !== undefined && d.best.temp_c < 10 && <span>🥶 Feels like {d.best.temp_c}°C, wrap up</span>}
              </div>
              <div className="alts">
                {d.also_ok.length > 0 && <>Also fine: {d.also_ok.map((a) => <b key={a.start}>{fmtHour(a.start)} ({a.pm25})</b>)}</>}
                <span className="avoid">Avoid {fmtHour(d.avoid.start)} – {fmtHour(d.avoid.end)}: ≈ {d.avoid.pm25} µg/m³, {d.avoid.band.label.toLowerCase()} ({(d.avoid.pm25 / Math.max(d.best.pm25, 1)).toFixed(1)}× worse)</span>
              </div>
            </div>
            <Chart series={res.series} day={d.date} limit={limit} best={d.best} avoid={d.avoid} />
            <Trust res={res} />
          </>
        )}
      </section>
    </div>
  )
}

function Hero({ stations }) {
  const [cities, setCities] = useState(null)
  useEffect(() => { api.cities().then(setCities).catch(() => {}) }, [])
  return (
    <div className="panel hero">
      <h1>Winter smog isn't the same all day.<br /><span>Saans finds the hours when it lets up.</span></h1>
      <p>Every winter, the air over North India gets trapped under a cold lid. Early morning, when grandparents walk and kids head to school,
        is often the dirtiest hour. Saans reads {stations?.stations?.length || '570+'} live air monitors (mostly government) every hour, forecasts the next
        72 hours with a machine-learning model, and tells you the cleanest window for the people you care about.</p>
      {cities && (
        <div className="cities">
          <div><h3>Most polluted right now</h3>{cities.worst.slice(0, 6).map((c) => <Row key={c.city} c={c} />)}</div>
          <div><h3>Cleanest right now</h3>{cities.cleanest.slice(0, 6).map((c) => <Row key={c.city} c={c} />)}</div>
        </div>
      )}
    </div>
  )
}
const Row = ({ c }) => (
  <div className="crow"><span>{c.city}</span><span className="pill" style={{ background: band(c.pm25).colour }}>{c.pm25}</span><small>{c.monitors} monitor{c.monitors > 1 ? 's' : ''}</small></div>
)
