// Bottom timeline: price ribbon, battery state of charge and charge/discharge marks on one axis.
// Scrubbing selects an immutable interval of the current run; it never re-solves.
import { useEffect, useMemo, useRef } from 'react'
import type { Interval } from '../api'
import { C } from '../palette'
import { fmtTime } from '../format'

type Props = {
  intervals: Interval[]
  capacity: number
  index: number
  onIndex: (i: number) => void
  playing: boolean
  onPlaying: (p: boolean) => void
  reducedMotion: boolean
}

export default function Timeline({ intervals, capacity, index, onIndex, playing, onPlaying, reducedMotion }: Props) {
  const n = intervals.length
  const W = 1000
  const H = 92
  const buys = intervals.map((x) => x.buy_eur_kwh * 100)
  const lo = Math.min(0, ...buys)
  const hi = Math.max(...buys, 1)
  const y = (v: number) => H - 22 - ((v - lo) / (hi - lo)) * (H - 34)
  const bw = W / n
  const soc = useMemo(() => {
    if (!capacity) return ''
    return intervals
      .map((x, i) => `${i ? 'L' : 'M'}${(i + 0.5) * bw},${H - 22 - (x.soc_end_kwh / capacity) * (H - 34)}`)
      .join(' ')
  }, [intervals, capacity, bw])
  const timer = useRef<number | null>(null)
  useEffect(() => {
    if (!playing) return
    timer.current = window.setInterval(() => onIndex(-1), reducedMotion ? 900 : 260)
    return () => { if (timer.current) window.clearInterval(timer.current) }
  }, [playing, onIndex, reducedMotion])

  const cur = intervals[index]
  const hourTicks = intervals.filter((x) => fmtTime(x.start_utc).endsWith(':00') && Number(fmtTime(x.start_utc).slice(0, 2)) % 3 === 0)

  return (
    <section className="timeline panel" aria-label="Timeline">
      <div className="timeline-head">
        <button className="btn icon" onClick={() => onPlaying(!playing)} aria-label={playing ? 'Pause' : 'Play'}>
          {playing ? '❚❚' : '▶'}
        </button>
        <div className="timeline-now">
          <span className="big">{fmtTime(cur.start_utc)}</span>
          <span>{(cur.buy_eur_kwh * 100).toFixed(2)} c/kWh all-in</span>
          <span className="muted">spot {cur.price_eur_mwh.toFixed(2)} €/MWh</span>
        </div>
        <ul className="legend" aria-hidden="true">
          <li><i style={{ background: C.ivory }} />Price</li>
          {capacity > 0 && <li><i className="line" style={{ background: C.turquoise }} />Battery charge</li>}
          <li><i style={{ background: C.turquoise }} />Charging</li>
          <li><i className="hollow" style={{ borderColor: C.amber }} />Discharging</li>
        </ul>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="ribbon" aria-hidden="true"
        onPointerDown={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect()
          onIndex(Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * n))))
        }}>
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="#4C5D70" strokeWidth={1} />
        {intervals.map((_, i) => (
          <rect key={i} x={i * bw + 0.5} width={Math.max(0.5, bw - 1)} y={Math.min(y(buys[i]), y(0))}
            height={Math.abs(y(buys[i]) - y(0)) || 1} fill={i === index ? C.ivory : buys[i] < 0 ? C.lilac : '#8A97A6'}
            opacity={i === index ? 1 : 0.75} />
        ))}
        {intervals.map((x, i) =>
          x.charge_kw > 0.01 ? <rect key={`c${i}`} x={i * bw} width={bw} y={H - 16} height={6} fill={C.turquoise} /> :
          x.discharge_kw > 0.01 ? <rect key={`d${i}`} x={i * bw + 0.75} width={bw - 1.5} y={H - 15.25} height={4.5} fill="none" stroke={C.amber} strokeWidth={1.5} /> : null,
        )}
        {soc && <path d={soc} fill="none" stroke={C.turquoise} strokeWidth={2} vectorEffect="non-scaling-stroke" />}
        <rect x={index * bw} width={bw} y={0} height={H} fill="none" stroke={C.ivory} strokeWidth={1} vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="ticks" aria-hidden="true">
        {hourTicks.map((x) => (
          <span key={x.index} style={{ left: `${((x.index + 0.5) / n) * 100}%` }}>{fmtTime(x.start_utc)}</span>
        ))}
      </div>
      <input type="range" className="scrubber" min={0} max={n - 1} value={index} onChange={(e) => onIndex(Number(e.target.value))}
        aria-label="Interval" aria-valuetext={`${fmtTime(cur.start_utc)}, ${(cur.buy_eur_kwh * 100).toFixed(1)} cents per kilowatt-hour`} />
    </section>
  )
}
