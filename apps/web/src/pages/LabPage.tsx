// The research lab (#lab): every question we tested, how, what came out, and what it does not show.
// All sentences are built from the numbers in the response, so the page cannot claim more than the result files do.
import { useContext, useEffect, useState } from 'react'
import { api, type BenchResult, type LabExperiment, type LabResult, type LabRow, type RangeRow } from '../api'
import { DemoData } from '../demo'
import { Bars, Interval, Lines } from '../charts'
import { eur, fmtDate, num } from '../format'
import './pages.css'

const NAME: Record<string, string> = {
  fundamental_v2: 'Market model', fundamental_v1: 'Market model, first version', naive_1d: 'Same as yesterday', naive_7d: 'Same as a week ago', mean_7d: 'Average of last week', naive: 'Same as last week',
  lightgbm_resid_tso: 'Boosted trees correcting Fingrid', fingrid_tso: 'Fingrid’s own forecast', 'lightgbm+tso': 'Boosted trees, Fingrid as an input',
  lightgbm_resid_level: 'Boosted trees correcting last week', ridge: 'Linear regression', lightgbm: 'Boosted trees', 'lightgbm+solar_da': 'Boosted trees with Fingrid’s solar forecast',
  gru: 'GRU network', cfc: 'Liquid network (CfC)', 'gru+cfc+lightgbm': 'Average of the three',
  chp_district_heat_mw: 'CHP, district heat', chp_industry_mw: 'CHP, industry', reserve_small_mw: 'Small-scale and reserve', other_mw: 'Other production',
  'import SE1': 'Import, northern Sweden', 'import SE3': 'Import, central Sweden', 'import EE': 'Import, Estonia', 'import NO': 'Import, Norway', 'import NO4': 'Import, Norway',
}
const nm = (k: string) => NAME[k] ?? k.charAt(0).toUpperCase() + k.slice(1)
const POLICY: [string, string][] = [
  ['self_consumption', 'Store own solar only'], ['fixed_window', 'Same hours every day'], ['cheapest_period', 'Charge in the cheapest hours'], ['daily_plan', 'Plan once a day'],
  ['mpc_known', 'Replan hourly, known prices'], ['mpc_extended', 'Replan hourly, guess beyond'], ['mpc_scenarios', 'Replan hourly, several futures'],
]
const HOME: Record<string, string> = { solar_house: 'House with solar', heat_pump_house: 'House with a heat pump, no solar' }
const VERDICT = { better: 'Yes', worse: 'No', undecided: 'Too close to call', unknown: 'No answer yet' } as const
const digitsOf = (e: LabExperiment) => (e.id === 'solar' ? 3 : e.id === 'price' || e.id === 'market' ? 1 : 0)
const unitOf = (e: LabExperiment) => (e.id === 'solar' ? 'kWh' : e.id === 'price' || e.id === 'market' ? '€/MWh' : e.id === 'emissions' ? 'g/kWh' : 'MW')
const pct = (v: number) => `${Math.round(v * 100)} %`
const plain = (rows: LabExperiment['rows']) => (rows ?? []) as LabRow[]

/** Share of the best possible saving, averaged over the homes. */
function shares(e: LabExperiment): Record<string, number> {
  const homes = Object.values(e.homes ?? {})
  return Object.fromEntries(POLICY.map(([k]) => [k, homes.reduce((a, h) => a + (h.policies[k]?.share_of_perfect ?? 0), 0) / Math.max(1, homes.length)]))
}

