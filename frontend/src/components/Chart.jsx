import React, { useState } from 'react'
import { band, BANDS, fmtHour } from '../api.js'

export default function Chart({ series, day, limit, best, avoid }) {
  const pts = series.filter((s) => s.t.slice(0, 10) === day)
  const [hover, setHover] = useState(null)
  if (!pts.length) return null
  const W = 760, H = 240, P = { l: 38, r: 10, t: 14, b: 28 }
  const max = Math.max(limit * 1.3, ...pts.map((p) => p.p90)) * 1.05
  const x = (i) => P.l + (i + 0.5) * ((W - P.l - P.r) / pts.length)
  const y = (v) => H - P.b - (v / max) * (H - P.t - P.b)
  const bw = (W - P.l - P.r) / pts.length
  const area = pts.map((p, i) => `${x(i)},${y(p.p90)}`).join(' ') + ' ' + pts.map((p, i) => `${x(i)},${y(p.p10)}`).reverse().join(' ')
  const idx = (iso) => pts.findIndex((p) => p.t === iso.slice(0, 16))
  const bi = idx(best.start), ai = idx(avoid.start)
  const span = (i0, iso1) => { const i1 = pts.findIndex((p) => p.t === iso1.slice(0, 16)); return (i1 < 0 ? pts.length : i1) - i0 }
  return (
    <div className="panel chart">
      <div className="chart-h">
        <b>Hour by hour</b>
        <span className="legend"><i className="lg-line" /> forecast <i className="lg-band" /> likely range (80%) <i className="lg-limit" /> your limit</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} onMouseLeave={() => setHover(null)}>
        {BANDS.slice(0, 5).map(([hi], i) => {
          const lo = i ? BANDS[i - 1][0] : 0
          if (lo > max) return null
          return <rect key={i} x={P.l} width={W - P.l - P.r} y={y(Math.min(hi, max))} height={y(lo) - y(Math.min(hi, max))} fill={BANDS[i][2]} opacity="0.07" />
        })}
        {bi >= 0 && <rect x={x(bi) - bw / 2} width={bw * span(bi, best.end)} y={P.t} height={H - P.t - P.b} fill="#2e9d5b" opacity="0.14" rx="4" />}
        {ai >= 0 && <rect x={x(ai) - bw / 2} width={bw * span(ai, avoid.end)} y={P.t} height={H - P.t - P.b} fill="#d8432f" opacity="0.10" rx="4" />}
        <polygon points={area} fill="#5b7cfa" opacity="0.18" />
        <polyline points={pts.map((p, i) => `${x(i)},${y(p.p50)}`).join(' ')} fill="none" stroke="#2741b8" strokeWidth="2.5" />
        {pts.map((p, i) => <circle key={i} cx={x(i)} cy={y(p.p50)} r={hover === i ? 5 : 2.5} fill={band(p.p50).colour} />)}
        <line x1={P.l} x2={W - P.r} y1={y(limit)} y2={y(limit)} stroke="#111" strokeDasharray="5 4" />
        <text x={W - P.r - 4} y={y(limit) - 5} textAnchor="end" className="ax">limit {limit}</text>
        {[0, Math.round(max / 2), Math.round(max)].map((v) => <text key={v} x={P.l - 6} y={y(v) + 4} textAnchor="end" className="ax">{v}</text>)}
        {pts.map((p, i) => (i % 3 === 0) && <text key={i} x={x(i)} y={H - 8} textAnchor="middle" className="ax">{fmtHour(p.t)}</text>)}
        {pts.map((p, i) => p.fog && <text key={'f' + i} x={x(i)} y={P.t + 10} textAnchor="middle" fontSize="11">🌫</text>)}
        {pts.map((p, i) => <rect key={'h' + i} x={x(i) - bw / 2} width={bw} y={P.t} height={H - P.t - P.b} fill="transparent" onMouseEnter={() => setHover(i)} />)}
      </svg>
      <div className="tip">
        {hover !== null ? (() => { const p = pts[hover]; return <>{fmtHour(p.t)}: <b>{p.p50} µg/m³</b> ({band(p.p50).label}), likely {p.p10}–{p.p90} · feels {p.temp}°C{p.fog ? ' · fog' : ''}</> })()
          : <>Green = your best window, red = the worst. Hover for details.</>}
      </div>
    </div>
  )
}
