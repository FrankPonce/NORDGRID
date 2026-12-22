// The objects on the maquette's table: the receipt, the part tokens and the clock.
import { BatteryCharging, CalendarDays, ChevronLeft, ChevronRight, Flame, Gauge, House, Minus, Pause, Play, Plus, ShieldCheck, SolarPanel, type LucideIcon } from 'lucide-react'
import { useContext, useRef, useState } from 'react'
import { DemoData } from '../demo'
import { insightWindows } from '../insight'
import { api, type Frontier, type OptimiseResult, type Profile } from '../api'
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

/** Cheapest against cleanest schedule for the same day. Loaded only when opened. */
function CostCarbon({ run }: { run: OptimiseResult }) {
  const [f, setF] = useState<Frontier | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const open = (e: { currentTarget: HTMLDetailsElement }) => {
    if (e.currentTarget.open && !f && !err) api.costCarbon(run.profile, run.day_local).then((r) => setF(r.payload)).catch((x) => setErr(x.message))
  }
  const a = f?.points[0], b = f?.points[f.points.length - 1]
  return (
    <details className="others" onToggle={open}>
      <summary><ChevronRight size={14} className="chev" aria-hidden="true" />Cheapest or lowest CO₂?</summary>
      {err && <p className="fine">{err}</p>}
      {!f && !err && <p className="fine" role="status">Planning the day again…</p>}
      {f && a && b && <>
        <dl className="lines small">
          <dt>No battery</dt><dd className="fig">{eur(f.unplanned.cost_eur)}, {f.unplanned.co2_kg.toFixed(2)} kg</dd>
          <dt>Lowest cost</dt><dd className="fig">{eur(a.cost_eur)}, {a.co2_kg.toFixed(2)} kg</dd>
          <dt>Lowest CO₂</dt><dd className="fig">{eur(b.cost_eur)}, {b.co2_kg.toFixed(2)} kg</dd>
        </dl>
        <p className="fine">CO₂ is Fingrid’s average for the power used in Finland, {f.mean_intensity_g_per_kwh.toFixed(0)} g/kWh that day. It is an average, so the plant that really reacts may be cleaner or dirtier.</p>
      </>}
    </details>
  )
}

export function Receipt({ run, index, stale, onVerdict }: { run: OptimiseResult; index: number; stale: boolean; onVerdict: () => void }) {
  const demo = useContext(DemoData)
  const p = run.policies
  const base = p.no_battery.cost_eur
  const best = p.optimised ? p.optimised.cost_eur : base
  const saved = run.savings_eur // the service's own figure: subtracting the rounded costs can differ by a cent
  const iv = run.intervals[index]
  const action = iv.charge_kw > 0.005 ? `charges ${iv.charge_kw.toFixed(2)} kW` : iv.discharge_kw > 0.005 ? `covers ${iv.discharge_kw.toFixed(2)} kW of the home` : 'holds'
  return (
    <section className={`receipt${stale ? ' is-stale' : ''}`} aria-label="Cost of this day">
      <header>
        <h2>{fmtDay(run.day_local)}</h2>
        <p>Helsinki, {run.intervals.length} quarter-hours, {demo ? 'synthetic prices' : 'real day-ahead prices'}</p>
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
      {p.optimised && <CostCarbon key={run.run_id} run={run} />}
      <p className="fine">Simulated. Synthetic household, {demo ? 'synthetic prices' : 'real published prices'}. Includes VAT, network fee, tax, battery losses and wear.{p.optimised && <> The schedule knows the day’s use and sunshine in advance. A real battery has to guess, and in <a href="#lab">our test</a> it kept about three quarters of the saving or a little more.</>}</p>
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
        <button className="token-value as-button" onClick={() => dateRef.current?.showPicker?.()} aria-label={`${shortDay(draft.day)}${draft.day.slice(0, 4)}, open the calendar`}>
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
      <Token icon={SolarPanel} wide label="Solar" value={draft.solar} unit="kWp" step={0.5} min={0} max={15} onChange={up('solar')} off="None" />
      <Token icon={House} label="Yearly use" value={draft.annual} unit="kWh" step={500} min={1500} max={30000} onChange={up('annual')} />
      <details className="more">
        <summary><ChevronRight size={14} className="chev" aria-hidden="true" />More settings</summary>
      {draft.capacity > 0 && <Token icon={Gauge} label="Power" value={draft.power} unit="kW" step={0.5} min={1} max={12} onChange={up('power')} />}
      {draft.capacity > 0 && <Token icon={ShieldCheck} label="Reserve" value={Math.min(draft.reserve, draft.capacity)} unit="kWh" step={0.5} min={0} max={draft.capacity} onChange={up('reserve')} />}
      <div className="token" role="group" aria-label="Heating">
        <span className="token-label"><Flame size={14} strokeWidth={1.8} aria-hidden="true" />Heating</span>
        <output className="token-value small-value">{HEAT_LABEL[draft.heating]}</output>
        <span className="token-keys">
          <button aria-label="Previous heating type" onClick={() => setDraft({ ...draft, heating: HEAT[(hi + 2) % 3] })}><ChevronLeft size={14} /></button>
          <button aria-label="Next heating type" onClick={() => setDraft({ ...draft, heating: HEAT[(hi + 1) % 3] })}><ChevronRight size={14} /></button>
        </span>
      </div>
      </details>
      {(stale || busy) && (
        <button className="solve" onClick={onRun} disabled={busy}>{busy ? 'Solving…' : 'Solve with these parts'}</button>
      )}
    </section>
  )
}

