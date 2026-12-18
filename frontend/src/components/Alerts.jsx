import React, { useState } from 'react'
import { api } from '../api.js'

export default function Alerts({ place, activity, profile, duration }) {
  const [email, setEmail] = useState('')
  const [state, setState] = useState(null)
  const go = async () => {
    setState({ busy: true })
    try {
      const r = await api.subscribe({ email, lat: place.lat, lon: place.lon, place: place.name, activity, profile, duration })
      setState({ ok: r.message })
    } catch (e) { setState({ err: e.message }) }
  }
  return (
    <div className="alerts">
      <h2>🔔 Every evening at 8 PM</h2>
      <p>Get tomorrow's cleanest window for {place.name} by email.</p>
      {state?.ok ? <div className="ok">{state.ok}</div> : (
        <div className="search">
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
          <button onClick={go} disabled={state?.busy || !email}>{state?.busy ? '…' : 'Subscribe'}</button>
        </div>
      )}
      {state?.err && <div className="error">{state.err}</div>}
    </div>
  )
}