function answer(e: LabExperiment): string {
  const v = Object.fromEntries(plain(e.rows).map((r) => [r.model, r.value]))
  const d = digitsOf(e), u = unitOf(e)
  if (e.id === 'price') return `The market model misses by ${num(v.fundamental_v2, d)} ${u} on average, yesterday’s price by ${num(v.naive_1d, d)}.`
  if (e.id === 'demand' && e.deployed) return `Our model misses by ${num(v[e.deployed])} MW, Fingrid by ${num(v.fingrid_tso)} MW. ${e.verdict === 'undecided' ? 'The difference could be chance.' : ''}`
  if (e.id === 'neural' && e.difference) return `The best network is ${num(Math.abs(e.difference.mean), 1)} MW ${e.difference.mean > 0 ? 'worse' : 'better'} than the trees${e.verdict === 'undecided' ? ', well within chance. We kept the trees, which are simpler.' : '.'}`
  if (e.id === 'ranges') { const r = (e.rows as RangeRow[])[0]; return `They were not: our 80 % ranges held ${pct(r.raw)} of the time. After calibration they hold ${pct(r.validation)}, and are ${num(100 * (r.width_validation / r.width_raw - 1))} % wider.` }
  if (e.id === 'battery') {
    const s = shares(e), sun = e.homes?.solar_house?.policies
    const simple = sun && sun.self_consumption.saving_eur > sun.daily_plan.saving_eur ? ` In the house with solar, simply storing its own solar beat planning once a day.` : ''
    return `Replanning every hour keeps ${pct(Math.max(s.mpc_known, s.mpc_extended, s.mpc_scenarios))} of what perfect knowledge would save, planning once a day ${pct(s.daily_plan)}.${simple}`
  }
  if (e.id === 'market') return `It misses the real price by ${num(v['market model'], d)} ${u}. Using northern Sweden’s price instead misses by ${num(v['price of northern Sweden (SE1)'], d)}.`
  if (e.id === 'solar' && e.deployed) return `We miss by ${num(v[e.deployed], d)} kWh per site and hour, repeating last week by ${num(v.naive, d)}.`
  if (e.id === 'emissions' && e.check) return `Fingrid publishes one total. We worked out the factor of each source; together they reproduce the total within ${num(e.check.mae_g_per_kwh_check, 1)} g/kWh.`
  return ''
}

function Evidence({ e }: { e: LabExperiment }) {
  const d = digitsOf(e), u = unitOf(e)
  if (e.id === 'ranges') {
    const rows = e.rows as RangeRow[]
    return (
      <table><thead><tr><th scope="col">Model</th><th scope="col">Before</th><th scope="col">Calibrated once</th><th scope="col">Calibrated on the last 56 days</th><th scope="col">Width before and after</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.model}><th scope="row">{nm(r.model)}</th><td>{pct(r.raw)}</td><td><b>{pct(r.validation)}</b></td><td>{pct(r.rolling)}</td><td>{num(r.width_raw)} → {num(r.width_validation)} MW</td></tr>)}</tbody></table>
    )
  }
  if (e.id === 'battery') return (
    <>
      {Object.entries(e.homes ?? {}).map(([h, r]) => (
        <div key={h}>
          <h4>{HOME[h] ?? nm(h.replaceAll('_', ' '))}</h4>
          <Bars unit={`€ of ${num(r.policies.perfect?.saving_eur ?? 0)} possible`} max={r.policies.perfect?.saving_eur}
            rows={POLICY.filter(([k]) => r.policies[k]).map(([k, l]) => ({ label: l, value: r.policies[k].saving_eur, own: r.policies[k].saving_eur === Math.max(...POLICY.map(([q]) => r.policies[q]?.saving_eur ?? 0)), note: r.policies[k].saving_ci95_eur[0] <= 0 ? 'could be nothing at all: the 95 % interval includes zero' : undefined }))} />
        </div>
      ))}
      {e.sensitivity && <details><summary>How the result changes with battery size, losses and wear</summary>
        <table><thead><tr><th scope="col">Size</th><th scope="col">Round trip</th><th scope="col">Wear per kWh</th><th scope="col">Saving</th></tr></thead>
          <tbody>{e.sensitivity.map((s, i) => <tr key={i}><td>{num(s.capacity_kwh)} kWh</td><td>{pct(s.round_trip)}</td><td>{num(100 * s.wear_eur_per_kwh)} c</td><td>{eur(s.saving_eur, 0)}</td></tr>)}</tbody></table></details>}
    </>
  )
  const own = e.id === 'price' ? 'fundamental_v2' : e.id === 'market' ? 'market model' : e.id === 'neural' ? 'lightgbm' : e.deployed
  const months = e.by_month && Object.entries(e.by_month).filter(([k]) => /^\d{4}-\d{2}$/.test(k))
  return (
    <>
      <Bars unit={u} digits={d} rows={plain(e.rows).map((r) => ({ label: nm(r.model), value: r.value, own: r.model === own,
        note: r.parameters ? `${num(r.parameters)} parameters; three runs gave ${r.seeds?.map((s) => num(s)).join(', ')}` : undefined }))} />
      {e.difference && <Interval mean={e.difference.mean} ci={e.difference.ci95} unit={u} digits={e.id === 'solar' ? 3 : 1}
        good={e.id === 'neural' ? 'network better' : 'our model better'} bad={`${nm(e.difference.against === 'FI=SE1' ? 'price of northern Sweden' : e.difference.against)} better`} />}
      {months && months.length > 1 && e.deployed && <Lines label="Average error by month, our model and Fingrid" unit="MW" labels={months.map(([m]) => new Date(`${m}-15T12:00:00Z`).toLocaleDateString('en-GB', { month: 'short' }))} ticks={12}
        series={[{ label: 'Our model', values: months.map(([, r]) => r[e.deployed!]), color: 'var(--price)' }, { label: 'Fingrid', values: months.map(([, r]) => r.fingrid_tso), color: 'var(--text-3)', dash: true }]} />}
      {e.check && <p className="small">Check on 2026: the estimate averages {num(e.check.estimate_mean_check, 1)} g/kWh, Fingrid published {num(e.check.published_mean_check, 1)}. R² {e.check.r2_check.toFixed(3)}.</p>}
    </>
  )
}

