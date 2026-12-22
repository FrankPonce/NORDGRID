import type { FinanceRow, InvestResult } from '../api'
import type { Tower } from './Invest3D'

export type Kind = 'battery' | 'solar'
/** `solar` is the size of the panels in kWp; a battery option has none. */
export type Opt = { label: string; capacity: number; power: number; capex: number; solar?: number }

// Reserve-ready packages as sold in Finland in autumn 2026 (docs/data_sources.md); the 5 kWh one is an estimate.
export const DEFAULT_OPTS: Opt[] = [
  { label: '5 kWh', capacity: 5, power: 5, capex: 4000 },
  { label: '11.5 kWh', capacity: 11.5, power: 10, capex: 6700 },
  { label: '15.5 kWh', capacity: 15.5, power: 10, capex: 8200 },
]
export const SOLAR_OPTS: Opt[] = [4, 6, 10].map((solar, i) => ({ label: `${solar} kWp`, capacity: 0, power: 0, solar, capex: [5500, 7000, 10500][i] }))

/** Panels last longer than batteries and fade slower; the inverter does not, so one replacement (EUR 1,500) is spread over 25 years. */
export const TERMS: Record<Kind, object> = { battery: {}, solar: { lifetime_years: 25, annual_savings_degradation: 0.005 } }
const INVERTER_EUR_PER_YEAR = 60

export const payloadOf = (opts: Opt[]) => opts.map((o) => o.solar
  ? { label: o.label, capex_eur: o.capex, battery: null, solar_kwp_added: o.solar, upkeep_eur_per_year: INVERTER_EUR_PER_YEAR }
  : { label: o.label, capex_eur: o.capex, battery: { capacity_kwh: o.capacity, max_charge_kw: o.power, max_discharge_kw: o.power, reserve_kwh: Math.min(1, o.capacity) } })

/** The result to judge an option by: a real battery without hindsight, or simply the panels. */
export const verdictOf = (o: InvestResult['options'][number]): FinanceRow => o.by_policy.optimised ?? o.by_policy.no_battery

/** Which option to show first: the one that pays back soonest, or the smallest loss when none does. */
export function bestOf(options: InvestResult['options']): number {
  const years = (o: InvestResult['options'][number]) => verdictOf(o).simple_payback_years ?? Infinity
  return options.reduce((b, o, i) => {
    const c = options[b]
    return years(o) < years(c) || (years(o) === years(c) && verdictOf(o).npv_eur > verdictOf(c).npv_eur) ? i : b
  }, 0)
}

/** Yearly cash flows exactly as services/home.py::_finance builds them (fade and escalation, undiscounted). */
export function towerOf(row: FinanceRow, capex: number, fin: InvestResult['finance']): Tower {
  const deg = fin.annual_savings_degradation ?? 0
  const esc = fin.price_escalation ?? 0
  const cf = (k: number) => row.annual_savings_eur * (1 - deg) ** k * (1 + esc) ** k
  const years = Array.from({ length: fin.lifetime_years }, (_, k) => cf(k))
  return { years, capex, payback: row.simple_payback_years, beyond: row.simple_payback_years == null ? yearsBeyond(cf, capex) : null }
}

/** Same cash-flow rule continued past the lifetime (up to 60 years): when would the pile reach the price?
 *  null = not within 60 years. Shown only as "beyond the lifetime" context. */
function yearsBeyond(cf: (k: number) => number, capex: number): number | null {
  let cum = 0
  for (let k = 0; k < 60; k++) {
    const v = cf(k)
    if (v <= 0) return null
    if (cum + v >= capex) return k + (capex - cum) / v
    cum += v
  }
  return null
}
