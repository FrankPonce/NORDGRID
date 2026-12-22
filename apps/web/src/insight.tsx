// Insight strips: every surface opens with the decision it supports (plain language), the analyst detail beneath.
// Each line is derived from data already on screen — the solver run, the market scene, the forecast, the
// investment comparison — never invented. Pure functions so tests can check the wording against the numbers.
import { verdictOf, type Kind } from './invest/options'
import { eur, fmtDate, num as n0 } from './format'
import type { GridForecast, InvestResult, MarketScene, OptimiseResult } from './api'

export type Insight = { headline: React.ReactNode; detail: string[]; prose?: boolean }

/** `question` is what the screen exists to answer; it stays put while the finding below it changes. */
export function Insight({ insight, question, mode }: { insight: Insight | null; question: string; /** named here only where the masthead is covered */ mode?: string }) {
  return (
    <header className="insight">
      <p className="question">{question}{mode && <span className="mode-tag">{mode}</span>}</p>
      <div aria-live="polite">
      {insight && <h1>{insight.headline}</h1>}
      {insight && insight.detail.length > 0 && <p className={`detail${insight.prose ? ' is-prose' : ''}`}>{insight.detail.map((d) => <span key={d}>{d}</span>)}</p>}
      </div>
    </header>
  )
}

const HEL = 'Europe/Helsinki'
const hhmm = (iso: string) => new Intl.DateTimeFormat('en-GB', { timeZone: HEL, hour: '2-digit', minute: '2-digit' }).format(new Date(iso))

/** Contiguous runs where pred(interval) holds, with energy (kWh) per run; returns the largest first. */
function windows(run: OptimiseResult, key: 'charge_kw' | 'discharge_kw') {
  const dt = run.interval_minutes / 60
  const out: { start: string; end: string; kwh: number }[] = []
  let cur: { start: string; end: string; kwh: number } | null = null
  for (const iv of run.intervals) {
    if (iv[key] > 0.05) {
      if (!cur) cur = { start: iv.start_utc, end: iv.end_utc, kwh: 0 }
      cur.end = iv.end_utc
      cur.kwh += iv[key] * dt
    } else if (cur) { out.push(cur); cur = null }
  }
  if (cur) out.push(cur)
  return out.sort((a, b) => b.kwh - a.kwh)
}

/** The headline's windows as interval index ranges, for marking the scrubber track and the ring. */
export function insightWindows(run: OptimiseResult): { charge?: [number, number]; use?: [number, number] } {
  const find = (key: 'charge_kw' | 'discharge_kw') => {
    const w = windows(run, key)[0]
    if (!w) return undefined
    const a = run.intervals.findIndex((i) => i.start_utc === w.start)
    const b = run.intervals.findIndex((i) => i.end_utc === w.end)
    return a >= 0 && b >= 0 ? ([a, b] as [number, number]) : undefined
  }
  return { charge: find('charge_kw'), use: find('discharge_kw') }
}

export function homeInsight(run: OptimiseResult | null): Insight | null {
  if (!run) return null
  const ch = windows(run, 'charge_kw')[0]
  const dis = windows(run, 'discharge_kw')[0]
  const prices = run.intervals.map((i) => i.price_eur_mwh)
  const lo = run.intervals[prices.indexOf(Math.min(...prices))]
  const hi = run.intervals[prices.indexOf(Math.max(...prices))]
  const cycled = run.intervals.reduce((a, i) => a + i.discharge_kw * (run.interval_minutes / 60), 0)
  const binding = [...new Set(run.binding_constraints.map((b) => b.constraint.replace(/_/g, ' ').replace(/^soc\b/, 'stored energy')))]
  const detail = [
    `price ${n0(lo.price_eur_mwh)} to ${n0(hi.price_eur_mwh)} €/MWh (low ${hhmm(lo.start_utc)}, high ${hhmm(hi.start_utc)})`,
    `${cycled.toFixed(1)} kWh cycled`,
    ...(binding.length ? [`held back by ${binding[0]}`] : []),
  ]
  if (run.savings_eur <= 0.005 || !ch || !dis) {
    return {
      headline: <>On this day the battery <span className="bad">doesn't earn its keep</span>: the price swing is too small to cover losses and wear.</>,
      detail,
    }
  }
  return {
    headline: <>Charge <em>{hhmm(ch.start)}–{hhmm(ch.end)}</em>, use it <em>{hhmm(dis.start)}–{hhmm(dis.end)}</em>: saves <em>{eur(run.savings_eur)}</em> on this day.</>,
    detail,
  }
}