function LiveRecord() {
  const [b, setB] = useState<BenchResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { let live = true; api.benchmarks().then((r) => live && setB(r.payload)).catch((e) => live && setErr(e.message)); return () => { live = false } }, [])
  if (err) return <p className="warn" role="alert">{err}</p>
  if (!b) return <p className="small" role="status">Checking every stored forecast against its tamper seal. This takes a few seconds…</p>
  return (
    <>
      {([['B01', 'Day-ahead electricity price', '€/MWh', 2], ['B03', 'Finnish electricity demand', 'MW', 0]] as const).map(([id, title, unit, dp]) => b[id] && (
        <div key={id}>
          <h4>{title}</h4>
          {(['prospective', 'backtest'] as const).map((k) => { const t = b[id]![k]; return t.models.length === 0
            ? <p key={k} className="small">{k === 'prospective' ? `Live forecasts: none scored yet, ${t.pending_predictions} waiting for the outcome.` : 'Replay of past data: none stored.'}</p>
            : <div className="table-scroll" key={k} tabIndex={0} role="region" aria-label={`${title}, ${k === 'prospective' ? 'live forecasts' : 'replay'}`}><table className="board">
              <caption>{k === 'prospective' ? 'Live forecasts' : 'Replay of past data'}</caption>
              <thead><tr><th scope="col">Model</th><th scope="col">Average error {unit}</th><th scope="col">RMSE</th><th scope="col">Bias</th><th scope="col">Days</th><th scope="col">Period</th></tr></thead>
              <tbody>{t.models.map((m) => <tr key={`${m.model}${m.model_version}`}><th scope="row">{nm(m.model)}</th><td>{m.mae.toFixed(dp)}</td><td>{m.rmse.toFixed(dp)}</td><td>{num(m.bias, dp)}</td><td>{m.origins}</td><td>{fmtDate(m.first_target.slice(0, 10))} to {fmtDate(m.last_target.slice(0, 10))}</td></tr>)}</tbody></table></div> })}
        </div>
      ))}
      <p className="fine">Hash chain over {num(b.chain.checked)} stored forecasts: {b.chain.ok ? 'intact' : 'BROKEN'}.</p>
    </>
  )
}

