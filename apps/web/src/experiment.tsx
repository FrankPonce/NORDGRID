// The one experiment being looked at: a day, a time of day and a changed market. Every scale reads it from here, and the
// address carries it, so moving from the market to a village or a home (or sending the link) keeps the same experiment.
// The house stays out of the address: it is personal.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type SimResult } from './api'
import { askedDay, startDay } from './start'

export type Scenario = { wind: number; nuclear: number; demand: number; transfer: number }
export const ASIS: Scenario = { wind: 100, nuclear: 0, demand: 100, transfer: 100 }
export const LIMIT: Record<keyof Scenario, [number, number]> = { wind: [0, 200], nuclear: [0, 4400], demand: [80, 120], transfer: [0, 150] }
export const same = (a: Scenario, b: Scenario) => a.wind === b.wind && a.nuclear === b.nuclear && a.demand === b.demand && a.transfer === b.transfer
export const PRESETS: [string, Partial<Scenario>][] = [
  ['Calm day', { wind: 25 }], ['Reactor offline', { nuclear: 900 }], ['Cold snap', { demand: 110 }], ['Twice the wind', { wind: 200 }],
]
export const nameOf = (s: Scenario) => PRESETS.find(([, p]) => same(s, { ...ASIS, ...p }))?.[0] ?? 'Own scenario'

/** What the services take: market_scenario, or null for the day as it was. */
export const toMarket = (s: Scenario) => {
  const t = s.transfer / 100
  return { wind_scale: s.wind / 100, demand_scale: s.demand / 100, nuclear_outage_mw: s.nuclear, capacity_scale: { se1: t, se3: t, ee: t } }
}
export type MarketScenario = ReturnType<typeof toMarket>

const PARAM: [keyof Scenario, string][] = [['wind', 'wind'], ['nuclear', 'nuclear'], ['demand', 'demand'], ['transfer', 'borders']]
export function readScenario(search = location.search): Scenario {
  const q = new URLSearchParams(search), out = { ...ASIS }
  for (const [k, name] of PARAM) {
    const v = Number(q.get(name) ?? NaN)
    if (Number.isFinite(v)) out[k] = Math.round(Math.min(LIMIT[k][1], Math.max(LIMIT[k][0], v)))
  }
  return out
}
const readTime = (): number => {
  const m = /^(\d{1,2}):?(\d{2})$/.exec(new URLSearchParams(location.search).get('t') ?? '')
  return m ? Math.min(95, Number(m[1]) * 4 + Math.floor(Number(m[2]) / 15)) : 68
}
const hhmm = (q: number) => `${String(Math.floor(q / 4)).padStart(2, '0')}:${String((q % 4) * 15).padStart(2, '0')}`

export type Experiment = {
  day: string | null; setDay: (d: string) => void
  /** quarter-hour of the day, 0 to 95. The market model is hourly and shows the hour that contains it. */
  at: number; setAt: (q: number | ((q: number) => number)) => void
  scenario: Scenario; setScenario: (s: Scenario) => void
  /** false = the day as it was */ changed: boolean
  /** the market's own answer for this day and scenario: one request, shared by every scale. Null while nothing is changed. */
  sim: SimResult | null; simError: ApiError | null; busy: boolean
  /** the model ran out of supply: its price is a ceiling, so nothing is calculated from it */ short: boolean
}
const Ctx = createContext<Experiment | null>(null)
export const ExperimentProvider = Ctx.Provider
export const useExperiment = () => { const x = useContext(Ctx); if (!x) throw new Error('outside the experiment'); return x }

export function useExperimentState(): Experiment {
  const [day, put] = useState<string | null>(askedDay)
  const [pinned, setPinned] = useState(() => askedDay() != null) // the address names the day only once somebody chose it
  const [at, setAt] = useState(readTime)
  const [scenario, setScenario] = useState(readScenario)
  const [got, setGot] = useState<{ key: string; sim: SimResult | null; err: ApiError | null } | null>(null)
  useEffect(() => { void startDay().then((d) => put((c) => c ?? d)) }, [])
  const setDay = useCallback((d: string) => { put(d); setPinned(true) }, [])
  const changed = !same(scenario, ASIS)
  const key = changed && day ? JSON.stringify([day, scenario]) : ''
  useEffect(() => {
    if (!key) return
    let live = true
    const [d, s] = JSON.parse(key) as [string, Scenario]
    api.simulate({ day: d, ...toMarket(s) }).then((r) => live && setGot({ key, sim: r.payload, err: null })).catch((err) => live && setGot({ key, sim: null, err }))
    return () => { live = false }
  }, [key])
  // an answer to another question is no answer: never show one scenario's numbers under another's name
  const mine = got && got.key === key ? got : null
  const sim = mine?.sim ?? null, simError = mine?.err ?? null, busy = !!key && !mine
  const short = (sim?.summary.unserved_mwh_scenario ?? 0) > 0
  useEffect(() => {
    const id = window.setTimeout(() => { // playing the day moves the time four times a second: write it once it rests
      const q = new URLSearchParams(location.search)
      const set = (k: string, v: string | null) => (v == null ? q.delete(k) : q.set(k, v))
      set('day', day && (pinned || changed) ? day : null)
      set('t', at === 68 ? null : hhmm(at))
      for (const [k, name] of PARAM) set(name, scenario[k] === ASIS[k] ? null : String(scenario[k]))
      const search = q.size ? `?${q.toString().replaceAll('%3A', ':')}` : ''
      if (search !== location.search) history.replaceState(null, '', `${location.pathname}${search}${location.hash}`)
    }, 300)
    return () => window.clearTimeout(id)
  }, [day, pinned, at, scenario, changed])
  return useMemo(() => ({ day, setDay, at, setAt, scenario, setScenario, changed, sim, simError, busy, short }), [day, setDay, at, scenario, changed, sim, simError, busy, short])
}
