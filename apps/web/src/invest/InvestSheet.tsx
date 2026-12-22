// "Is it worth it": a battery showroom instead of a form. Options are 3D cabinets (lazy-loaded); paper tokens under
// each adjust kWh, kW and the quoted price; the card explains the selected option. The table view holds every number
// as text (accessible equivalent, and the fallback when WebGL is unavailable or the user prefers it).
import { ChevronLeft, ChevronRight, Minus, Plus, Table2, X } from 'lucide-react'
import { lazy, Suspense, useContext, useEffect, useRef, useState } from 'react'
import { api, type InvestResult, type Profile } from '../api'
import { eur, fmtDate, num } from '../format'
import { useDialog } from '../components/useDialog'
import { DemoData } from '../demo'
import { DEFAULT_OPTS, towerOf, type Opt } from './options'
import { Insight, investInsight } from '../insight'

const Invest3D = lazy(() => import('./Invest3D'))

function Step({ label, value, unit, onLess, onMore }: { label: string; value: string; unit: string; onLess: () => void; onMore: () => void }) {
  return (
    <div className="mini-token" role="group" aria-label={label}>
      <button onClick={onLess} aria-label={`Less ${label}`}><Minus size={12} strokeWidth={2.4} /></button>
      <output>{value}<small>{unit}</small></output>
      <button onClick={onMore} aria-label={`More ${label}`}><Plus size={12} strokeWidth={2.4} /></button>
    </div>
  )
}

