// Scenarios side by side: the day as it was beside up to four changes, one row per question.
import { Minus, Plus, X } from 'lucide-react'
import { useContext, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type CompareColumn, type CompareResult, type DriversResult, type Profile, type ScenarioIn } from '../api'
import { DemoData } from '../demo'
import { ASIS, nameOf, same, toMarket, useExperiment, type Scenario } from '../experiment'
import { eur, fmtDate, num } from '../format'
import { MIX_COLOR } from '../palette'
import { go } from '../route'
import DayPicker from './DayPicker'
import './pages.css'

type Draft = Scenario & { label: string }
const IDEAS: Draft[] = [
  { ...ASIS, label: 'Calm day', wind: 25 },
  { ...ASIS, label: 'Lose a big reactor', nuclear: 1600 },
  { ...ASIS, label: 'Twice the wind', wind: 200 },
  { ...ASIS, label: 'Cold snap', demand: 110 },
  { ...ASIS, label: 'Borders at half', transfer: 50 },
  { ...ASIS, label: 'Calm and cold', wind: 25, demand: 110 },
]
const MAX = 4
const toBody = (d: Draft): ScenarioIn => ({ label: d.label, ...toMarket(d) })
export const SOURCE: [string, string, string][] = [
  ['nuclear', 'Nuclear', MIX_COLOR.nuclear], ['hydro', 'Hydro', MIX_COLOR.hydro], ['wind', 'Wind', MIX_COLOR.wind],
  ['chp_district_heat', 'CHP, district heat', MIX_COLOR.chp_district_heat], ['chp_industry', 'CHP, industry', MIX_COLOR.chp_industry],
  ['rest', 'Reserve and other', MIX_COLOR.reserve_small],
]
const REST = ['reserve_small', 'other', 'condensing', 'peaking']
const amount = (c: CompareColumn, k: string) => (k === 'rest' ? REST.reduce((a, r) => a + (c.generation_gwh[r] ?? 0), 0) : c.generation_gwh[k] ?? 0)
const signed = (v: number, d = 0) => (Math.abs(v) < 0.5 * 10 ** -d ? 'no change' : `${v > 0 ? '+' : ''}${num(v, d)}`)
const DRIVER: Record<string, string> = { nuclear: 'Nuclear output', wind: 'Wind output', demand: 'Demand', hydro: 'Hydro output', chp_and_other: 'Heat plants and other', neighbour_prices: 'Neighbours’ prices' }

/** The price of the day under this scenario against the day as it was, on one shared scale. */
function Mini({ base, now, hi, lo, label }: { base: number[]; now: number[]; hi: number; lo: number; label: string }) {
  const W = 180, H = 76
  const x = (i: number) => (i / Math.max(1, base.length - 1)) * W
  const y = (v: number) => H - 4 - ((v - lo) / (hi - lo || 1)) * (H - 8)
  const d = (s: number[]) => s.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mini" role="img" aria-label={label} preserveAspectRatio="none">
      <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="var(--hair-2)" />
      {base !== now && <path d={d(base)} fill="none" stroke="var(--text-3)" strokeWidth={1.5} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />}
      <path d={d(now)} fill="none" stroke="var(--price)" strokeWidth={2.2} vectorEffect="non-scaling-stroke" />
    </svg>
  )
}

function Step({ label, value, unit, set, step, min, max }: { label: string; value: number; unit: string; set: (v: number) => void; step: number; min: number; max: number }) {
  return (
    <div className="mini-step" role="group" aria-label={label}>
      <span>{label}</span><output>{num(value)}{unit}</output>
      <button onClick={() => set(Math.max(min, value - step))} disabled={value <= min} aria-label={`Less ${label.toLowerCase()}`}><Minus size={13} /></button>
      <button onClick={() => set(Math.min(max, value + step))} disabled={value >= max} aria-label={`More ${label.toLowerCase()}`}><Plus size={13} /></button>
    </div>
  )
}

function Why({ day }: { day: string }) {
  const [d, setD] = useState<DriversResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    setD(null); setErr(null)
    api.drivers(day).then((r) => live && setD(r.payload)).catch((e) => live && setErr(e.message))
    return () => { live = false }
  }, [day])
  if (err) return <p className="small">{err}</p>
  if (!d) return <p className="small" role="status">Working out what changed…</p>
  const agrees = Math.sign(d.published_change_eur_mwh) === Math.sign(d.model_change_eur_mwh)
    && Math.abs(d.model_change_eur_mwh - d.published_change_eur_mwh) <= Math.max(10, 0.5 * Math.abs(d.published_change_eur_mwh))
  const top = Math.max(...d.drivers.map((r) => Math.abs(r.effect_eur_mwh)), 1)
  return (
    <>
      <p>The average price was {num(Math.abs(d.published_change_eur_mwh), 1)} €/MWh {d.published_change_eur_mwh >= 0 ? 'higher' : 'lower'} than on {fmtDate(d.reference_day)}, the same weekday a week before. The model gives {signed(d.model_change_eur_mwh, 1)} €/MWh{agrees ? '.' : ', which is far from what happened, so do not use the split below as an explanation for this day.'}</p>
      <ul className={`diverge${agrees ? '' : ' is-weak'}`}>
        {d.drivers.map((r) => (
          <li key={r.driver}>
            <span>{DRIVER[r.driver] ?? r.driver.replaceAll('_', ' ')}</span>
            <span className="diverge-track" aria-hidden="true"><i className={r.effect_eur_mwh < 0 ? 'neg' : 'pos'} style={{ width: `${(50 * Math.abs(r.effect_eur_mwh)) / top}%` }} /></span>
            <b>{signed(r.effect_eur_mwh, 1)}</b>
          </li>
        ))}
      </ul>
      <p className="fine">€/MWh. Each bar changes one input from its value a week earlier to its value on this day and leaves the rest. The parts do not add up exactly: {signed(d.interaction_eur_mwh, 1)} €/MWh comes from inputs acting together.</p>
    </>
  )
}

