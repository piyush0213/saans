import React, { useEffect, useState } from 'react'
import { api } from './api.js'
import Planner from './components/Planner.jsx'
import Compare from './components/Compare.jsx'
import LiveMap from './components/LiveMap.jsx'
import Ask from './components/Ask.jsx'
import HowItWorks from './components/HowItWorks.jsx'

const TABS = [
  ['plan', 'Plan my outing'], ['compare', 'Compare places'], ['map', 'Live map'], ['ask', 'Ask Saans'], ['how', 'How it works'],
].filter(([k]) => k !== 'ask' || window.SAANS?.agent) // the agent needs Bedrock access; no URL, no tab

export default function App() {
  const [tab, setTab] = useState(() => { const h = location.hash.slice(1); return TABS.some(([k]) => k === h) ? h : 'plan' })
  const [stations, setStations] = useState(null)
  const [place, setPlace] = useState(null)
  useEffect(() => { api.stations().then(setStations).catch(() => setStations({ error: true })) }, [])
  useEffect(() => { history.replaceState(null, '', `#${tab}`) }, [tab])
  const fresh = stations?.stations?.filter((s) => s.age_h <= 2).length
  return (
    <div className="app">
      <header className="top">
        <div className="brand" onClick={() => setTab('plan')}>
          <span className="logo">साँस</span>
          <div>
            <b>Saans</b>
            <small>The cleanest hours to breathe this winter</small>
          </div>
        </div>
        <nav>
          {TABS.map(([k, l]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}
        </nav>
        <div className="live">
          {stations?.stations ? <><i className="dot" /> {stations.stations.length} monitors · {fresh} reported in the last 2 h · {stations.generated.slice(11, 16)} IST</> : stations?.error ? 'Live data unavailable' : 'Loading live data…'}
        </div>
      </header>
      <main>
        {tab === 'plan' && <Planner stations={stations} place={place} setPlace={setPlace} />}
        {tab === 'compare' && <Compare />}
        {tab === 'map' && <LiveMap stations={stations} onPick={(p) => { setPlace(p); setTab('plan') }} />}
        {tab === 'ask' && <Ask place={place} />}
        {tab === 'how' && <HowItWorks />}
      </main>
      <footer>
        Live readings: CPCB &amp; state pollution boards via <a href="https://openaq.org" target="_blank">OpenAQ</a>.
        Forecast inputs: Copernicus CAMS &amp; weather via <a href="https://open-meteo.com" target="_blank">Open-Meteo</a>.
        Model trained on the OpenAQ archive on the AWS Open Data Registry. Runs on AWS Lambda, API Gateway, S3, DynamoDB, EventBridge, SNS, Location Service and Amplify Hosting.
        <br />Saans is a planning aid, not medical advice.
      </footer>
    </div>
  )
}
