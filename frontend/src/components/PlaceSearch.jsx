import React, { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'

export default function PlaceSearch({ value, onPick, placeholder = 'Search a neighbourhood, park or ground…', autoLocate }) {
  const [q, setQ] = useState(value?.name || '')
  const [res, setRes] = useState([])
  const [busy, setBusy] = useState(false)
  const t = useRef()
  useEffect(() => { setQ(value?.name || '') }, [value?.name])
  useEffect(() => {
    clearTimeout(t.current)
    if (q.length < 3 || q === value?.name) { setRes([]); return }
    t.current = setTimeout(() => api.geocode(q).then((r) => setRes(r.results || [])).catch(() => setRes([])), 300)
  }, [q])
  const locate = () => {
    setBusy(true)
    navigator.geolocation.getCurrentPosition(
      (p) => { setBusy(false); onPick({ name: 'My location', lat: +p.coords.latitude.toFixed(4), lon: +p.coords.longitude.toFixed(4) }) },
      () => setBusy(false), { timeout: 8000 })
  }
  return (
    <div className="search">
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={placeholder} />
      {autoLocate && <button className="ghost" onClick={locate} title="Use my location">{busy ? '…' : '📍'}</button>}
      {res.length > 0 && (
        <ul className="drop">
          {res.map((r, i) => (
            <li key={i} onClick={() => { onPick({ name: r.name, lat: r.lat, lon: r.lon }); setQ(r.name); setRes([]) }}>
              <b>{r.name}</b> <small>{r.admin}</small>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