/** Hours where Finland's price separates from SE1, and the widest of them (null when there is no split). */
export function marketSplit(scene: MarketScene): { hours: number[]; widest: number | null } {
  const fi = scene.zones.FI.price
  const se1 = scene.zones.SE1?.price ?? []
  const gap = (i: number) => (fi[i] == null || se1[i] == null ? 0 : Math.abs((fi[i] as number) - (se1[i] as number)))
  const hours = fi.map((_, i) => i).filter((i) => gap(i) > 1)
  return { hours, widest: hours.length ? hours.reduce((b, i) => (gap(i) > gap(b) ? i : b), hours[0]) : null }
}

/** The forecast's highest hour, or null while there is no forecast. */
export function peakHour(f: GridForecast): number | null {
  const valid = f.p50.map((_, i) => i).filter((i) => f.p50[i] != null)
  return valid.length ? valid.reduce((b, i) => ((f.p50[i] as number) > (f.p50[b] as number) ? i : b), valid[0]) : null
}

const known = (a: (number | null | undefined)[]) => a.filter((v): v is number => v != null)
export const mean = (a: (number | null | undefined)[]) => { const k = known(a); return k.length ? k.reduce((x, y) => x + y, 0) / k.length : null }

/** Why the day cost what it did, as far as the scene shows: the level, the gap to SE1, and the full lines behind a gap. */
export function marketInsight(scene: MarketScene | null, hour: number): Insight | null {
  if (!scene) return null
  const fi = scene.zones.FI.price
  const se1 = scene.zones.SE1?.price ?? []
  const avg = mean(fi)
  if (avg == null) return { headline: <>No Finnish prices are archived for this day.</>, detail: [] }
  const both = fi.map((_, i) => i).filter((i) => fi[i] != null && se1[i] != null)
  const gap = mean(both.map((i) => (fi[i] as number) - (se1[i] as number)))
  const { hours: split } = marketSplit(scene)
  const hi = fi.reduce<number>((b, v, i) => ((v ?? -Infinity) > (fi[b] ?? -Infinity) ? i : b), 0)
  // hours with every border measured; a missing hour is unknown, not zero
  const flows = Object.values(scene.flows_mw)
  const net = mean(scene.hours_local.map((_, i) => (flows.every((f) => f[i] != null) ? flows.reduce((a, f) => a + (f[i] as number), 0) : null)))
  const mix = scene.zones.FI.mix_mw
  const complete = Object.values(mix).every((s) => s[hour] != null)
  const tot = Object.values(mix).reduce((a, s) => a + (s[hour] ?? 0), 0)
  const detail = [
    `dearest hour ${scene.hours_local[hi]}, ${n0(fi[hi] as number)} €/MWh`,
    net == null ? 'cross-border flows: no data' : `net ${net >= 0 ? 'import' : 'export'} ${n0(Math.abs(net))} MW avg`,
    complete && tot > 0
      ? `${scene.hours_local[hour]}: wind ${(((mix.wind?.[hour] ?? 0) / tot) * 100).toFixed(0)}% of generation, nuclear ${n0(mix.nuclear?.[hour] ?? 0)} MW`
      : `${scene.hours_local[hour]}: generation data incomplete`,
  ]
  const level = <>Finland averaged <em>{n0(avg)} €/MWh</em></>
  const hrs = split.length === fi.length ? 'all day' : `for ${split.length} ${split.length === 1 ? 'hour' : 'hours'}`
  if (gap == null) return { headline: <>{level}; there is no northern Swedish price to compare it with.</>, detail }
  if (!split.length) return { headline: <>{level}, the same as northern Sweden: the lines between them had room all day.</>, detail }
  if (Math.abs(gap) < 1) return { headline: <>{level}, close to northern Sweden, though prices parted {hrs}.</>, detail }
  return {
    headline: <>{level}, <em>{n0(Math.abs(gap))} {gap > 0 ? 'more' : 'less'}</em> than northern Sweden: the lines between them were too full to level prices {hrs}.</>,
    detail,
  }
}

function dayWords(day: string): string {
  const t = new Date(Date.now() + 86400000)
  const tomorrow = new Intl.DateTimeFormat('en-CA', { timeZone: HEL }).format(t)
  if (day === tomorrow) return 'tomorrow'
  return 'on ' + new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(`${day}T12:00:00Z`))
}

