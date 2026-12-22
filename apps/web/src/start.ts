// Which day a screen opens on. One answer for the whole app, so the Overview and the screen behind it never disagree.
import { api, type MarketScene } from './api'

const inAddress = new URLSearchParams(location.search).get('day')
/** The ?day=YYYY-MM-DD the page was opened with, or null. Days chosen later also go into the address, but nobody asked for them. */
export const askedDay = (): string | null => (inAddress && /^\d{4}-\d{2}-\d{2}$/.test(inAddress) ? inAddress : null)

export const helsinkiDay = (offsetDays = 0) =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Helsinki' }).format(new Date(Date.now() + offsetDays * 86400000))

export const shiftDay = (d: string, k: number) => {
  const t = new Date(`${d}T12:00:00Z`)
  t.setUTCDate(t.getUTCDate() + k)
  return t.toISOString().slice(0, 10)
}

/** Every hour has prices, flows and generation: what the market model needs to run a scenario. */
export const isComplete = (s: MarketScene) => s.zones.FI.model_price.every((v) => v != null)

const once = <T,>(f: () => Promise<T>) => { let p: Promise<T> | null = null; return () => (p ??= f()) }

/** The asked day, else the latest archived day with complete grid data (prices often arrive days before flows do). */
export const startDay = once(async (): Promise<string> => {
  const asked = askedDay()
  if (asked) return asked
  const prices = (await api.lastPriceDay()) ?? helsinkiDay(-1), grid = await api.lastGridDay()
  const last = grid && grid < prices ? grid : prices // prices for tomorrow are out long before its flows
  for (let k = 0; k < 6; k++) {
    const day = shiftDay(last, -k)
    try { if (isComplete((await api.marketScene(day)).payload)) return day } catch { /* no scene for that day: look further back */ }
  }
  return last
})

/** The asked day, else tomorrow when its forecast exists, else the start day replayed. */
export const forecastDay = once(async (): Promise<string> => {
  const asked = askedDay()
  if (asked) return asked
  const tomorrow = helsinkiDay(1)
  try { if ((await api.gridForecast('demand', tomorrow)).payload.p50.some((v) => v != null)) return tomorrow } catch { /* no model or inputs */ }
  return startDay()
})
