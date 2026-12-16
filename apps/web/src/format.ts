const tf = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Helsinki', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const df = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Helsinki', weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })

export const fmtTime = (iso: string) => tf.format(new Date(iso))
export const fmtDay = (ymd: string) => df.format(new Date(`${ymd}T12:00:00Z`))
export const eur = (x: number, digits = 2) =>
  `${x < 0 ? '−' : ''}€${Math.abs(x).toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`
export const kw = (x: number) => `${x < 0.005 ? '0' : x.toFixed(2)} kW`
export const helsinkiToday = () =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Helsinki' }).format(new Date())
