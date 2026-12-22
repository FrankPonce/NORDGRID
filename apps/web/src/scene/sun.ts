/** Approximate solar elevation for Helsinki (lighting only; solar *output* comes from the model). */
export function sunElevation(iso: string): number {
  const d = new Date(iso)
  const start = Date.UTC(d.getUTCFullYear(), 0, 0)
  const doy = (d.getTime() - start) / 86400000
  const decl = 23.44 * Math.sin(((2 * Math.PI) / 365) * (doy - 81)) * (Math.PI / 180)
  const hourUtc = d.getUTCHours() + d.getUTCMinutes() / 60
  const ha = ((hourUtc + 24.94 / 15 - 12) * 15 * Math.PI) / 180
  const lat = (60.17 * Math.PI) / 180
  return Math.asin(Math.sin(lat) * Math.sin(decl) + Math.cos(lat) * Math.cos(decl) * Math.cos(ha))
}
