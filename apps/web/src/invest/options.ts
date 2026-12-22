import type { FinanceRow, InvestResult } from '../api'
import type { Tower } from './Invest3D'

export type Opt = { label: string; capacity: number; power: number; capex: number }

export const DEFAULT_OPTS: Opt[] = [
  { label: '5 kWh', capacity: 5, power: 3, capex: 4000 },
  { label: '10 kWh', capacity: 10, power: 5, capex: 6500 },
  { label: '15 kWh', capacity: 15, power: 6, capex: 9000 },
]

export const payloadOf = (opts: Opt[]) => opts.map((o) => ({
  label: o.label, capex_eur: o.capex,
  battery: { capacity_kwh: o.capacity, max_charge_kw: o.power, max_discharge_kw: o.power, reserve_kwh: Math.min(1, o.capacity) },
}))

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
