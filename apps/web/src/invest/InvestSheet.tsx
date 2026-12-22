// "Is it worth it": a battery showroom instead of a form. Options are 3D cabinets (lazy-loaded); paper tokens under
// each adjust kWh, kW and the quoted price; the card explains the selected option. The table view holds every number
// as text (accessible equivalent, and the fallback when WebGL is unavailable or the user prefers it).
import { ChevronLeft, ChevronRight, Minus, Plus, Table2, X } from 'lucide-react'
import { lazy, Suspense, useContext, useEffect, useState } from 'react'
import { api, type InvestResult, type Profile } from '../api'
import { eur, fmtDate, num } from '../format'
import { useDialog } from '../components/useDialog'
import { DemoData } from '../demo'
import { bestOf, DEFAULT_OPTS, payloadOf, SOLAR_OPTS, TERMS, towerOf, verdictOf, type Kind, type Opt } from './options'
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
  const [kind, setKind] = useState<Kind>('battery')
  const [sets, setSets] = useState<Record<Kind, Opt[]>>({ battery: DEFAULT_OPTS, solar: SOLAR_OPTS })
  const solar = kind === 'solar', opts = sets[kind]
  const setOpts = (o: Opt[]) => setSets({ ...sets, [kind]: o })
  const [res, setRes] = useState<InvestResult | null>(null)
  const [resFor, setResFor] = useState<string>('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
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
  const box = useDialog<HTMLDivElement>(onClose)

  const key = JSON.stringify(opts)
  const stale = res != null && resFor !== key // results describe other options than the ones on the table
  const edit = (i: number, patch: Partial<Opt>) => setOpts(opts.map((o, j) => {
    if (j !== i) return o
    const n = { ...o, ...patch }
    return { ...n, label: solar ? `${n.solar} kWp` : `${n.capacity} kWh` }
  }))
  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await api.investments({ ...profile, battery: null, ...(solar && profile.solar && { solar: { ...profile.solar, capacity_kwp: 0 } }) }, payloadOf(opts), TERMS[kind])
      setRes(r.payload); setResFor(key)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const change = (k: Kind) => { if (k !== kind) { setKind(k); setRes(null); setErr(null); setFocus(-1) } }
  const live = res && !stale ? res : null
  const towers = opts.map((_, i) => {
    const r = live?.options[i]
    return r ? towerOf(verdictOf(r), r.capex_eur, live!.finance) : null
  })
  const best = live ? bestOf(live.options) : -1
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
        {solar ? <Step label={`panels of option ${i + 1}`} value={`${o.solar}`} unit="kWp"
          onLess={() => edit(i, { solar: Math.max(1, o.solar! - 1) })} onMore={() => edit(i, { solar: Math.min(20, o.solar! + 1) })} /> : <>
        <Step label={`size of option ${i + 1}`} value={`${o.capacity}`} unit="kWh"
          onLess={() => edit(i, { capacity: Math.max(2.5, o.capacity - 2.5) })} onMore={() => edit(i, { capacity: Math.min(30, o.capacity + 2.5) })} />
        <Step label={`power of option ${i + 1}`} value={`${o.power}`} unit="kW"
          onLess={() => edit(i, { power: Math.max(1, o.power - 1) })} onMore={() => edit(i, { power: Math.min(15, o.power + 1) })} /></>}
        <Step label={`installed price of option ${i + 1}`} value={num(o.capex)} unit="€"
          onLess={() => edit(i, { capex: Math.max(500, o.capex - 250) })} onMore={() => edit(i, { capex: Math.min(30000, o.capex + 250) })} />
      </div>
    )
  }

  return (
    <div className="showroom" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label={`Is ${solar ? 'solar' : 'a battery'} worth it for this house?`}>
      {!table && (
        <div className="showroom-stage">
          <Suspense fallback={<p className="stage-loading">Setting up the showroom…</p>}>
            <Invest3D opts={opts} towers={towers} focus={focus} onFocus={(i) => setFocus(narrow && i < 0 ? focus : i)} reducedMotion={reducedMotion} narrow={narrow}>{tokens}</Invest3D>
          </Suspense>
        </div>
      )}

      <Insight question={solar ? 'Are solar panels worth buying?' : 'Is a battery worth buying?'} mode={`Simulation${demo ? ', demo data' : ''}`} insight={investInsight(live, stale, kind)} />
      <div className="showroom-tools">
        {(["battery", "solar"] as const).map((k) => <button key={k} className="tok wide" aria-pressed={kind === k} disabled={busy} onClick={() => change(k)}>{k === 'solar' ? 'Solar panels' : 'Batteries'}</button>)}
        <button className="tok" onClick={() => setTable(!table)} aria-pressed={table} aria-label="Table view"><Table2 size={16} /></button>
        <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
      </div>

      <aside className="receipt invest-card" aria-label="Result for the selected option">
        {!live && <>
          <h3>{stale ? 'Options changed' : 'Not compared yet'}</h3>
          <p className="small">{stale ? 'The piles describe the previous options. Compare again to update them.' : `NORDGRID replays ${demo ? 'synthetic demo' : 'real Finnish'} prices of up to 365 days for this house, with and without each ${solar ? 'set of panels. Power the house cannot use is sold.' : 'battery. It lowers the bill and earns from keeping the grid in balance. The battery never knows the future.'}`}</p>
        </>}
        {selRow && (() => {
          const f = verdictOf(selRow)
          const rule = selRow.by_policy.self_consumption
          return (
            <>
              <h3>{selRow.label}{sel === best && <span className={`badge${f.simple_payback_years == null ? ' loss' : ''}`}>{f.npv_eur >= 0 ? 'best value' : f.simple_payback_years != null ? 'best of these' : 'least loss'}</span>}</h3>
              <p className="total"><span>Saves per year</span><b>{eur(f.annual_savings_eur, 0)}</b></p>
              <dl className="lines">
                {live!.balancing.counted && <>
                  <dt>Lower bills</dt><dd>{eur(f.bill_savings_eur, 0)}</dd>
                  <dt>Grid balancing</dt><dd>{eur(f.balancing_income_eur, 0)}</dd>
                </>}
                <dt>Installed price</dt><dd>{eur(selRow.capex_eur, 0)}</dd>
                <dt>Pays back</dt><dd>{f.simple_payback_years ? `${f.simple_payback_years.toFixed(1)} years` : `Over ${live!.finance.lifetime_years} years`}</dd>
                {live!.balancing.counted && <><dt>…if balancing paid as in 2025</dt><dd>{f.payback_years_if_balancing_paid_as_in_2025 ? `${f.payback_years_if_balancing_paid_as_in_2025.toFixed(1)} years` : `Over ${live!.finance.lifetime_years} years`}</dd></>}
                {live!.balancing.counted && f.simple_payback_years != null && <><dt>…if balancing paid nothing</dt><dd>{f.payback_years_if_balancing_paid_nothing ? `${f.payback_years_if_balancing_paid_nothing.toFixed(1)} years` : `Over ${live!.finance.lifetime_years} years`}</dd></>}
                <dt>Value over {live!.finance.lifetime_years} years</dt><dd className={f.npv_eur >= 0 ? 'pos' : 'neg'}>{f.npv_eur >= 0 ? '+' : ''}{eur(f.npv_eur, 0)}</dd>
                <dt>Worth paying up to</dt><dd>{eur(f.break_even_capex_eur, 0)}</dd>
                {rule && <><dt>Storing solar only</dt><dd>{eur(rule.annual_savings_eur, 0)}/yr</dd></>}
                {solar && <><dt>Produces</dt><dd>{num(selRow.solar.produced_kwh_per_year)} kWh/yr</dd><dt>Used at home</dt><dd>{Math.round((selRow.solar.used_at_home ?? 0) * 100)}%</dd>
                  <dt>New inverter, included</dt><dd>−{eur(selRow.upkeep_eur_per_year, 0)}/yr</dd></>}
                {selRow.by_policy.perfect && <><dt>If it knew the future</dt><dd>{eur(selRow.by_policy.perfect.annual_savings_eur, 0)}/yr</dd></>}
                {!solar && <><dt>Own use, included</dt><dd>−{eur(selRow.own_use_eur_per_year, 0)}/yr</dd></>}
              </dl>
              <p className="fine">{solar ? 'Compared with the same house without panels. Household tax credit not included; it can cover 40% of the installer’s labour.' : live!.balancing.counted ? 'Balancing: the battery stands by for Fingrid’s disturbance reserve. Last year’s prices, less a quarter for the company that sells it. In 2025 this market paid three times as much; it can move again. It takes a battery that qualifies and a contract with such a company, and is not guaranteed.' : 'Income from balancing the grid is not counted: no reserve prices for this period.'}</p>
              <p className="fine">Pile = yearly savings with {((live!.finance.annual_savings_degradation ?? 0) * 100).toLocaleString('en-GB')}% fade a year, not discounted (as the payback figure). "Value" discounts at {(live!.finance.discount_rate * 100).toFixed(0)}%. Click another option to see it.</p>
            </>
          )
        })()}
      </aside>

      <div className="showroom-actions">
        {narrow && !table && (
          <div className="opt-step">
            <button className="tok" aria-label="Previous option" disabled={focus <= 0} onClick={() => setFocus(focus - 1)}><ChevronLeft size={16} /></button>
            <span>{solar ? 'Panels' : 'Battery'} {focus + 1} of {opts.length}</span>
            <button className="tok" aria-label="Next option" disabled={focus >= opts.length - 1} onClick={() => setFocus(focus + 1)}><ChevronRight size={16} /></button>
          </div>
        )}
        <button className="verdict-btn" onClick={run} disabled={busy}>{busy ? 'Replaying the prices day by day…' : stale ? 'Compare again' : 'Compare options'}</button>
        <p className="small">Installed prices are assumptions; use your own quotes. {scenario && ' Your market scenario does not count here: one changed day cannot stand for a year of prices.'}</p>
        {err && <p className="warn" role="alert">{err}</p>}
      </div>

      {table && (
        <section className="showroom-table" aria-label="Options and results as a table">
          <table className="opts">
            <thead><tr><th scope="col">Option</th>{solar ? <th scope="col">Panels kWp</th> : <><th scope="col">Size kWh</th><th scope="col">Power kW</th></>}<th scope="col">Installed price €</th></tr></thead>
            <tbody>
              {opts.map((o, i) => (
                <tr key={i}>
                  <th scope="row">Option {i + 1}</th>
                  {(solar ? ['solar', 'capex'] as const : ['capacity', 'power', 'capex'] as const).map((k) => (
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
                  const f = verdictOf(o)
                  return (
                    <tr key={o.label} className={f.npv_eur >= 0 ? 'good' : 'bad'}>
                      <th scope="row">{o.label}<span className="sub">{eur(o.capex_eur, 0)}</span></th>
                      <td>{eur(f.annual_savings_eur, 0)}{live.balancing.counted && <span className="sub">{eur(f.balancing_income_eur, 0)} of it from balancing the grid</span>}{o.by_policy.self_consumption && <span className="sub">{eur(o.by_policy.self_consumption.annual_savings_eur, 0)} storing own solar only</span>}</td>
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
        <p className="showroom-fine"><b>{live.method.days >= 350 ? 'Every day of the last year.' : `Only ${live.method.days} days of prices, scaled up to a year.`}</b> {live.disclaimer} Period {live.method.sample_period.map(fmtDate).join(' to ')}.
          {live.method.skipped_days_missing_prices.length > 0 && ` ${live.method.skipped_days_missing_prices.length} day${live.method.skipped_days_missing_prices.length > 1 ? 's' : ''} skipped for missing prices.`}</p>
      )}
    </div>
  )
}
