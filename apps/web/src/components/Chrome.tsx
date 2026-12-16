// The objects on the maquette's table: the receipt, the part tokens and the clock.
import { BatteryCharging, CalendarDays, ChevronLeft, ChevronRight, Flame, Gauge, House, Minus, Pause, Play, Plus, ShieldCheck, SolarPanel, type LucideIcon } from 'lucide-react'
import { useRef } from 'react'
import type { OptimiseResult, Profile } from '../api'
import { eur, fmtDay, fmtTime } from '../format'

// ---------------------------------------------------------------- receipt
const ORDER = ['no_battery', 'self_consumption', 'fixed_window', 'cheapest_period', 'optimised'] as const
const SHORT: Record<string, string> = {
  no_battery: 'No battery',
  self_consumption: 'Solar-first rule',
  fixed_window: 'Fixed night charging',
  cheapest_period: 'Cheapest hours rule',
  optimised: 'NORDGRID schedule',
}

export function Receipt({ run, index, stale, onVerdict }: { run: OptimiseResult; index: number; stale: boolean; onVerdict: () => void }) {
  const p = run.policies
  const base = p.no_battery.cost_eur
  const best = p.optimised ? p.optimised.cost_eur : base
  const saved = base - best
  const iv = run.intervals[index]
  const action = iv.charge_kw > 0.005 ? `charges ${iv.charge_kw.toFixed(2)} kW` : iv.discharge_kw > 0.005 ? `covers ${iv.discharge_kw.toFixed(2)} kW of the home` : 'holds'
  return (
    <section className={`receipt${stale ? ' is-stale' : ''}`} aria-label="Cost of this day">
      <header>
        <h2>{fmtDay(run.day_local)}</h2>
        <p>Helsinki, {run.intervals.length} quarter-hours, real day-ahead prices</p>
      </header>
      <dl className="lines">
        <dt>Without a battery</dt><dd className="fig">{eur(base)}</dd>
        {p.optimised && <><dt>With the NORDGRID schedule</dt><dd className="fig">{eur(best)}</dd></>}
      </dl>
      <p className="total">
        {!p.optimised ? <>Add a battery token to compare.</> :
          saved >= 0.005 ? <><span>Saved</span><b>{eur(saved)}</b></> : <><span>No saving this day</span><b>{eur(0)}</b></>}
      </p>
      {p.optimised && (
        <details className="others">
          <summary><ChevronRight size={14} className="chev" aria-hidden="true" />Other ways to run the same battery</summary>
          <dl className="lines small">
            {ORDER.filter((k) => p[k] && k !== 'no_battery' && k !== 'optimised').map((k) => (
              <div key={k}><dt>{SHORT[k]}</dt><dd className="fig">{eur(p[k].cost_eur)}</dd></div>
            ))}
          </dl>
        </details>
      )}
      <p className="now">
        <b>{fmtTime(iv.start_utc)}</b> {(iv.buy_eur_kwh * 100).toFixed(1)} c/kWh all-in. {p.optimised ? <>The battery {action}.</> : null}
      </p>
      <button className="verdict-btn" onClick={onVerdict}>Is it worth it for this house?</button>
      <p className="fine">Simulated. Synthetic household, real published prices. Includes VAT, network fee, tax, battery losses and wear.</p>
    </section>
  )
}

// ---------------------------------------------------------------- part tokens
export type Draft = { day: string; capacity: number; power: number; solar: number; annual: number; heating: Profile['consumption']['heating']; reserve: number }

function Token({ label, value, unit, step, min, max, onChange, off, icon: Icon, wide }: { label: string; value: number; unit: string; step: number; min: number; max: number; onChange: (v: number) => void; off?: string; icon: LucideIcon; wide?: boolean }) {
  const set = (v: number) => onChange(Math.min(max, Math.max(min, Math.round(v / step) * step)))
  return (
    <div className={`token${wide ? ' wide' : ''}`} role="group" aria-label={label}>
      <span className="token-label"><Icon size={14} strokeWidth={1.8} aria-hidden="true" />{label}</span>
      <output className="token-value" aria-live="polite">{value === 0 && off ? off : <>{value.toLocaleString('en-GB')}<small>{unit}</small></>}</output>
      <span className="token-keys">
        <button onClick={() => set(value - step)} disabled={value <= min} aria-label={`Less ${label.toLowerCase()}`}><Minus size={13} strokeWidth={2.4} /></button>
        <button onClick={() => set(value + step)} disabled={value >= max} aria-label={`More ${label.toLowerCase()}`}><Plus size={13} strokeWidth={2.4} /></button>
      </span>
    </div>
  )
}