export default function LabPage() {
  const demo = useContext(DemoData)
  const [lab, setLab] = useState<LabResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { let live = true; api.lab().then((r) => live && setLab(r.payload)).catch((e) => live && setErr(e.message)); return () => { live = false } }, [])
  const judged = lab?.experiments.filter((e) => e.verdict && e.verdict !== 'unknown') ?? []
  const count = (v: string) => judged.filter((e) => e.verdict === v).length
  return (
    <main className="page">
      <header className="page-head">
        <p className="question">How well can we predict the energy system?</p>
        <h1>{lab ? <>Our models clearly beat the alternative in <em>{count('better')} of {judged.length}</em> tests. {count('undecided') > 0 && <>{count('undecided')} {count('undecided') === 1 ? 'is' : 'are'} too close to call{count('worse') ? `, ${count('worse')} lost` : ''}.</>}</> : 'Loading the results…'}</h1>
        <p className="page-lede">Each question below was tested on data the model had never seen, against the simplest thing that could work. The failed and undecided ones stay here.</p>
        {demo && <p className="fine">The results on this page are real: they were computed on published market and grid data. Only the live record further down is empty, because this demo server runs on made-up data and makes no live forecasts.</p>}
      </header>
      {err && <p className="warn" role="alert">{err}</p>}
      {lab && <>
        <ol className="lab-index">
          {lab.experiments.map((e) => (
            <li key={e.id}><button onClick={() => { const el = document.getElementById(`lab-${e.id}`); el?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); el?.focus({ preventScroll: true }) }}>
              <b>{e.question}</b><span>{answer(e)}</span>{e.verdict && <em className={`verdict-word ${e.verdict}`}>{VERDICT[e.verdict]}</em>}
            </button></li>
          ))}
        </ol>
        {lab.experiments.map((e) => (
          <section key={e.id} id={`lab-${e.id}`} tabIndex={-1} className="page-section experiment">
            <div className="exp-text">
              <h2>{e.question}</h2>
              <p>{answer(e)}</p>
              <dl className="meta">
                <dt>Method</dt><dd>{e.protocol}</dd>
                <dt>Period</dt><dd>{e.period}</dd>
                <dt>Limits</dt><dd>{e.caveats.join(' ')}</dd>
                <dt>Repeat it</dt><dd><code>{e.command}</code></dd>
              </dl>
            </div>
            <div className="exp-data"><h3>{e.metric}</h3><Evidence e={e} /></div>
          </section>
        ))}
        <section className="page-section">
          <h2>The live record</h2>
          <p>Replays can flatter a model, so every day’s forecasts are also stored before the outcome is known. They cannot be changed afterwards, and they are scored when the outcome is published.</p>
          <LiveRecord />
        </section>
        <section className="page-section">
          <h2>What is inside the models</h2>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Models"><table className="models">
            <thead><tr><th scope="col">Model</th><th scope="col">Predicts</th><th scope="col">How it works</th><th scope="col">What it sees</th></tr></thead>
            <tbody>{lab.models.map((m) => <tr key={m.id}><th scope="row">{m.name}<small>{m.role}</small></th><td>{m.task}</td><td>{m.structure}</td><td>{m.inputs}</td></tr>)}</tbody>
          </table></div>
        </section>
        <section className="page-section two">
          <div><h2>Rules we follow</h2><ul className="plain">{lab.rules.map((r) => <li key={r}>{r}</li>)}</ul></div>
          <div><h2>What we cannot show yet</h2><ul className="plain">{lab.limits.map((r) => <li key={r}>{r}</li>)}</ul></div>
        </section>
      </>}
    </main>
  )
}
