// Appliances, on the household scale: for homes without solar or a battery. When to run things, spot or fixed, and alerts.
import { useEffect, useMemo, useState } from 'react'
import { api, type ContractResult, type DayPlan, type FlexLoad } from '../api'
import { Lines } from '../charts'
import { useT } from '../i18n'
import Alerts from './Alerts'
import { toMarket, useExperiment } from '../experiment'
import Against from '../simulate/Against'
import { Withheld } from '../simulate/ScaleBar'
import DayPicker from './DayPicker'
import './pages.css'

type Win = { start_utc: string; end_utc: string }

/** The day's price with one row per appliance beneath it, on the same time axis. */
function DayStrip({ plan }: { plan: DayPlan }) {
  const { t, num, time, lang } = useT()
  const iv = plan.intervals
  const t0 = Date.parse(iv[0].start_utc), t1 = Date.parse(iv[iv.length - 1].start_utc) + plan.interval_minutes * 60000
  const left = (iso: string) => (100 * (Date.parse(iso) - t0)) / (t1 - t0)
  const was = plan.market_scenario?.baseline.price_c_per_kwh // the same day with nothing changed, as a dashed line
  const all = [...iv.map((i) => i.price_c_per_kwh), ...(was ?? [])]
  const top = Math.max(...all, 1), low = Math.min(0, ...all)
  const h = (v: number) => (100 * Math.abs(v)) / (top - low)
  const bar = (w: Win, cls: string) => <i key={cls + w.start_utc} className={cls} style={{ left: `${left(w.start_utc)}%`, width: `${Math.max(0.8, left(w.end_utc) - left(w.start_utc))}%` }} />
  const at = [0, 6, 12, 18, 24].map((k) => iv[Math.min(iv.length - 1, Math.round((k / 24) * iv.length))])
  return (
    <div className="day-strip">
      <span className="ds-label">{t('Price, everything included')}<small>{t('highest {x} c/kWh', { x: num(top, 1) })}</small></span>
      <div className="ds-price" role="img" aria-label={t('Price through the day, from {a} to {b} c/kWh', { a: num(Math.min(...iv.map((i) => i.price_c_per_kwh)), 1), b: num(top, 1) })}>
        {was && <svg className="ds-was" viewBox={`0 0 ${iv.length} 100`} preserveAspectRatio="none" aria-hidden="true"><path d={was.map((v, i) => `${i ? 'L' : 'M'}${i},${(100 - h(low) - (100 * v) / (top - low)).toFixed(1)}H${i + 1}`).join('')} /></svg>}
        {iv.map((i) => <i key={i.start_utc} title={`${time(i.start_utc)}: ${num(i.price_c_per_kwh, 1)} c/kWh`} style={{ height: `${Math.max(1, h(i.price_c_per_kwh))}%`, marginBottom: i.price_c_per_kwh < 0 ? 0 : `${h(low)}%` }} />)}
      </div>
      {plan.loads.map((l) => (
        <div className="ds-row" key={l.id}>
          <span className="ds-label">{t(l.label)}<small>{l.best.windows.map((w) => `${time(w.start_utc)}–${time(w.end_utc)}`).join(', ')}</small></span>
          <div className="ds-track" role="img" aria-label={t('{x}: best {b}, usually {u}', { x: t(l.label), b: l.best.windows.map((w) => `${time(w.start_utc)}–${time(w.end_utc)}`).join(', '), u: l.usual.windows.map((w) => `${time(w.start_utc)}–${time(w.end_utc)}`).join(', ') })}>
            {l.usual.windows.map((w) => bar(w, 'usual'))}{l.best.windows.map((w) => bar(w, 'best'))}
          </div>
        </div>
      ))}
      <span /><div className="ds-axis" aria-hidden="true">{at.map((i, k) => <span key={k}>{k === 4 ? (lang === 'fi' ? '24.00' : '24:00') : time(i.start_utc)}</span>)}</div>
    </div>
  )
}