export default function InvestSheet({ profile, scenario, onClose, reducedMotion }: { profile: Partial<Profile>; /** a market scenario is set: it does not reach this page */ scenario: boolean; onClose: () => void; reducedMotion: boolean }) {
  const demo = useContext(DemoData)
  const [opts, setOpts] = useState<Opt[]>(DEFAULT_OPTS)
  const [res, setRes] = useState<InvestResult | null>(null)
  const [resFor, setResFor] = useState<string>('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [job, setJob] = useState<{ id: string; progress: number } | null>(null)
  // Up to small laptop windows, one battery at a time (arrows step between them); wider windows show all three.
  const [narrow, setNarrow] = useState(() => window.matchMedia('(max-width: 1100px)').matches)
  useEffect(() => {
    const m = window.matchMedia('(max-width: 1100px)')
    const on = () => setNarrow(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [])
  const [pick, setFocus] = useState(-1)
  const focus = narrow && pick < 0 ? 0 : pick
  const [table, setTable] = useState(() => !('WebGLRenderingContext' in window))
  const poll = useRef<number | null>(null)
  useEffect(() => () => { if (poll.current) window.clearInterval(poll.current) }, [])
  const box = useDialog<HTMLDivElement>(onClose)

  const key = JSON.stringify(opts)
  const stale = res != null && resFor !== key // results describe other options than the ones on the table
  const payloadOpts = () => opts.map((o) => ({
    label: o.label, capex_eur: o.capex,
    battery: { capacity_kwh: o.capacity, max_charge_kw: o.power, max_discharge_kw: o.power, reserve_kwh: Math.min(1, o.capacity) },
  }))
  const edit = (i: number, patch: Partial<Opt>) => setOpts(opts.map((o, j) => {
    if (j !== i) return o
    const n = { ...o, ...patch }
    return { ...n, label: `${n.capacity} kWh` }
  }))
  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await api.investments({ ...profile, battery: null }, payloadOpts())
      setRes(r.payload); setResFor(key)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const fullYear = async () => {
    setErr(null)
    const forKey = key
    try {
      const j = (await api.startFullYear({ ...profile, battery: null }, payloadOpts())).payload
      setJob({ id: j.job_id, progress: 0 })
      poll.current = window.setInterval(async () => {
        try {
          const s = (await api.job(j.job_id)).payload
          if (s.status === 'done' && s.result) { setRes(s.result); setResFor(forKey); setJob(null) }
          else if (s.status === 'running' || s.status === 'queued') { setJob({ id: j.job_id, progress: s.progress }); return }
          else { setJob(null); setErr(s.status === 'cancelled' ? 'Full-year replay cancelled.' : `Full-year replay failed: ${typeof s.error === 'string' ? s.error : s.error?.message ?? s.status}`) }
          if (poll.current) window.clearInterval(poll.current)
        } catch (e) { setErr((e as Error).message) }
      }, 1500)
    } catch (e) { setErr((e as Error).message) }
  }

  const live = res && !stale ? res : null
  const towers = opts.map((_, i) => {
    const r = live?.options[i]
    return r ? towerOf(r.by_policy.optimised, r.capex_eur, live!.finance) : null
  })
  const best = live ? live.options.reduce((b, o, i) => (o.by_policy.optimised.npv_eur > live.options[b].by_policy.optimised.npv_eur ? i : b), 0) : -1
  const sel = focus >= 0 ? focus : best
  const selRow = live && sel >= 0 ? live.options[sel] : null

  const tokens = (i: number) => {
    const o = opts[i]
    const tw = towers[i]
    return (
      <div className={`opt-tokens${focus === i ? ' is-selected' : ''}`}>
        {tw && (
          <div className={`verdict-flag ${tw.payback != null ? 'good' : 'bad'}`}>
            {tw.payback != null
              ? <><b>Pays for itself in {tw.payback.toFixed(1)} years</b><span>the pile holds {tw.years.length} years of savings</span></>
              : <><b>Doesn't pay back in {tw.years.length} years</b><span>{tw.beyond != null ? `at this rate it would take ${Math.ceil(tw.beyond)} years` : 'not even in 60 years at this rate'}</span></>}
          </div>
        )}
        <Step label={`size of option ${i + 1}`} value={`${o.capacity}`} unit="kWh"
          onLess={() => edit(i, { capacity: Math.max(2.5, o.capacity - 2.5) })} onMore={() => edit(i, { capacity: Math.min(30, o.capacity + 2.5) })} />
        <Step label={`power of option ${i + 1}`} value={`${o.power}`} unit="kW"
          onLess={() => edit(i, { power: Math.max(1, o.power - 1) })} onMore={() => edit(i, { power: Math.min(15, o.power + 1) })} />
        <Step label={`installed price of option ${i + 1}`} value={num(o.capex)} unit="€"
          onLess={() => edit(i, { capex: Math.max(500, o.capex - 250) })} onMore={() => edit(i, { capex: Math.min(30000, o.capex + 250) })} />
      </div>
    )
  }

  return (
    <div className="showroom" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Is a battery worth it for this house?">
      {!table && (
        <div className="showroom-stage">
          <Suspense fallback={<p className="stage-loading">Setting up the showroom…</p>}>
            <Invest3D opts={opts} towers={towers} focus={focus} onFocus={(i) => setFocus(narrow && i < 0 ? focus : i)} reducedMotion={reducedMotion} narrow={narrow}>{tokens}</Invest3D>
          </Suspense>
        </div>
      )}

      <Insight question="Is a battery worth buying?" mode={`Simulation${demo ? ', demo data' : ''}`} insight={investInsight(live, stale)} />
      <div className="showroom-tools">
        <button className="tok" onClick={() => setTable(!table)} aria-pressed={table} aria-label="Table view"><Table2 size={16} /></button>
        <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
      </div>

      <aside className="receipt invest-card" aria-label="Result for the selected battery">
        {!live && <>
          <h3>{stale ? 'Options changed' : 'Not compared yet'}</h3>
          <p className="small">{stale ? 'The piles describe the previous options. Compare again to update them.' : `NORDGRID replays ${demo ? 'synthetic demo' : 'real Finnish'} prices from the last 12 months for this house, with and without each battery.`}</p>
        </>}
        {selRow && (() => {
          const f = selRow.by_policy.optimised
          const rule = selRow.by_policy.self_consumption
          return (
            <>
              <h3>{selRow.label}{sel === best && <span className={`badge${selRow.by_policy.optimised.npv_eur < 0 ? ' loss' : ''}`}>{selRow.by_policy.optimised.npv_eur < 0 ? 'least loss' : 'best value'}</span>}</h3>
              <p className="total"><span>Saves per year</span><b>{eur(f.annual_savings_eur, 0)}</b></p>
              <dl className="lines">
                <dt>Installed price</dt><dd>{eur(selRow.capex_eur, 0)}</dd>
                <dt>Pays back</dt><dd>{f.simple_payback_years ? `${f.simple_payback_years.toFixed(1)} years` : 'Not within lifetime'}</dd>
                <dt>Value over {live!.finance.lifetime_years} years</dt><dd className={f.npv_eur >= 0 ? 'pos' : 'neg'}>{f.npv_eur >= 0 ? '+' : ''}{eur(f.npv_eur, 0)}</dd>
                <dt>Worth paying up to</dt><dd>{eur(f.break_even_capex_eur, 0)}</dd>
                <dt>Without smart scheduling</dt><dd>{eur(rule.annual_savings_eur, 0)}/yr</dd>
              </dl>
              <p className="fine">Pile = yearly savings with {((live!.finance.annual_savings_degradation ?? 0) * 100).toFixed(0)}% capacity fade a year, not discounted (as the payback figure). "Value" discounts at {(live!.finance.discount_rate * 100).toFixed(0)}%. Click another battery to see it.</p>
            </>
          )
        })()}
      </aside>

      <div className="showroom-actions">
        {narrow && !table && (
          <div className="opt-step">
            <button className="tok" aria-label="Previous battery" disabled={focus <= 0} onClick={() => setFocus(focus - 1)}><ChevronLeft size={16} /></button>
            <span>Battery {focus + 1} of {opts.length}</span>
            <button className="tok" aria-label="Next battery" disabled={focus >= opts.length - 1} onClick={() => setFocus(focus + 1)}><ChevronRight size={16} /></button>
          </div>
        )}
        <button className="verdict-btn" onClick={run} disabled={busy}>{busy ? 'Replaying 36 sampled days per option…' : stale ? 'Compare again' : 'Compare options'}</button>
        <p className="small">Installed prices are assumptions; change them to the quotes you were given.{scenario && ' Your market scenario does not count here: one changed day cannot stand for a year of prices.'}</p>
        {err && <p className="warn" role="alert">{err}</p>}
        {live && !job && live.method.id !== 'full_year_v1' && (
          <p className="small">Sampled from 36 days. <button className="linklike" onClick={fullYear}>Replay every day of the last year</button> for the exact figure (about a minute per option).</p>
        )}
        {job && (
          <div className="job" role="status" aria-live="polite">
            <span>Replaying the last 365 days… {Math.round(job.progress * 100)}%</span>
            <progress max={1} value={job.progress} />
            <button className="linklike" onClick={() => api.cancelJob(job.id)}>Cancel</button>
          </div>
        )}
      </div>

      {table && (
        <section className="showroom-table" aria-label="Options and results as a table">
          <table className="opts">
            <thead><tr><th scope="col">Option</th><th scope="col">Size kWh</th><th scope="col">Power kW</th><th scope="col">Installed price €</th></tr></thead>
            <tbody>
              {opts.map((o, i) => (
                <tr key={i}>
                  <th scope="row">Option {i + 1}</th>
                  {(['capacity', 'power', 'capex'] as const).map((k) => (
                    <td key={k}><input type="number" aria-label={`Option ${i + 1} ${k}`} value={o[k]} min={0} step={k === 'capex' ? 100 : 0.5}
                      onChange={(e) => edit(i, { [k]: Number(e.target.value) })} /></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {live && (
            <table className="verdict">
              <thead><tr><th scope="col">Option</th><th scope="col">Saves per year</th><th scope="col">Pays back</th><th scope="col">Value over {live.finance.lifetime_years} years</th><th scope="col">Worth paying up to</th></tr></thead>
              <tbody>
                {live.options.map((o) => {
                  const f = o.by_policy.optimised
                  return (
                    <tr key={o.label} className={f.npv_eur >= 0 ? 'good' : 'bad'}>
                      <th scope="row">{o.label}<span className="sub">{eur(o.capex_eur, 0)}</span></th>
                      <td>{eur(f.annual_savings_eur, 0)}<span className="sub">{eur(o.by_policy.self_consumption.annual_savings_eur, 0)} without smart scheduling</span></td>
                      <td>{f.simple_payback_years ? `${f.simple_payback_years.toFixed(1)} years` : 'Not within lifetime'}</td>
                      <td>{f.npv_eur >= 0 ? '+' : ''}{eur(f.npv_eur, 0)}</td>
                      <td>{eur(f.break_even_capex_eur, 0)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </section>
      )}
      {live && (
        <p className="showroom-fine"><b>{live.method.id === 'full_year_v1' ? 'Full-year replay.' : 'Sampled estimate.'}</b> {live.disclaimer} Sample {live.method.sample_period.map(fmtDate).join(' to ')}.
          {live.method.skipped_days_missing_prices.length > 0 && ` ${live.method.skipped_days_missing_prices.length} days skipped for missing prices.`}</p>
      )}
    </div>
  )
}
