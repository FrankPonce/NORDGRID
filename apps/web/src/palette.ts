// Data colours, one meaning each. CSS mirrors them as --charge, --discharge, --import, --export, --solar (index.css).
export const C = {
  turquoise: '#22E1CF', // charge, selection
  lime: '#A4E04A',      // discharge: battery energy used by the home
  amber: '#F0A43A',     // import
  lilac: '#B39DF5',     // export
  sun: '#FFD27A',       // solar
}

/** Generation mix. Always shown next to its labels; keeps clear of the flow colours above. */
export const MIX_COLOR: Record<string, string> = {
  nuclear: '#D5DDE6', hydro: '#3F62C4', wind: '#6E9BE8', chp_district_heat: '#B9786A', chp_industry: '#855148', reserve_small: '#7F8B98',
}

/** Price as light: one steel-blue luminance ramp (dim = cheap, bright = dear), so it never borrows a flow colour
 *  (turquoise charge, amber import, lilac export, sun solar). Negative prices are pink. One source for the 3D
 *  zones, the flat map and the legend. */
export const PRICE_STOPS: [number, [number, number, number]][] = [
  [0, [42, 64, 86]], [60, [92, 138, 178]], [120, [168, 204, 232]], [200, [240, 248, 255]],
]
export function priceFill(p: number | null | undefined): string {
  if (p == null) return '#1A2530'
  if (p < 0) return '#E25D8A'
  const v = Math.min(p, 200)
  let i = 0
  while (i < PRICE_STOPS.length - 2 && v > PRICE_STOPS[i + 1][0]) i++
  const [a, ca] = PRICE_STOPS[i]
  const [b, cb] = PRICE_STOPS[i + 1]
  const f = (v - a) / (b - a)
  return `rgb(${ca.map((x, k) => Math.round(x + (cb[k] - x) * f)).join(',')})`
}
