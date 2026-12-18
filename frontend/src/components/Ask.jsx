import React, { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'

const EXAMPLES = [
  'My dad has COPD and walks in Lodhi Garden at 6 AM. Is there a better time tomorrow?',
  'Kal Noida Sector 62 mein bachon ko park kab le jaun?',
  'We have cricket practice in Gurugram this weekend: Tau Devi Lal Stadium or Sector 56 ground?',
  'Which Indian cities have the cleanest air right now?',
]
const TOOL = { find_place: '📍 found the place', plan_outing: '📈 read the forecast', compare_places: '⚖️ compared places', city_air_now: '🗺️ checked cities' }

function Md({ text }) {
  const html = text
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
    .replace(/^#+\s*(.*)$/gm, '<b>$1</b>')
    .replace(/^\s*[-*]\s+(.*)$/gm, '<li>$1</li>')
    .replace(/\n/g, '<br/>')
  return <div dangerouslySetInnerHTML={{ __html: html }} />
}

export default function Ask({ place }) {
  const [msgs, setMsgs] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef()
  useEffect(() => end.current?.scrollIntoView({ behavior: 'smooth' }), [msgs, busy])
  const send = async (m) => {
    const message = (m ?? text).trim()
    if (!message || busy) return
    const history = msgs.filter((x) => !x.error).map((x) => ({ role: x.role, text: x.text }))
    setMsgs((v) => [...v, { role: 'user', text: message }]); setText(''); setBusy(true)
    try {
      const r = await api.ask({ message, history, ...(place ? { lat: place.lat, lon: place.lon, place: place.name } : {}) })
      setMsgs((v) => [...v, { role: 'assistant', text: r.reply, tools: r.tools }])
    } catch (e) {
      setMsgs((v) => [...v, { role: 'assistant', text: `Sorry, that failed: ${e.message}`, error: true }])
    } finally { setBusy(false) }
  }
  return (
    <div className="panel ask">
      <div className="ask-h"><b>Ask Saans</b> <small>An agent on Amazon Bedrock (Nova), built with Strands Agents. It answers only from live monitor data and the forecast. Hindi, Hinglish or English.</small></div>
      <div className="msgs">
        {!msgs.length && <div className="examples">{EXAMPLES.map((e) => <button key={e} onClick={() => send(e)}>{e}</button>)}</div>}
        {msgs.map((m, i) => (
          <div key={i} className={'msg ' + m.role}>
            {m.tools?.length > 0 && <div className="tools">{m.tools.map((t, j) => <span key={j} title={JSON.stringify(t.input)}>{TOOL[t.tool] || t.tool}</span>)}</div>}
            <Md text={m.text} />
          </div>
        ))}
        {busy && <div className="msg assistant muted">Checking the monitors…</div>}
        <div ref={end} />
      </div>
      <div className="search">
        <input value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send()} placeholder="When should my mother walk tomorrow in Dwarka?" />
        <button onClick={() => send()} disabled={busy}>Ask</button>
      </div>
    </div>
  )
}
