import React, { useState } from 'react'
import { api, ACTIVITIES, PROFILES, fmtHour } from '../api.js'
import PlaceSearch from './PlaceSearch.jsx'

const LVL = { high: '#2e9d5b', medium: '#f2a33a', low: '#d8432f' }

export default function Compare() {
  const [places, setPlaces] = useState([null, null, null])
  const [activity, setActivity] = useState('sport')
  const [profile, setProfile] = useState('adult')
  const [day, setDay] = useState(1)
  const [duration, setDuration] = useState(2)
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const chosen = places.filter(Boolean)
  const run = () => { setBusy(true); api.compare(chosen, { activity, profile, duration, day }).then(setRes).finally(() => setBusy(false)) }
  return (
    <div className="compare">
      <section className="panel">
        <h1>Which ground, and when?</h1>
        <p className="muted">For the captain choosing a practice ground, the school picking a sports-day venue, or a family deciding which park.
          Saans ranks each place by its cleanest window, and tells you how far it can trust each one: a ground with a monitor next door beats a guess from a station 20 km away.</p>
        <div className="cmp-inputs">
          {places.map((p, i) => (
            <div key={i}>
              <small>Place {i + 1}</small>
              <PlaceSearch value={p} onPick={(v) => setPlaces(places.map((x, j) => (j === i ? v : x)))} placeholder="Ground, park, school…" />
            </div>
          ))}
        </div>
        <div className="row2">
          <label>Activity<select value={activity} onChange={(e) => setActivity(e.target.value)}>{ACTIVITIES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label>Who<select value={profile} onChange={(e) => setProfile(e.target.value)}>{PROFILES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label>Day<select value={day} onChange={(e) => setDay(+e.target.value)}><option value={0}>Today</option><option value={1}>Tomorrow</option><option value={2}>Day after</option></select></label>
          <label>Hours<select value={duration} onChange={(e) => setDuration(+e.target.value)}>{[1, 2, 3].map((h) => <option key={h}>{h}</option>)}</select></label>
        </div>
        <button className="primary" disabled={chosen.length < 2 || busy} onClick={run}>{busy ? 'Comparing…' : `Compare ${chosen.length} places`}</button>
      </section>
      {res && (
        <section className="panel">
          {res.ranking.map((r, i) => (
            <div key={i} className={'rank' + (i === 0 ? ' win' : '')}>
              <div className="pos">{i + 1}</div>
              <div className="grow">
                <b>{r.place.name}</b>
                <div className="muted">{r.confidence.why}</div>
              </div>
              <div className="when">{fmtHour(r.best.start)} – {fmtHour(r.best.end)}</div>
              <span className="pill" style={{ background: r.best.band.colour }}>PM2.5 ≈ {r.best.pm25}</span>
              <span className="pill" style={{ background: LVL[r.confidence.level] }}>{r.confidence.level} confidence</span>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