function Contracts({ loads }: { loads: FlexLoad[] }) {
  const { t, eur, num, month } = useT()
  const [kwh, setKwh] = useState('2000')
  const [heating, setHeating] = useState('none')
  const [offer, setOffer] = useState('')
  const [r, setR] = useState<ContractResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const fixed = offer.trim() ? Number(offer.replace(',', '.')) : null
      setR((await api.contracts({ annual_kwh: Number(kwh), heating, loads, fixed_c_per_kwh: fixed })).payload)
    } catch (e) { setErr((e as Error).message); setR(null) } finally { setBusy(false) }
  }
  return (
    <section className="page-section">
      <h2>{t('Spot price or fixed price?')}</h2>
      <p>{t('We replay the last twelve months of prices for a home like yours. You see the fixed price at which both contracts would have cost the same.')}</p>
      <form className="fields" onSubmit={(e) => { e.preventDefault(); void run() }}>
        <label>{t('Electricity used in a year')}<span><input type="number" min={500} max={50000} step={100} required value={kwh} onChange={(e) => setKwh(e.target.value)} /> kWh</span></label>
        <label>{t('Electric heating')}<select value={heating} onChange={(e) => setHeating(e.target.value)}><option value="none">{t('No')}</option><option value="heat_pump">{t('Heat pump')}</option><option value="electric">{t('Direct electric')}</option></select></label>
        <label>{t('Fixed-price offer, if you have one')}<span><input type="text" inputMode="decimal" pattern="[0-9]+([.,][0-9]+)?" value={offer} onChange={(e) => setOffer(e.target.value)} /> c/kWh</span></label>
        <button className="verdict-btn" disabled={busy}>{busy ? t('Replaying the year…') : t('Compare contracts')}</button>
      </form>
      {err && <p className="warn" role="alert">{err}</p>}
      {r && <div aria-live="polite">
        <p className="finding">{r.fixed_eur != null
          ? t(r.fixed_eur > r.spot_eur ? 'Over this period spot would have been {x} cheaper than your offer.' : 'Over this period your offer would have been {x} cheaper than spot.', { x: eur(Math.abs(r.fixed_eur - r.spot_eur), 0) })
          : t('A fixed price below {x} c/kWh would have beaten spot.', { x: num(r.break_even_fixed_c_per_kwh, 1) })}</p>
        <p>{t('Spot cost {a} for {k} kWh. Moving the appliances above to cheap hours would have saved {b} more, which lowers the break-even price to {c} c/kWh.', { a: eur(r.spot_eur, 0), k: num(r.kwh), b: eur(r.shifting_saves_eur, 0), c: num(r.break_even_fixed_shifted_c_per_kwh, 1) })}</p>
        <Lines label={t('Cost per month')} unit="€" labels={r.months.map((m) => month(m.month))} ticks={7} series={[
          { label: t('Spot'), values: r.months.map((m) => m.spot_eur), color: 'var(--price)' },
          { label: t('Spot, appliances moved'), values: r.months.map((m) => m.spot_shifted_eur), color: 'var(--charge)' },
          ...(r.fixed_eur != null ? [{ label: t('Your offer'), values: r.months.map((m) => m.fixed_eur), color: 'var(--text-2)', dash: true }] : []),
        ]} />
        <p className="fine">{t('Energy and margin with VAT. Transfer and electricity tax are the same in both and left out, and so are monthly fees. {n} days of prices. Next year will be different.', { n: r.days_used })}</p>
      </div>}
    </section>
  )
}

