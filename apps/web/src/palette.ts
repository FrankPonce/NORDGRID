// Shared palette (spec-pinned: deep navy, forest, ivory, electric turquoise) + semantic flow colours.
export const C = {
  navy: '#0D1B2A',
  navyDeep: '#08121D',
  plinth: '#13263A',
  forest: '#1E4A38',
  moss: '#4F7A5A',
  ivory: '#F2ECDC',
  paper: '#F4EFE2',
  turquoise: '#22E1CF',
  teal: '#0E8F84',
  amber: '#F0A43A',
  lilac: '#B39DF5',
  sun: '#FFD27A',
  moon: '#C9D6E8',
  roof: '#1F2D3D',
  snow: '#EEF2F3',
  slate: '#55667A',
}

/** Price ramp for the market map (one source for the 3D tiles, the flat map and the legend).
 *  Turquoise (cheap) -> ivory (~60 €/MWh) -> amber -> coral (200 €+); negative prices are lilac. */
export const PRICE_STOPS: [number, [number, number, number]][] = [
  [0, [127, 216, 203]], [60, [242, 236, 220]], [120, [240, 164, 58]], [200, [224, 96, 60]],
]
export function priceFill(p: number | null | undefined): string {
  if (p == null) return '#2A3A4C'
  if (p < 0) return C.lilac
  const v = Math.min(p, 200)
  let i = 0
  while (i < PRICE_STOPS.length - 2 && v > PRICE_STOPS[i + 1][0]) i++
  const [a, ca] = PRICE_STOPS[i]
  const [b, cb] = PRICE_STOPS[i + 1]
  const f = (v - a) / (b - a)
  return `rgb(${ca.map((x, k) => Math.round(x + (cb[k] - x) * f)).join(',')})`
}
