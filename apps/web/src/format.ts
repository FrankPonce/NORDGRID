const tf = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Helsinki', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const df = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Helsinki', weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })

export const fmtTime = (iso: string) => tf.format(new Date(iso))
export const fmtDay = (ymd: string) => df.format(new Date(`${ymd}T12:00:00Z`))
export const eur = (x: number, digits = 2) =>
  `${x < 0 ? '−' : ''}€${Math.abs(x).toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`
/** One number style everywhere: 12,888. */
export const num = (x: number, digits = 0) =>
  x.toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits }).replace('-', '−')
/** One date style everywhere: 15 Dec 2026 (takes YYYY-MM-DD). */
export const fmtDate = (ymd: string) =>
  new Date(`${ymd}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
export const kw = (x: number) => `${x < 0.005 ? '0' : x.toFixed(2)} kW`
export const helsinkiToday = () =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Helsinki' }).format(new Date())
