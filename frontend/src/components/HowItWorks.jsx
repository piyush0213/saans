import React, { useEffect, useState } from 'react'
import { api } from '../api.js'

const NAMES = { saans: 'Saans ML', cams: 'Copernicus CAMS (raw)', persistence: '“Same as now”', same_hour_yesterday: 'Same hour yesterday' }
const COL = { saans: '#2741b8', cams: '#9aa5b8', persistence: '#c9ced8', same_hour_yesterday: '#dfe3ea' }

function Bars({ rows, keys }) {
  const max = Math.max(...rows.flatMap((r) => keys.map((k) => r[k])))
  return (
    <div className="bars">
      {rows.map((r) => (
        <div key={r.horizon || r.h} className="bgroup">
          <div className="blabel">{r.horizon || `${r.h} h ahead`}</div>
          {keys.map((k) => (
            <div key={k} className="bline"><i style={{ width: `${(100 * r[k]) / max}%`, background: COL[k] }} /><span>{r[k]}</span></div>
          ))}
        </div>
      ))}
      <div className="blegend">{keys.map((k) => <span key={k}><i style={{ background: COL[k] }} />{NAMES[k]}</span>)}</div>
    </div>
  )
}

export default function HowItWorks() {
  const [card, setCard] = useState(null)
  const [board, setBoard] = useState(null)
  useEffect(() => { api.model().then(setCard); api.scoreboard().then(setBoard).catch(() => {}) }, [])
  const live = board?.summary && Object.entries(board.summary).map(([h, v]) => ({ h, ...v }))
  return (
    <div className="how">
      <section className="panel">
        <h1>How Saans works</h1>
        <ol className="flow">
          <li><b>Every hour</b> Amazon EventBridge wakes a Lambda that pulls the latest PM2.5 reading from every CPCB and state-board monitor in India (via OpenAQ) and keeps 48 hours of history per monitor.</li>
          <li><b>Every 3 hours</b> it refreshes the Copernicus CAMS smog forecast and the weather that drives winter smog: boundary-layer height (the “lid”), wind, humidity, fog.</li>
          <li><b>A LightGBM model</b> trained on last winter's real readings corrects CAMS at each monitor, 72 hours ahead, as three quantiles (p10, p50, p90), so every forecast carries its own uncertainty. It also knows how old a monitor's last reading is, and leans on the weather model when a station goes quiet.</li>
          <li><b>For your place</b>, nearby monitors are blended by distance and freshness, and Saans says how sure it is.</li>
          <li><b>For your person and activity</b> (an elder's walk, kids' play, a run), it finds the window with the least PM2.5 breathed and the best chance of staying under their limit.</li>
          <li><b>Alerts</b> go out at 8 PM through Amazon SNS with tomorrow's best window.{window.SAANS?.agent && <> <b>Ask Saans</b> is a Strands agent on Amazon Bedrock (Nova) that calls these same tools.</>}</li>
        </ol>
        <img className="arch" src="/architecture.svg" alt="Architecture" />
      </section>
      {card && (
        <section className="panel">
          <h2>Tested on this winter, which the model never saw</h2>
          <p className="muted">Trained on {card.trained_on} from {card.stations} monitors ({card.train_rows.toLocaleString()} samples). Tested on {card.tested_on} ({card.test_rows.toLocaleString()} forecasts). Mean absolute error in µg/m³, lower is better.</p>
          <div className="kpis">
            <div><b>{card.improvement_vs_cams_pct}%</b><span>lower error than the raw Copernicus forecast</span></div>
            <div><b>{Math.round(card.p10_p90_coverage * 100)}%</b><span>of real readings fell inside the 80% range</span></div>
            <div><b>{card.window_regret.saans.within_10ug_of_best_pct}%</b><span>of days the chosen 2-hour window was within 10 µg/m³ of the true best (vs {card.window_regret.habit_7am.within_10ug_of_best_pct}% for a fixed 7 AM walk)</span></div>
            <div><b>{Math.round(card.aqi_band_accuracy.saans * 100)}%</b><span>right AQI band (raw CAMS: {Math.round(card.aqi_band_accuracy.cams * 100)}%)</span></div>
          </div>
          <Bars rows={card.mae_by_horizon} keys={['saans', 'cams', 'persistence', 'same_hour_yesterday']} />
          <h3>What the model looks at most</h3>
          <div className="imp">{card.feature_importance.slice(0, 8).map((f) => <div key={f.feature}><span>{f.feature}</span><i style={{ width: `${f.gain * 300}%` }} /></div>)}</div>
        </section>
      )}
      <section className="panel">
        <h2>Live scoreboard</h2>
        <p className="muted">Every hour Saans logs its forecasts, and grades them when the real readings arrive. These numbers update by themselves.</p>
        {live?.length ? <Bars rows={live} keys={['saans', 'cams', 'persistence']} /> : <p>Collecting: the first grades appear an hour after launch.</p>}
        {board?.updated && <small className="muted">Updated {board.updated.replace('T', ' ').slice(0, 16)} IST · {live?.reduce((a, b) => a + b.n, 0).toLocaleString()} graded forecasts</small>}
      </section>
    </div>
  )
}
