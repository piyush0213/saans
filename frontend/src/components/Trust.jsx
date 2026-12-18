import React from 'react'
import { MapContainer, TileLayer, CircleMarker, Tooltip, Circle } from 'react-leaflet'
import { band } from '../api.js'

const LVL = { high: ['High', '#2e9d5b'], medium: ['Medium', '#f2a33a'], low: ['Low', '#d8432f'] }

export default function Trust({ res }) {
  const c = res.confidence
  const [l, col] = LVL[c.level]
  const p = res.place
  return (
    <div className="panel trust">
      <div className="trust-h">
        <b>How sure are we?</b> <span className="pill" style={{ background: col }}>{l} confidence</span>
      </div>
      <p>{c.why}</p>
      <div className="trust-grid">
        <table>
          <thead><tr><th>Monitor</th><th>Distance</th><th>Now</th><th>Reported</th><th>Weight</th></tr></thead>
          <tbody>
            {res.near.map((s) => {
              const tot = res.near.reduce((a, b) => a + b.weight, 0)
              return (
                <tr key={s.id}>
                  <td>{s.name}</td><td>{s.km} km</td>
                  <td><span className="pill sm" style={{ background: band(s.now).colour }}>{Math.round(s.now)}</span></td>
                  <td className={s.age_h > 3 ? 'stale' : ''}>{s.age_h < 1 ? 'this hour' : `${s.age_h} h ago`}</td>
                  <td><div className="wbar"><i style={{ width: `${(100 * s.weight) / tot}%` }} /></div></td>
                </tr>
              )
            })}
            {!res.near.length && <tr><td colSpan="5">No monitor within 30 km. Regional estimate from: {res.regional?.map((r) => `${r.name} (${r.km} km)`).join(', ')}</td></tr>}
          </tbody>
        </table>
        <div className="mini">
          <MapContainer center={[p.lat, p.lon]} zoom={11} scrollWheelZoom={false} style={{ height: '100%' }}>
            <TileLayer url="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png" attribution="© OpenStreetMap © CARTO" />
            <Circle center={[p.lat, p.lon]} radius={350} pathOptions={{ color: '#2741b8', fillOpacity: 0.6 }} />
            {res.near.map((s) => <NearDot key={s.id} s={s} all={res} />)}
          </MapContainer>
        </div>
      </div>
      <small className="muted">Closer and fresher monitors count more. A reading that is hours old fades out and the weather model takes over.</small>
    </div>
  )
}
function NearDot({ s, all }) {
  // the near list has no coords; look them up from the series-less response via name match is not possible, so the API includes them
  if (s.lat === undefined) return null
  return <CircleMarker center={[s.lat, s.lon]} radius={9} pathOptions={{ color: '#fff', weight: 2, fillColor: band(s.now).colour, fillOpacity: 1 }}><Tooltip>{s.name}: {Math.round(s.now)}</Tooltip></CircleMarker>
}