function shiftDay(ymd: string, d: number) {
  const t = new Date(`${ymd}T12:00:00Z`)
  t.setUTCDate(t.getUTCDate() + d)
  return t.toISOString().slice(0, 10)
}
const shortDay = (ymd: string) => new Date(`${ymd}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const HEAT = ['none', 'heat_pump', 'electric'] as const
const HEAT_LABEL = { none: 'Not electric', heat_pump: 'Heat pump', electric: 'Direct' }

export function PartsTray({ draft, setDraft, stale, busy, onRun, minDay, maxDay }: { draft: Draft; setDraft: (d: Draft) => void; stale: boolean; busy: boolean; onRun: () => void; minDay: string; maxDay: string }) {
  const up = (k: keyof Draft) => (v: number) => setDraft({ ...draft, [k]: v })
  const dateRef = useRef<HTMLInputElement>(null)
  const hi = HEAT.indexOf(draft.heating)
  return (
    <section className="tray" aria-label="Parts on the table">
      <div className="token day wide" role="group" aria-label="Day">
        <span className="token-label"><CalendarDays size={14} strokeWidth={1.8} aria-hidden="true" />Day</span>
        <button className="token-value as-button" onClick={() => dateRef.current?.showPicker?.()} aria-label={`Day ${draft.day}, open the calendar`}>
          {shortDay(draft.day)}<small>{draft.day.slice(0, 4)}</small>
        </button>
        <input ref={dateRef} className="sr-only" type="date" tabIndex={-1} value={draft.day} min={minDay} max={maxDay}
          onChange={(e) => e.target.value && setDraft({ ...draft, day: e.target.value })} aria-hidden="true" />
        <span className="token-keys">
          <button aria-label="Previous day" disabled={draft.day <= minDay} onClick={() => setDraft({ ...draft, day: shiftDay(draft.day, -1) })}><ChevronLeft size={14} /></button>
          <button aria-label="Next day" disabled={draft.day >= maxDay} onClick={() => setDraft({ ...draft, day: shiftDay(draft.day, 1) })}><ChevronRight size={14} /></button>
        </span>
      </div>
      <Token icon={BatteryCharging} wide label="Battery" value={draft.capacity} unit="kWh" step={1} min={0} max={20} onChange={up('capacity')} off="None" />
      {draft.capacity > 0 && <Token icon={Gauge} label="Power" value={draft.power} unit="kW" step={0.5} min={1} max={12} onChange={up('power')} />}
      {draft.capacity > 0 && <Token icon={ShieldCheck} label="Reserve" value={Math.min(draft.reserve, draft.capacity)} unit="kWh" step={0.5} min={0} max={draft.capacity} onChange={up('reserve')} />}
      <Token icon={SolarPanel} wide label="Solar" value={draft.solar} unit="kWp" step={0.5} min={0} max={15} onChange={up('solar')} off="None" />
      <Token icon={House} label="Yearly use" value={draft.annual} unit="kWh" step={500} min={1500} max={30000} onChange={up('annual')} />
      <div className="token" role="group" aria-label="Heating">
        <span className="token-label"><Flame size={14} strokeWidth={1.8} aria-hidden="true" />Heating</span>
        <output className="token-value small-value">{HEAT_LABEL[draft.heating]}</output>
        <span className="token-keys">
          <button aria-label="Previous heating type" onClick={() => setDraft({ ...draft, heating: HEAT[(hi + 2) % 3] })}><ChevronLeft size={14} /></button>
          <button aria-label="Next heating type" onClick={() => setDraft({ ...draft, heating: HEAT[(hi + 1) % 3] })}><ChevronRight size={14} /></button>
        </span>
      </div>
      {(stale || busy) && (
        <button className="solve" onClick={onRun} disabled={busy}>{busy ? 'Solving…' : 'Solve with these parts'}</button>
      )}
    </section>
  )
}

// ---------------------------------------------------------------- clock
export function TimeControl({ run, index, onIndex, playing, onPlaying }: { run: OptimiseResult; index: number; onIndex: (i: number) => void; playing: boolean; onPlaying: (p: boolean) => void }) {
  const n = run.intervals.length
  const iv = run.intervals[index]
  const step = (d: number) => onIndex((index + d + n) % n)
  return (
    <section className="clock" aria-label="Time of day">
      <button className="tok big" onClick={() => onPlaying(!playing)} aria-label={playing ? 'Pause the day' : 'Play the day'}>
        {playing ? <Pause size={17} /> : <Play size={17} />}
      </button>
      <button className="tok" onClick={() => step(-1)} aria-label="Previous quarter-hour"><ChevronLeft size={16} /></button>
      {/* the sun on the rim is the scrubber; this readout is its keyboard and screen-reader handle */}
      <div className="clock-face" role="slider" tabIndex={0} aria-label="Quarter-hour of the day" aria-valuemin={0} aria-valuemax={n - 1} aria-valuenow={index}
        aria-valuetext={`${fmtTime(iv.start_utc)}, ${(iv.buy_eur_kwh * 100).toFixed(1)} cents per kilowatt-hour`}
        onKeyDown={(e) => {
          const k = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 4, PageDown: -4 }[e.key]
          if (k) { e.preventDefault(); e.stopPropagation(); step(k) }
          else if (e.key === 'Home') { e.preventDefault(); onIndex(0) }
          else if (e.key === 'End') { e.preventDefault(); onIndex(n - 1) }
        }}>
        <span className="clock-time">{fmtTime(iv.start_utc)}</span>
        <span className="clock-sub">to {fmtTime(iv.end_utc)}, {iv.price_eur_mwh.toFixed(2).replace('-', '−')} €/MWh</span>
      </div>
      <button className="tok" onClick={() => step(1)} aria-label="Next quarter-hour"><ChevronRight size={16} /></button>
      <p className="dial-key" aria-hidden="true">
        <span><i className="k-bar" /> height = price</span>
        <span><i className="k-charge" /> charge</span>
        <span><i className="k-dis" /> discharge</span>
        <span className="k-hint">drag the sun round the rim</span>
      </p>
    </section>
  )
}
