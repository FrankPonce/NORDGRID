// Small shared SVG charts for the reading pages. Each has a text alternative; exact values are always in a table or label.
import { useId } from 'react'
import { num } from './format'

/** Horizontal bars from zero. One row may be marked as ours; everything else stays quiet. */
export function Bars({ rows, unit, digits = 0, max }: { rows: { label: string; value: number; own?: boolean; note?: string }[]; unit: string; digits?: number; max?: number }) {
  const hi = max ?? Math.max(...rows.map((r) => Math.abs(r.value)), 1e-9)
  return (
    <ul className="bars">
      {rows.map((r) => (
        <li key={r.label} className={r.own ? 'own' : undefined}>
          <span className="bars-label">{r.label}</span>
          <span className="bars-track" aria-hidden="true"><i style={{ width: `${Math.max(0.5, (100 * Math.abs(r.value)) / hi)}%` }} /></span>
          <b>{num(r.value, digits)} <small>{unit}</small></b>
          {r.note && <small className="bars-note">{r.note}</small>}
        </li>
      ))}
    </ul>
  )
}

/** A difference with its 95 % interval against zero: crossing zero means undecided. */
export function Interval({ mean, ci, unit, digits, good, bad }: { mean: number; ci: [number, number]; unit: string; digits: number; good: string; bad: string }) {
  const W = 420, H = 58, pad = 18
  const span = Math.max(Math.abs(ci[0]), Math.abs(ci[1]), Math.abs(mean)) * 1.25 || 1
  const x = (v: number) => W / 2 + (v / span) * (W / 2 - pad)
  const tone = ci[1] < 0 ? 'var(--good)' : ci[0] > 0 ? 'var(--bad)' : 'var(--text-2)'
  return (
    <figure className="ci">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Difference ${num(mean, digits)} ${unit}, 95 % interval ${num(ci[0], digits)} to ${num(ci[1], digits)}`}>
        <line x1={pad} x2={W - pad} y1={24} y2={24} stroke="var(--hair)" />
        <line x1={W / 2} x2={W / 2} y1={8} y2={40} stroke="var(--text-3)" strokeDasharray="3 3" />
        <line x1={x(ci[0])} x2={x(ci[1])} y1={24} y2={24} stroke={tone} strokeWidth={5} strokeLinecap="round" opacity={0.55} />
        <circle cx={x(mean)} cy={24} r={6} fill={tone} />
        <text x={pad} y={54} className="ch-t">← {good}</text>
        <text x={W - pad} y={54} textAnchor="end" className="ch-t">{bad} →</text>
      </svg>
      <figcaption>{mean > 0 ? '+' : ''}{num(mean, digits)} {unit}, 95 % interval {num(ci[0], digits)} to {num(ci[1], digits)}</figcaption>
    </figure>
  )
}

export type Series = { label: string; values: (number | null)[]; color: string; dash?: boolean; step?: boolean }
/** Lines over shared x labels, labelled directly in a key. Scales from zero unless `floor` says otherwise. */
export function Lines({ series, labels, unit, height = 180, floor = 0, ceil, ticks = 5, digits = 0, label }: { series: Series[]; labels: string[]; unit: string; height?: number; floor?: number; ceil?: number; ticks?: number; digits?: number; label: string }) {
  const id = useId()
  const W = 640, L = 44, R = 10, T = 22, B = 24
  const all = series.flatMap((s) => s.values.filter((v): v is number => v != null))
  const lo = Math.min(floor, ...all), hi = Math.max(ceil ?? -Infinity, ...all, lo + 1e-6)
  const n = labels.length
  const x = (i: number, step?: boolean) => L + (i / Math.max(1, step ? n : n - 1)) * (W - L - R)
  const y = (v: number) => height - B - ((v - lo) / (hi - lo)) * (height - T - B)
  const path = (s: Series) => {
    let d = '', open = false
    s.values.forEach((v, i) => {
      if (v == null) { open = false; return }
      d += `${open ? 'L' : 'M'}${x(i, s.step).toFixed(1)},${y(v).toFixed(1)}`
      if (s.step) d += `L${x(i + 1, true).toFixed(1)},${y(v).toFixed(1)}`
      open = true
    })
    return d
  }
  const at = Array.from({ length: Math.min(ticks, n) }, (_, k) => Math.round((k * (n - 1)) / Math.max(1, Math.min(ticks, n) - 1)))
  const marks = [lo, (lo + hi) / 2, hi]
  return (
    <figure className="lines-chart">
      <svg viewBox={`0 0 ${W} ${height}`} role="img" aria-labelledby={id}>
        <title id={id}>{label}</title>
        {marks.map((m) => <g key={m}><line x1={L} x2={W - R} y1={y(m)} y2={y(m)} stroke="var(--hair)" /><text x={L - 6} y={y(m) + 4} textAnchor="end" className="ch-t">{num(m, digits)}</text></g>)}
        <text x={L} y={12} className="ch-t">{unit}</text>
        {series.map((s) => <path key={s.label} d={path(s)} fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.dash ? '5 4' : undefined} strokeLinejoin="round" />)}
        {at.map((i) => <text key={i} x={x(i, series[0]?.step)} y={height - 6} textAnchor={i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle'} className="ch-t">{labels[i]}</text>)}
      </svg>
      {series.length > 1 && <figcaption className="key">{series.map((s) => <span key={s.label}><i style={{ borderTop: `2px ${s.dash ? 'dashed' : 'solid'} ${s.color}` }} />{s.label}</span>)}</figcaption>}
    </figure>
  )
}