export default function ComparePage({ profile }: { profile: Partial<Profile> }) {
  const demo = useContext(DemoData)
  const x = useExperiment()
  const { day, setDay } = x
  // the experiment you came with is the first column
  const [drafts, setDrafts] = useState<Draft[]>(() => (x.changed ? [{ ...x.scenario, label: nameOf(x.scenario) }, ...IDEAS.filter((i) => !same(i, x.scenario) && i.label !== nameOf(x.scenario)).slice(0, 2)] : IDEAS.slice(0, 3)))
  const [res, setRes] = useState<CompareResult | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const body = JSON.stringify(drafts.map(toBody))
  const home = JSON.stringify(profile)
  useEffect(() => { // a short pause so that holding a stepper sends one request, not ten
    if (!day || drafts.length === 0) return
    let live = true
    setBusy(true)
    const t = window.setTimeout(() => {
      api.compare(day, JSON.parse(body), JSON.parse(home))
        .then((r) => { if (live) { setRes(r.payload); setErr(null) } })
        .catch((e) => { if (live) { setErr(e); setRes(null) } })
        .finally(() => live && setBusy(false))
    }, 350)
    return () => { live = false; window.clearTimeout(t) }
  }, [day, body, home, drafts.length])
  const edit = (i: number, p: Partial<Draft>) => setDrafts(drafts.map((d, k) => (k === i ? { ...d, ...p, label: !d.label.startsWith('Own scenario ') ? `Own scenario ${i + 1}` : d.label } : d)))
  const cols = res?.columns ?? []
  const base = cols[0]
  const [lo, hi] = useMemo(() => { const a = (res?.columns ?? []).flatMap((c) => c.price); return [Math.min(0, ...a), Math.max(1, ...a)] }, [res])
  const most = Math.max(1, ...cols.map((c) => SOURCE.reduce((a, [k]) => a + amount(c, k), 0) + Math.max(0, c.net_import_gwh)))
  const biggest = cols.slice(1).filter((c) => c.unserved_mwh <= 0).sort((a, b) => Math.abs(b.price_mean - base.price_mean) - Math.abs(a.price_mean - base.price_mean))[0]
  const left = IDEAS.filter((x) => !drafts.some((d) => d.label === x.label))
  const row = (title: string, sub: string, cell: (c: CompareColumn, i: number) => React.ReactNode) => (
    <tr><th scope="row">{title}<small>{sub}</small></th>{cols.map((c, i) => <td key={i}>{cell(c, i)}</td>)}</tr>
  )
  const delta = (v: number, d: number) => <small className="delta">{signed(v, d)}</small>
  return (
    <main className="page" aria-busy={busy}>
      <header className="page-head">
        <p className="question">What would a different day have cost, and who would notice?</p>
        <h1>{base && biggest
          ? <>{biggest.label}: the average price goes from {num(base.price_mean)} to <em>{num(biggest.price_mean)} €/MWh</em>, the largest change shown here.</>
          : 'Compare scenarios side by side.'}</h1>
        <p className="page-lede">Every column is the same day in the same model with something changed. Read the differences between columns. The level can be off, and neighbouring countries’ prices stay as they were.</p>
        {day && <DayPicker day={day} onDay={setDay} label="Day" />}
      </header>
      {err && <p className="warn" role="alert">{err.message}{err.nextStep ? `. ${err.nextStep}` : ''}</p>}
      <div className="adders" role="group" aria-label="Add a scenario">
        {drafts.length < MAX && left.map((x) => <button key={x.label} className="chip" onClick={() => setDrafts([...drafts, x])}><Plus size={13} aria-hidden="true" />{x.label}</button>)}
        {drafts.length >= MAX && <span className="small">Four scenarios is the most that fits. Remove one to add another.</span>}
      </div>
      {res && (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Scenario comparison table">
          <table className={`compare${busy ? ' is-busy' : ''}`}>
            <thead><tr>
              <th scope="col"><span className="sr-only">Measure</span></th>
              {cols.map((c, i) => (
                <th scope="col" key={i}>
                  <span className="col-head"><b>{i === 0 ? 'The day as it was' : c.label}</b>
                    {i > 0 && drafts.length > 1 && <button className="x" onClick={() => setDrafts(drafts.filter((_, k) => k !== i - 1))} aria-label={`Remove ${c.label}`}><X size={14} /></button>}</span>
                  {i === 0 ? <small>in the model, {fmtDate(res.day)}</small> : drafts[i - 1] && (
                    <details><summary>Change it</summary>
                      <Step label="Wind" unit=" %" value={drafts[i - 1].wind} step={25} min={0} max={200} set={(v) => edit(i - 1, { wind: v })} />
                      <Step label="Demand" unit=" %" value={drafts[i - 1].demand} step={5} min={80} max={120} set={(v) => edit(i - 1, { demand: v })} />
                      <Step label="Nuclear outage" unit=" MW" value={drafts[i - 1].nuclear} step={400} min={0} max={4400} set={(v) => edit(i - 1, { nuclear: v })} />
                      <Step label="Transfer" unit=" %" value={drafts[i - 1].transfer} step={25} min={0} max={150} set={(v) => edit(i - 1, { transfer: v })} />
                      <button className="linklike" onClick={() => { const { label: _, ...s } = drafts[i - 1]; x.setScenario(s); go('simulate/market') }}>Open this scenario</button>
                    </details>)}
                </th>
              ))}
            </tr></thead>
            <tbody>
              {row('Average price', '€/MWh', (c, i) => c.unserved_mwh > 0 ? <><b className="bad">Short of power</b><small className="delta">{num(c.unserved_mwh)} MWh missing</small></> : <><b>{num(c.price_mean, 1)}</b>{i > 0 && delta(c.price_mean - base.price_mean, 1)}</>)}
              {row('Price through the day', `0 to ${num(hi)} €/MWh`, (c) => <Mini base={base.price} now={c.price} lo={lo} hi={hi} label={`${c.label}: from ${num(Math.min(...c.price))} to ${num(Math.max(...c.price))} euros per megawatt-hour`} />)}
              {row('Where power comes from', 'GWh in the day', (c) => (
                <div className="stack" role="img" aria-label={`${SOURCE.map(([k, l]) => `${l} ${num(amount(c, k))}`).join(', ')}, net import ${num(c.net_import_gwh)} GWh`}>
                  {SOURCE.map(([k, l, color]) => <i key={k} title={`${l} ${num(amount(c, k), 1)} GWh`} style={{ width: `${(100 * amount(c, k)) / most}%`, background: color }} />)}
                  {c.net_import_gwh > 0 && <i title={`Net import ${num(c.net_import_gwh, 1)} GWh`} style={{ width: `${(100 * c.net_import_gwh) / most}%`, background: 'var(--import)' }} />}
                </div>))}
              {row('Net import', 'GWh, minus = export', (c, i) => <><b>{num(c.net_import_gwh, 1)}</b>{i > 0 && delta(c.net_import_gwh - base.net_import_gwh, 1)}</>)}
              {row('CO₂ of the power used', 'g/kWh', (c, i) => c.co2_g_per_kwh_anchored == null ? 'no data' : <><b>{num(c.co2_g_per_kwh_anchored)}</b>{i > 0 && base.co2_g_per_kwh_anchored != null && delta(c.co2_g_per_kwh_anchored - base.co2_g_per_kwh_anchored, 0)}</>)}
              {row('This household’s day', 'without a battery', (c, i) => c.household_cost_eur && c.unserved_mwh <= 0 ? <><b>{eur(c.household_cost_eur.no_battery)}</b>{i > 0 && delta(c.household_cost_eur.no_battery - base.household_cost_eur!.no_battery, 2)}</> : 'not shown')}
              {base.household_cost_eur?.optimised != null && row('The same household', 'with its battery planned', (c, i) => c.household_cost_eur?.optimised != null && c.unserved_mwh <= 0 ? <><b>{eur(c.household_cost_eur.optimised)}</b>{i > 0 && delta(c.household_cost_eur.optimised - base.household_cost_eur!.optimised!, 2)}</> : 'not shown')}
            </tbody>
          </table>
        </div>
      )}
      {!res && !err && <p className="small" role="status">Running the model…</p>}
      {res && <p className="key">{SOURCE.map(([k, l, color]) => <span key={k}><i className="sq" style={{ background: color }} />{l}</span>)}<span><i className="sq" style={{ background: 'var(--import)' }} />Net import</span></p>}
      <section className="page-section">
        <h2>Why was this day’s price what it was?</h2>
        {day && <Why day={day} />}
      </section>
      <section className="page-section">
        <h2>How to read this</h2>
        <ul className="plain">
          <li>CO₂ is Fingrid’s estimate for the day{demo ? ' (synthetic here)' : ''}, plus the change the model gives. Only direct combustion counts.</li>
          <li>The household is the one set up on the Household scale. It pays the {demo ? 'synthetic' : 'published'} prices plus the model’s change.</li>
          <li>When a scenario runs short of power, its price is the model’s ceiling and means only “very tight”.</li>
        </ul>
      </section>
    </main>
  )
}
