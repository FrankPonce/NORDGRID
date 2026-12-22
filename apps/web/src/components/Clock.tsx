// One clock for every scale: the same buttons, the same keyboard, and the day's price above the track, so that the market,
// the village and the house visibly live through the same day. Dashed = the day as it was, solid = the scenario.
import { ChevronLeft, ChevronRight, Pause, Play } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useT } from '../i18n'
import { Track, type Mark } from './Chrome'

export function PriceLine({ now, before, at }: { now: (number | null)[]; before?: (number | null)[]; at: number }) {
  const all = [...now, ...(before ?? [])].filter((v): v is number => v != null)
  if (!all.length) return null
  const lo = Math.min(0, ...all), hi = Math.max(1, ...all), n = now.length, H = 34
  const y = (v: number) => H - 3 - ((v - lo) / (hi - lo)) * (H - 6)
  // steps, not slopes: a price holds for its whole interval
  const d = (s: (number | null)[]) => s.map((v, i) => (v == null ? '' : `${i && s[i - 1] != null ? 'L' : 'M'}${i},${y(v).toFixed(1)}H${i + 1}`)).join('')
  return (
    <svg className="price-line" viewBox={`0 0 ${n} ${H}`} preserveAspectRatio="none" aria-hidden="true">
      {before && <path d={d(before)} className="was" />}
      <path d={d(now)} className={before ? 'now-changed' : 'now'} />
      <line x1={at + 0.5} x2={at + 0.5} y1={0} y2={H} className="here" />
    </svg>
  )
}

export default function Clock({ n, value, onPick, unit, time, sub, says, marks, trackLabel, price, before, speed, big = 1, children }: {
  n: number; value: number; onPick: (i: number) => void; unit: 'hour' | 'quarter'; time: string; sub?: string; /** the slider's spoken value */ says?: string
  marks: Mark[]; trackLabel: string; price?: (number | null)[] | null; before?: (number | null)[] | null; /** ms per step when playing */ speed: number; /** PageUp step */ big?: number
  children?: React.ReactNode
}) {
  const { t } = useT()
  const [playing, setPlaying] = useState(false)
  const live = useRef({ value, n, onPick })
  useEffect(() => { live.current = { value, n, onPick } })
  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => { const l = live.current; l.onPick((l.value + 1) % l.n) }, speed)
    return () => window.clearInterval(id)
  }, [playing, speed])
  const step = (d: number) => onPick((value + d + n) % n)
  const q = unit === 'quarter'
  return (
    <section className="clock" aria-label={t(q ? 'Time of day' : 'Hour of the day')}>
      <button className="tok big" onClick={() => setPlaying(!playing)} aria-label={t(playing ? 'Pause the day' : 'Play the day')}>{playing ? <Pause size={17} /> : <Play size={17} />}</button>
      <button className="tok" onClick={() => step(-1)} aria-label={t(q ? 'Previous quarter-hour' : 'Previous hour')}><ChevronLeft size={16} /></button>
      <div className="clock-face" role="slider" tabIndex={0} aria-label={t(q ? 'Quarter-hour of the day' : 'Hour of the day')} aria-valuemin={0} aria-valuemax={n - 1} aria-valuenow={value} aria-valuetext={says ?? time}
        onKeyDown={(e) => {
          const k = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: big, PageDown: -big }[e.key]
          if (k) step(k); else if (e.key === 'Home') onPick(0); else if (e.key === 'End') onPick(n - 1); else return
          e.preventDefault(); e.stopPropagation()
        }}>
        <span className="clock-time">{time}</span>
        <span className="clock-sub">{sub ?? t('Helsinki time')}</span>
      </div>
      <button className="tok" onClick={() => step(1)} aria-label={t(q ? 'Next quarter-hour' : 'Next hour')}><ChevronRight size={16} /></button>
      {price && price.length > 1 && <PriceLine now={price} before={before ?? undefined} at={value} />}
      <Track n={n} value={value} marks={marks} onPick={onPick} label={trackLabel} />
      <p className="dial-key" aria-hidden="true">
        {price && (before ? <><span><i className="k-was" /> {t('price as it was')}</span><span><i className="k-changed" /> {t('in the scenario')}</span></> : <span><i className="k-bar" /> {t('price')}</span>)}
        {children}
      </p>
    </section>
  )
}
