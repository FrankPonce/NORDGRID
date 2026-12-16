import { useEffect, useState } from 'react'
import { X } from 'lucide-react'
import { api, type BenchResult, type InvestResult, type Profile } from '../api'
import { eur } from '../format'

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
      <div className="sheet-body">
        <header className="sheet-head">
          <h2 id="inv-h">Is a battery worth it for this house?</h2>
          <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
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
        <button className="verdict-btn" onClick={run} disabled={busy}>{busy ? 'Replaying 36 sampled days per option…' : 'Compare options'}</button>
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
      <div className="sheet-body">
        <header className="sheet-head">
          <h2 id="lab-h">Forecast benchmark</h2>
          <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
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
