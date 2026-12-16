import { useEffect, useState } from 'react'
import { api, type BenchResult, type InvestResult, type OptimiseResult, type Profile } from '../api'
import type { AssetId } from '../scene/HouseScene'
import { eur, fmtDay, fmtTime, kw } from '../format'

// ---------------------------------------------------------------- inspector
export function Inspector({ run, index, selected, onSelect }: { run: OptimiseResult; index: number; selected: AssetId | null; onSelect: (a: AssetId | null) => void }) {
  const iv = run.intervals[index]
  const p = run.profile
  const [why, setWhy] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    setWhy(null)
    if (selected === 'battery') api.explain(run.run_id, index).then((r) => live && setWhy(r.payload.explanations[0].reason)).catch(() => {})
    return () => { live = false }
  }, [run.run_id, index, selected])
  const assets: { id: AssetId; label: string; show: boolean }[] = [
    { id: 'house', label: 'House', show: true },
    { id: 'solar', label: 'Solar', show: p.solar.capacity_kwp > 0 },
    { id: 'battery', label: 'Battery', show: !!p.battery },
    { id: 'grid', label: 'Grid', show: true },
  ]
  return (
    <aside className="panel inspector" aria-label="Asset inspector">
      <div className="asset-tabs" role="tablist" aria-label="Assets">
        {assets.filter((a) => a.show).map((a) => (
          <button key={a.id} role="tab" aria-selected={selected === a.id} className={selected === a.id ? 'tab on' : 'tab'}
            onClick={() => onSelect(selected === a.id ? null : a.id)}>{a.label}</button>
        ))}
      </div>
      <p className="muted small">{fmtTime(iv.start_utc)}–{fmtTime(iv.end_utc)} · interval average</p>
      {!selected && <p className="small">Select an asset in the scene or above to see its state, limits and cost.</p>}
      {selected === 'house' && (
        <dl>
          <dt>Consumption</dt><dd>{kw(iv.load_kw)}</dd>
          <dt>Annual use</dt><dd>{p.consumption.annual_kwh.toLocaleString()} kWh</dd>
          <dt>Heating</dt><dd>{p.consumption.heating.replace('_', ' ')}</dd>
          <dt>Cost this interval</dt><dd>{eur(iv.cost_eur, 3)}</dd>
          <dt>Profile</dt><dd>{p.synthetic ? 'Synthetic' : 'Your data'}</dd>
        </dl>
      )}
      {selected === 'solar' && (
        <dl>
          <dt>Modelled output</dt><dd>{kw(iv.pv_available_kw)}</dd>
          <dt>Used or exported</dt><dd>{kw(iv.pv_used_kw)}</dd>
          <dt>Curtailed</dt><dd>{kw(iv.pv_available_kw - iv.pv_used_kw)}</dd>
          <dt>Array size</dt><dd>{p.solar.capacity_kwp} kWp</dd>
        </dl>
      )}
      {selected === 'battery' && p.battery && (
        <>
          <dl>
            <dt>Stored</dt><dd>{iv.soc_end_kwh.toFixed(2)} of {p.battery.capacity_kwh} kWh</dd>
            <dt>{iv.charge_kw > 0.005 ? 'Charging' : 'Discharging'}</dt><dd>{kw(iv.charge_kw > 0.005 ? iv.charge_kw : iv.discharge_kw)}</dd>
            <dt>Power limit</dt><dd>{p.battery.max_charge_kw} / {p.battery.max_discharge_kw} kW</dd>
            <dt>Backup reserve</dt><dd>{p.battery.reserve_kwh} kWh</dd>
            <dt>Round trip</dt><dd>{Math.round(p.battery.eta_charge * p.battery.eta_discharge * 100)} %</dd>
            <dt>Wear cost</dt><dd>{(p.battery.wear_eur_per_kwh * 100).toFixed(1)} c per kWh out</dd>
          </dl>
          <p className="why">{why ?? 'Loading the reason…'}</p>
        </>
      )}
      {selected === 'grid' && (
        <dl>
          <dt>{iv.export_kw > 0.005 ? 'Exporting' : 'Importing'}</dt><dd>{kw(iv.export_kw > 0.005 ? iv.export_kw : iv.import_kw)}</dd>
          <dt>Buy price</dt><dd>{(iv.buy_eur_kwh * 100).toFixed(2)} c/kWh</dd>
          <dt>Sell price</dt><dd>{(iv.sell_eur_kwh * 100).toFixed(2)} c/kWh</dd>
          <dt>Day-ahead spot</dt><dd>{iv.price_eur_mwh.toFixed(2)} €/MWh</dd>
          <dt>Fuse limit</dt><dd>{p.grid.import_limit_kw} kW</dd>
        </dl>
      )}
    </aside>
  )
}