export function tomorrowInsight(f: GridForecast | null): Insight | null {
  if (!f) return null
  const when = dayWords(f.delivery_day)
  const p = f.p50
  const valid = p.map((v, i) => (v == null ? -1 : i)).filter((i) => i >= 0)
  const rec = f.test_record
  const recLine = rec?.deployed && rec.mae[rec.deployed] != null
    ? `locked test ${fmtDate(rec.test_period[0])} to ${fmtDate(rec.test_period[1])}: error ${f.task === 'demand' ? n0(rec.mae[rec.deployed]) + ' MW' : rec.mae[rec.deployed].toFixed(3) + ' kWh/site'}${rec.mae.fingrid_tso != null ? ` vs Fingrid ${n0(rec.mae.fingrid_tso)}` : ''}`
    : 'not yet scored on the locked test'
  if (!valid.length) {
    return {
      headline: f.task === 'demand'
        ? f.delivery_day > new Intl.DateTimeFormat('en-CA', { timeZone: HEL }).format(new Date())
          ? <>The demand forecast {when} is <span className="bad">waiting for its inputs</span>. Fingrid publishes its part at 12:00 Helsinki time.</>
          : <>There is <span className="bad">no demand forecast</span> {when}: its inputs were not archived.</>
        : <>The solar forecast {when} is waiting for its inputs.</>,
      detail: [`missing: ${f.inputs_missing.join(', ') || 'inputs'}`, recLine],
    }
  }
  const peak = peakHour(f) as number
  const tso = f.fingrid_forecast?.[peak]
  const vsTso = tso != null ? (((p[peak] as number) - tso) / tso) * 100 : null
  const cover = rec?.deployed ? rec.coverage_80[rec.deployed] : null
  const detail = [
    `80% range ${f.task === 'demand' ? n0(f.p10[peak] ?? 0) + '–' + n0(f.p90[peak] ?? 0) + ' MW' : (f.p10[peak] ?? 0).toFixed(2) + '–' + (f.p90[peak] ?? 0).toFixed(2)}`,
    recLine,
    ...(cover != null ? [`ranges held ${Math.round(cover * 100)}% of the time`] : []),
  ]
  if (f.task === 'demand') {
    return {
      headline: <>Keep flexible load clear of <em>{f.hours_local[peak]}</em> {when}: demand peaks at <em>{n0(p[peak] as number)} MW</em>{vsTso != null ? <>, {Math.abs(vsTso).toFixed(1)}% {vsTso >= 0 ? 'above' : 'below'} Fingrid's forecast</> : null}.</>,
      detail,
    }
  }
  const sunny = valid.filter((i) => (p[i] as number) > 0.05)
  return {
    headline: sunny.length
      ? <>Move daytime use into <em>{f.hours_local[sunny[0]]}–{f.hours_local[sunny[sunny.length - 1]]}</em> {when}: rooftop solar surplus peaks at <em>{f.hours_local[peak]}</em> with <em>{(p[peak] as number).toFixed(2)} kWh</em> per site.</>
      : <>Almost <em>no rooftop solar surplus</em> {when}: under 0.05 kWh per site in every hour.</>,
    detail,
  }
}

export function investInsight(res: InvestResult | null, stale: boolean, kind: Kind = 'battery'): Insight {
  const solar = kind === 'solar'
  if (!res || stale) {
    return {
      headline: <>Would {solar ? 'solar panels pay for themselves' : 'a battery pay for itself'} here? <em>Compare</em> to replay up to 365 days of prices for this house.</>,
      detail: [solar ? 'The same house without any panels is the comparison. Power it cannot use is sold at the market price.' : 'The battery plans from published prices and its own meter, as a real one would.'],
      prose: true,
    }
  }
  const rows = res.options.map((o) => ({ o, f: verdictOf(o) }))
  const payers = rows.filter((r) => r.f.simple_payback_years != null).sort((a, b) => (a.f.simple_payback_years ?? 99) - (b.f.simple_payback_years ?? 99))
  const best = rows.reduce((b, r) => (r.f.npv_eur > b.f.npv_eur ? r : b), rows[0])
  const detail = [
    `${(res.finance.discount_rate * 100).toFixed(0)}% discount, ${((res.finance.annual_savings_degradation ?? 0) * 100).toLocaleString('en-GB')}%/yr fade, ${res.finance.lifetime_years} years`,
    `${res.method.days} days replayed${solar ? '' : ' without hindsight'}`,
    `best value ${best.o.label}: ${best.f.npv_eur >= 0 ? '+' : ''}${eur(best.f.npv_eur, 0)}`,
  ]
  if (payers.length) {
    const p = payers[0]
    return { headline: <>The <em>{p.o.label}</em> pays for itself in <em>{p.f.simple_payback_years!.toFixed(1)} years</em> and saves {eur(p.f.annual_savings_eur, 0)} a year.</>, detail }
  }
  const then = solar || !res.balancing.counted ? [] : rows.filter((r) => r.f.payback_years_if_balancing_paid_as_in_2025 != null)
    .sort((a, b) => a.f.payback_years_if_balancing_paid_as_in_2025! - b.f.payback_years_if_balancing_paid_as_in_2025!)
  if (then.length) {
    return { headline: <>None of these pays back in {res.finance.lifetime_years} years as things are. If grid balancing paid as in 2025, the {then[0].o.label} would take <em>{then[0].f.payback_years_if_balancing_paid_as_in_2025!.toFixed(1)} years</em>.</>, detail }
  }
  return {
    headline: <>None of these pays back at these prices; the {best.o.label} would have to cost under <em>{eur(best.f.break_even_capex_eur, 0)}</em>.</>,
    detail,
  }
}