// ---------------------------------------------------------------- track
export type Mark = { from: number; to: number; kind: 'charge' | 'use' | 'note' | 'key' | 'local' }

/** The day as a strip with the insight's hours marked. Click or drag to move; the clock face is its keyboard handle. */
export function Track({ n, value, marks, onPick, label }: { n: number; value: number; marks: Mark[]; onPick: (i: number) => void; label: string }) {
  const pct = (i: number) => `${(i / n) * 100}%`
  const pick = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    onPick(Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * n))))
  }
  return (
    <div className="track" role="img" aria-label={label}
      onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); pick(e) }} onPointerMove={(e) => { if (e.buttons) pick(e) }}>
      {marks.map((m, k) => <i key={k} className={`w-${m.kind}`} style={{ left: pct(m.from), width: pct(m.to - m.from + 1) }} />)}
      <span className="now" style={{ left: pct(value + 0.5) }} />
    </div>
  )
}

// ---------------------------------------------------------------- clock
export function TimeControl({ run, index, onIndex, playing, onPlaying }: { run: OptimiseResult; index: number; onIndex: (i: number) => void; playing: boolean; onPlaying: (p: boolean) => void }) {
  const n = run.intervals.length
  const iv = run.intervals[index]
  const step = (d: number) => onIndex((index + d + n) % n)
  const w = insightWindows(run)
  const span = (r?: [number, number]) => (r ? `${fmtTime(run.intervals[r[0]].start_utc)} to ${fmtTime(run.intervals[r[1]].end_utc)}` : 'none')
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
      <Track n={n} value={index} onPick={onIndex} marks={[
        ...(w.charge ? [{ from: w.charge[0], to: w.charge[1], kind: 'charge' as const }] : []),
        ...(w.use ? [{ from: w.use[0], to: w.use[1], kind: 'use' as const }] : []),
      ]} label={`Day timeline: charge window ${span(w.charge)}, use window ${span(w.use)}`} />
      <p className="dial-key" aria-hidden="true">
        <span><i className="k-bar" /> height = price</span>
        <span><i className="k-charge" /> charge</span>
        <span><i className="k-dis" /> use (discharge)</span>
        <span className="k-hint">drag the sun round the rim</span>
      </p>
    </section>
  )
}