// ---------------------------------------------------------------- day result
export function DayResult({ run, stale }: { run: OptimiseResult; stale: boolean }) {
  const order = ['no_battery', 'self_consumption', 'fixed_window', 'cheapest_period', 'optimised']
  const base = run.policies.no_battery.cost_eur
  // headline and table use the same rounded ledger totals so the numbers always agree
  const saved = run.policies.optimised ? base - run.policies.optimised.cost_eur : 0
  return (
    <section className={`panel result${stale ? ' is-stale' : ''}`} aria-label="Result for this day">
      <h2>{fmtDay(run.day_local)}</h2>
      <p className="headline">
        {saved >= 0.005
          ? <>The optimised battery would have cut this day's bill by <b>{eur(saved)}</b>.</>
          : <>A battery would not have saved money on this day after losses and wear.</>}
      </p>
      <table className="policies">
        <caption className="sr-only">Daily cost by battery strategy</caption>
        <thead><tr><th scope="col">Strategy</th><th scope="col">Cost</th><th scope="col">vs none</th></tr></thead>
        <tbody>
          {order.filter((k) => run.policies[k]).map((k) => (
            <tr key={k} className={k === 'optimised' ? 'best' : ''}>
              <th scope="row">{run.policies[k].label}</th>
              <td>{eur(run.policies[k].cost_eur)}</td>
              <td>{k === 'no_battery' ? '—' : eur(base - run.policies[k].cost_eur)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="fine">Simulated on published Finnish day-ahead prices with a synthetic household. Includes VAT, network fee, tax, battery losses and wear.</p>
    </section>
  )
}

// ---------------------------------------------------------------- setup
export type Draft = { day: string; capacity: number; power: number; solar: number; annual: number; heating: Profile['consumption']['heating']; reserve: number }

export function Setup({ draft, setDraft, stale, busy, onRun, minDay, maxDay }: { draft: Draft; setDraft: (d: Draft) => void; stale: boolean; busy: boolean; onRun: () => void; minDay: string; maxDay: string }) {
  const num = (k: keyof Draft) => (e: React.ChangeEvent<HTMLInputElement>) => setDraft({ ...draft, [k]: Number(e.target.value) })
  return (
    <section className="panel setup" aria-label="Scenario setup">
      <h2>This house</h2>
      <label>Day <input type="date" value={draft.day} min={minDay} max={maxDay} onChange={(e) => setDraft({ ...draft, day: e.target.value })} /></label>
      <label>Battery size <output>{draft.capacity ? `${draft.capacity} kWh` : 'none'}</output>
        <input type="range" min={0} max={20} step={1} value={draft.capacity} onChange={num('capacity')} /></label>
      {draft.capacity > 0 && <>
        <label>Battery power <output>{draft.power} kW</output>
          <input type="range" min={1} max={12} step={0.5} value={draft.power} onChange={num('power')} /></label>
        <label>Backup reserve <output>{draft.reserve} kWh</output>
          <input type="range" min={0} max={draft.capacity} step={0.5} value={Math.min(draft.reserve, draft.capacity)} onChange={num('reserve')} /></label>
      </>}
      <label>Solar <output>{draft.solar ? `${draft.solar} kWp` : 'none'}</output>
        <input type="range" min={0} max={15} step={0.5} value={draft.solar} onChange={num('solar')} /></label>
      <label>Yearly use <output>{draft.annual.toLocaleString()} kWh</output>
        <input type="range" min={1500} max={30000} step={500} value={draft.annual} onChange={num('annual')} /></label>
      <label>Heating
        <select value={draft.heating} onChange={(e) => setDraft({ ...draft, heating: e.target.value as Draft['heating'] })}>
          <option value="none">Not electric</option><option value="electric">Direct electric</option><option value="heat_pump">Heat pump</option>
        </select>
      </label>
      <button className="btn primary" onClick={onRun} disabled={busy}>{busy ? 'Solving…' : stale ? 'Run simulation' : 'Simulation is current'}</button>
      {stale && !busy && <p className="small warn" role="status">Settings changed. Results below are from the previous run.</p>}
    </section>
  )
}

// ---------------------------------------------------------------- investment
type Opt = { label: string; capacity: number; power: number; capex: number }
const DEFAULT_OPTS: Opt[] = [
  { label: '5 kWh', capacity: 5, power: 3, capex: 4000 },
  { label: '10 kWh', capacity: 10, power: 5, capex: 6500 },
  { label: '15 kWh', capacity: 15, power: 6, capex: 9000 },
]

export function Invest({ profile, onClose }: { profile: Partial<Profile>; onClose: () => void }) {
  const [opts, setOpts] = useState<Opt[]>(DEFAULT_OPTS)
  const [res, setRes] = useState<InvestResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await api.investments({ ...profile, battery: null }, opts.map((o) => ({
        label: o.label, capex_eur: o.capex,
        battery: { capacity_kwh: o.capacity, max_charge_kw: o.power, max_discharge_kw: o.power, reserve_kwh: Math.min(1, o.capacity) },
      })))
      setRes(r.payload)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="inv-h">
      <div className="sheet-body panel">
        <header className="sheet-head">
          <h2 id="inv-h">Is a battery worth it for this house?</h2>
          <button className="btn ghost" onClick={onClose}>Close</button>
        </header>
        <p className="small">Enter the installed price you were quoted. NORDGRID replays the last 12 months of real Finnish prices for this house, with and without each battery.</p>
        <table className="opts">
          <thead><tr><th scope="col">Option</th><th scope="col">Size kWh</th><th scope="col">Power kW</th><th scope="col">Installed price €</th></tr></thead>
          <tbody>
            {opts.map((o, i) => (
              <tr key={i}>
                <th scope="row">{o.label}</th>
                {(['capacity', 'power', 'capex'] as const).map((k) => (
                  <td key={k}><input type="number" aria-label={`${o.label} ${k}`} value={o[k]} min={0} step={k === 'capex' ? 100 : 0.5}
                    onChange={(e) => setOpts(opts.map((x, j) => j === i ? { ...x, [k]: Number(e.target.value), label: k === 'capacity' ? `${e.target.value} kWh` : x.label } : x))} /></td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <button className="btn primary" onClick={run} disabled={busy}>{busy ? 'Replaying 36 sampled days per option…' : 'Compare options'}</button>
        {err && <p className="warn">{err}</p>}
        {res && (
          <>
            <table className="verdict">
              <thead><tr><th scope="col">Option</th><th scope="col">Saves per year</th><th scope="col">Pays back</th><th scope="col">Value over {res.finance.lifetime_years} years</th><th scope="col">Worth paying up to</th></tr></thead>
              <tbody>
                {res.options.map((o) => {
                  const f = o.by_policy.optimised
                  const rule = o.by_policy.self_consumption
                  return (
                    <tr key={o.label} className={f.npv_eur >= 0 ? 'good' : 'bad'}>
                      <th scope="row">{o.label}<span className="sub">{eur(o.capex_eur, 0)}</span></th>
                      <td>{eur(f.annual_savings_eur, 0)}<span className="sub">{eur(rule.annual_savings_eur, 0)} without smart scheduling</span></td>
                      <td>{f.simple_payback_years ? `${f.simple_payback_years.toFixed(1)} years` : 'Not within lifetime'}</td>
                      <td>{f.npv_eur >= 0 ? '+' : ''}{eur(f.npv_eur, 0)}</td>
                      <td>{eur(f.break_even_capex_eur, 0)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <p className="fine">{res.disclaimer} {res.method.description} Discount rate {res.finance.discount_rate * 100}%. Savings fade 2% a year. Sample {res.method.sample_period.join(' to ')}.
              {res.method.skipped_days_missing_prices.length > 0 && ` ${res.method.skipped_days_missing_prices.length} days skipped for missing prices.`}</p>
          </>
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- lab (continuous evaluation)
export function Lab({ onClose }: { onClose: () => void }) {
  const [b, setB] = useState<BenchResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { api.benchmarks().then((r) => setB(r.payload)).catch((e) => setErr(e.message)) }, [])
  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="lab-h">
      <div className="sheet-body panel">
        <header className="sheet-head">
          <h2 id="lab-h">Forecast benchmark</h2>
          <button className="btn ghost" onClick={onClose}>Close</button>
        </header>
        <p className="small">Every forecast is stored permanently before the auction result is known, then scored when the price is published. Replays of past data and live forecasts are scored separately.</p>
        {err && <p className="warn">{err}</p>}
        {b && (['prospective', 'backtest'] as const).map((t) => (
          <section key={t}>
            <h3>{t === 'prospective' ? 'Live forecasts' : 'Replay of past data'} — Finnish day-ahead price</h3>
            {b.B01[t].models.length === 0 ? (
              <p className="small">No scored forecasts yet. {b.B01[t].pending_predictions} waiting for the published price.</p>
            ) : (
              <table className="board">
                <thead><tr><th scope="col">Model</th><th scope="col">Average error €/MWh</th><th scope="col">RMSE</th><th scope="col">Bias</th><th scope="col">Days</th><th scope="col">Period</th></tr></thead>
                <tbody>{b.B01[t].models.map((m) => (
                  <tr key={m.model}><th scope="row">{m.model}</th><td>{m.mae.toFixed(2)}</td><td>{m.rmse.toFixed(2)}</td><td>{m.bias.toFixed(2)}</td><td>{m.origins}</td>
                    <td>{m.first_target.slice(0, 10)} – {m.last_target.slice(0, 10)}</td></tr>
                ))}</tbody>
              </table>
            )}
          </section>
        ))}
        {b && <p className="fine">Hash chain over {b.chain.checked.toLocaleString()} stored forecasts: {b.chain.ok ? 'intact' : 'BROKEN'}. Demand, wind and imbalance benchmarks start once a Fingrid key is configured.</p>}
      </div>
    </div>
  )
}
