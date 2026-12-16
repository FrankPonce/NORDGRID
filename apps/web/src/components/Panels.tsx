import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import { api, type BenchResult, type Briefing, type InvestResult, type Profile } from '../api'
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
  const [job, setJob] = useState<{ id: string; progress: number } | null>(null)
  const poll = useRef<number | null>(null)
  useEffect(() => () => { if (poll.current) window.clearInterval(poll.current) }, [])
  const payloadOpts = () => opts.map((o) => ({
    label: o.label, capex_eur: o.capex,
    battery: { capacity_kwh: o.capacity, max_charge_kw: o.power, max_discharge_kw: o.power, reserve_kwh: Math.min(1, o.capacity) },
  }))
  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await api.investments({ ...profile, battery: null }, payloadOpts())
      setRes(r.payload)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const fullYear = async () => {
    setErr(null)
    try {
      const j = (await api.startFullYear({ ...profile, battery: null }, payloadOpts())).payload
      setJob({ id: j.job_id, progress: 0 })
      poll.current = window.setInterval(async () => {
        try {
          const s = (await api.job(j.job_id)).payload
          if (s.status === 'done' && s.result) { setRes(s.result); setJob(null) }
          else if (s.status === 'running' || s.status === 'queued') { setJob({ id: j.job_id, progress: s.progress }); return }
          else { setJob(null); setErr(s.status === 'cancelled' ? 'Full-year replay cancelled.' : `Full-year replay failed: ${typeof s.error === 'string' ? s.error : s.error?.message ?? s.status}`) }
          if (poll.current) window.clearInterval(poll.current)
        } catch (e) { setErr((e as Error).message) }
      }, 1500)
    } catch (e) { setErr((e as Error).message) }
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
        {err && <p className="warn" role="alert">{err}</p>}
        {res && !job && res.method.id !== 'full_year_v1' && (
          <p className="small">These figures come from 36 sampled days. <button className="linklike-ink" onClick={fullYear}>Replay every day of the last year</button> for the exact figure (about a minute per option).</p>
        )}
        {job && (
          <div className="job" role="status" aria-live="polite">
            <span>Replaying the last 365 days… {Math.round(job.progress * 100)}%</span>
            <progress max={1} value={job.progress} />
            <button className="linklike-ink" onClick={() => api.cancelJob(job.id)}>Cancel</button>
          </div>
        )}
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
            <p className="fine"><b>{res.method.id === 'full_year_v1' ? 'Full-year replay.' : 'Sampled estimate.'}</b> {res.disclaimer} {res.method.description} Discount rate {res.finance.discount_rate * 100}%. Savings fade 2% a year. Sample {res.method.sample_period.join(' to ')}.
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
        {err && <p className="warn" role="alert">{err}</p>}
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

// ---------------------------------------------------------------- market brief (fact-checked)
function Markdown({ text }: { text: string }) {
  // tiny renderer for the briefing's own markdown subset: headings, bullet lists, bold, italics
  const inline = (t: string) => t.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((p, i) =>
    p.startsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : p.startsWith('_') && p.endsWith('_') ? <em key={i}>{p.slice(1, -1)}</em> : p)
  const blocks: React.ReactNode[] = []
  let list: string[] = []
  const flush = () => { if (list.length) { blocks.push(<ul key={blocks.length}>{list.map((l, i) => <li key={i}>{inline(l)}</li>)}</ul>); list = [] } }
  for (const line of text.split('\n')) {
    if (line.startsWith('- ')) { list.push(line.slice(2)); continue }
    flush()
    if (line.startsWith('# ')) continue // the sheet header shows the title
    else if (line.startsWith('## ')) blocks.push(<h3 key={blocks.length}>{line.slice(3)}</h3>)
    else if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line)}</p>)
  }
  flush()
  return <>{blocks}</>
}

export function Brief({ onClose }: { onClose: () => void }) {
  const [b, setB] = useState<Briefing | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [day, setDay] = useState<string | undefined>(undefined)
  useEffect(() => { setB(null); api.briefing(day).then((r) => setB(r.payload)).catch((e) => setErr(e.message)) }, [day])
  const shift = (n: number) => {
    const base = new Date(`${b?.delivery_day ?? new Date().toISOString().slice(0, 10)}T12:00:00Z`)
    base.setUTCDate(base.getUTCDate() + n)
    setDay(base.toISOString().slice(0, 10))
  }
  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="brief-h">
      <div className="sheet-body brief">
        <header className="sheet-head">
          <h2 id="brief-h">Market brief{b ? `, ${b.delivery_day}` : ''}</h2>
          <span className="brief-nav">
            <button className="tok" onClick={() => shift(-1)} aria-label="Previous day"><ChevronLeft size={16} /></button>
            <button className="tok" onClick={() => shift(1)} aria-label="Next day"><ChevronRight size={16} /></button>
            <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
          </span>
        </header>
        {err && <p className="warn" role="alert">{err}</p>}
        {!b && !err && <p className="small">Gathering the facts…</p>}
        {b && <Markdown text={b.text_markdown} />}
        {b && (
          <details className="facts">
            <summary>{b.facts.length} structured facts behind this text</summary>
            <table>
              <thead><tr><th scope="col">Fact</th><th scope="col">Value</th><th scope="col">Status</th><th scope="col">Source</th></tr></thead>
              <tbody>{b.facts.map((f) => (
                <tr key={f.id}><th scope="row">{f.label}</th><td>{String(f.value)} {f.unit !== 'count' ? f.unit : ''}</td><td>{f.status}</td><td>{f.source}</td></tr>
              ))}</tbody>
            </table>
          </details>
        )}
      </div>
    </div>
  )
}