export default function EverydayPage({ onReset }: { onReset: () => void }) {
  const { t, eur, num } = useT()
  const x = useExperiment()
  const { day, setDay } = x
  const [loads, setLoads] = useState<FlexLoad[]>([])
  const [on, setOn] = useState<Record<string, boolean>>({ washing: true, dishwasher: true, car: false, dryer: false, sauna: true })
  const [plan, setPlan] = useState<DayPlan | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    api.everydayPresets().then((r) => setLoads(r.payload.flexible_loads)).catch((e) => setErr(e.message))
  }, [])
  const chosen = useMemo(() => loads.filter((l) => on[l.id]), [loads, on])
  useEffect(() => {
    setPlan(null)
    if (!day || !chosen.length || x.short) return
    let live = true
    api.everydayPlan(day, chosen, x.changed ? toMarket(x.scenario) : null).then((r) => { if (live) { setPlan(r.payload); setErr(null) } }).catch((e) => { if (live) { setErr(e.message); setPlan(null) } })
    return () => { live = false }
  }, [day, chosen, x.changed, x.scenario, x.short])
  const m = plan?.market_scenario
  const best = plan && [...plan.loads].sort((a, b) => b.saving_eur - a.saving_eur)[0]
  const parts = (plan ? t(plan.saving_eur >= 0.005 ? 'Moving these to the cheap hours saves *{x}* that day.' : 'On this day it does not matter when you run them.', { x: eur(plan.saving_eur) }) : t('When should I use electricity?')).split('*')
  return (
    <main className="page">
      <header className="page-head">
        <p className="question">{t('No solar panels, no battery. What can I still do?')}</p>
        <h1 aria-live="polite">{parts.map((p, i) => (i % 2 ? <em key={i}>{p}</em> : p))}</h1>
        <p className="page-lede">{plan && best && best.saving_eur >= 0.005 ? t('The most comes from: {x}, {y}.', { x: t(best.label).toLowerCase(), y: eur(best.saving_eur) }) : t('Pick what you plan to run.')}</p>
        {day && <DayPicker day={day} onDay={setDay} label={t('Day')} />}
      </header>
      {x.short ? <Withheld onReset={onReset} /> : <>
      {err && <p className="warn" role="alert">{err}</p>}
      <fieldset className="chips"><legend>{t('What do you want to run?')}</legend>
        {loads.map((l) => <label key={l.id} className={`chip${on[l.id] ? ' is-on' : ''}`}><input type="checkbox" checked={!!on[l.id]} onChange={(e) => setOn({ ...on, [l.id]: e.target.checked })} />{t(l.label)}</label>)}
      </fieldset>
      {plan && <>
        {m && <Against format={(v) => eur(v)} rows={[
          { label: t('At the usual times'), was: m.baseline.usual_cost_eur, now: plan.usual_cost_eur }, { label: t('At the cheapest times'), was: m.baseline.best_cost_eur, now: plan.best_cost_eur },
        ]} />}
        <DayStrip plan={plan} />
        <p className="key">{m && <span><i className="k-was" />{t('price as it was')}</span>}<span><i className="sq best" />{t('Cheapest time')}</span><span><i className="sq usual" />{t('Usual time')}</span></p>
        <div className="table-scroll" tabIndex={0} role="region" aria-label={t('Cost of each appliance')}><table>
          <thead><tr><th scope="col">{t('Appliance')}</th><th scope="col">{t('Energy')}</th><th scope="col">{t('Usual time')}</th><th scope="col">{t('Cheapest time')}</th><th scope="col">{t('Dearest time')}</th></tr></thead>
          <tbody>{plan.loads.map((l) => <tr key={l.id}><th scope="row">{t(l.label)}</th><td>{num(l.energy_kwh, l.energy_kwh % 1 ? 1 : 0)} kWh</td><td>{eur(l.usual.cost_eur)}</td><td><b>{eur(l.best.cost_eur)}</b></td><td>{eur(l.worst.cost_eur)}</td></tr>)}</tbody>
        </table></div>
        <p className="fine">{t('Simulated with typical appliances and an example tariff that includes transfer, tax and VAT. Do not leave machines running unattended just to save cents: follow the maker’s safety advice.')}</p>
      </>}
      </>}
      {x.changed && <p className="page-aside">{t('The scenario ends here. Contracts and alerts below use prices as they were.')}</p>}
      <Contracts loads={chosen.filter((l) => l.id !== 'car' && l.id !== 'sauna')} />
      <Alerts />
    </main>
  )
}
