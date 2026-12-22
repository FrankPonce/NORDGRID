// Real terrain for the market map: NOAA NCEI ETOPO 2022, prepared by tools/terrain/build_market_terrain.py.
// Elevation and coastlines are measured; land borders between bidding zones are simplified.
import { VIEW, project } from './geo'
import meta from './terrain.json'

export const S = 1 / 42 // SVG units -> world units
export const toWorld = (p: [number, number]): [number, number] => {
  const [x, y] = project(p)
  return [(x - VIEW.w / 2) * S, (y - VIEW.h / 2) * S]
}
const KM_PER_UNIT = 111.2 / (toWorld([25, 60])[1] - toWorld([25, 61])[1])
export const EXAGGERATION = 35
/** metres above sea level -> world height */
export const rise = (m: number) => (m / 1000 / KM_PER_UNIT) * EXAGGERATION

export const ZONE_CODE: Record<string, number> = Object.fromEntries(meta.zones.map((z, i) => [z, i + 1]))
export const OUTLINES = meta.outlines as unknown as Record<string, [number, number][][]>

export type Terrain = { rows: number; cols: number; height: Int16Array; zone: Uint8Array }
let cached: Promise<Terrain> | null = null
export function loadTerrain(): Promise<Terrain> {
  cached ??= fetch('/terrain/market.bin').then((r) => {
    if (!r.ok) throw new Error(`terrain: HTTP ${r.status}`)
    return r.arrayBuffer()
  }).then((b) => {
    const n = meta.rows * meta.cols
    return { rows: meta.rows, cols: meta.cols, height: new Int16Array(b, 0, n), zone: new Uint8Array(b, n * 2, n) }
  })
  return cached
}
export const lonLat = (r: number, c: number): [number, number] => [meta.lon0 + c * meta.dlon, meta.lat0 + r * meta.dlat]
const O = toWorld(lonLat(0, 0)), U = toWorld(lonLat(1, 1))
/** nearest grid index for a world position, or -1 outside the grid */
export function indexAt(t: Terrain, x: number, z: number): number {
  const c = Math.round((x - O[0]) / (U[0] - O[0])), r = Math.round((z - O[1]) / (U[1] - O[1]))
  return r < 0 || c < 0 || r >= t.rows || c >= t.cols ? -1 : r * t.cols + c
}
export const groundAt = (t: Terrain, x: number, z: number) => { const i = indexAt(t, x, z); return i < 0 ? 0 : rise(t.height[i]) }
