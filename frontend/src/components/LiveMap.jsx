import React from 'react'
import { MapContainer, TileLayer, CircleMarker, Popup } from 'react-leaflet'
import { band, BANDS } from '../api.js'

export default function LiveMap({ stations, onPick }) {
  if (!stations?.stations) return <div className="panel muted">Loading monitors…</div>
  return (
    <div className="panel mapwrap">
      <div className="map-h">
        <b>{stations.stations.length} monitors, live</b>
        <span className="legend">{BANDS.map(([hi, l, c]) => <span key={l}><i style={{ background: c }} />{l}</span>)}<span><i className="hollow" />older than 3 h</span></span>
      </div>
      <MapContainer center={[23.5, 80]} zoom={5} style={{ height: '70vh', borderRadius: 12 }}>
        <TileLayer url="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png" attribution="© OpenStreetMap © CARTO" />
        {stations.stations.map((s) => (
          <CircleMarker key={s.id} center={[s.lat, s.lon]} radius={6}
            pathOptions={{ color: s.age_h > 3 ? '#555' : '#fff', weight: s.age_h > 3 ? 2 : 1, fillColor: band(s.now).colour, fillOpacity: s.age_h > 3 ? 0.35 : 0.95 }}>
            <Popup>
              <b>{s.name}</b><br />{s.operator}<br />
              PM2.5 <b>{Math.round(s.now)}</b> µg/m³ ({band(s.now).label})<br />
              reported {s.age_h < 1 ? 'this hour' : `${s.age_h} h ago`}<br />
              next 6 h: {s.next6.join(', ')}<br />
              <button className="link" onClick={() => onPick({ name: s.name, lat: s.lat, lon: s.lon })}>Plan an outing here →</button>
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  )
}
