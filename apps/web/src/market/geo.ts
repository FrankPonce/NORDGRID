// Hand-simplified bidding-zone rings (own work) as [lon, lat]. The map draws terrain.json, which is built from these:
// the rings give the land borders between zones, the elevation data gives the real coastlines.

export type Ring = [number, number][]

export const ZONES: Record<string, { name: string; ring: Ring; label: [number, number]; context?: boolean }> = {
  FI: {
    name: 'Finland',
    label: [26.3, 63.3],
    ring: [[21.0, 60.3], [22.9, 59.8], [25.5, 60.2], [27.8, 60.5], [29.5, 61.6], [31.5, 62.9], [30.0, 64.0], [30.1, 65.8],
      [29.3, 66.9], [29.9, 67.7], [28.7, 68.9], [28.4, 69.8], [26.9, 70.0], [25.8, 69.0], [23.5, 68.6], [20.6, 69.1],
      [21.3, 68.3], [23.6, 67.3], [23.9, 66.0], [25.3, 65.3], [24.6, 64.8], [22.5, 63.8], [21.2, 63.0], [21.5, 61.7]],
  },
  SE1: {
    name: 'SE1', label: [19.4, 67.2],
    ring: [[23.9, 66.0], [23.6, 67.3], [21.3, 68.3], [20.6, 69.1], [18.1, 68.5], [16.5, 67.5], [15.4, 66.5], [17.0, 66.0],
      [20.5, 65.6], [22.3, 65.8]],
  },
  SE2: {
    name: 'SE2', label: [16.2, 63.4], context: true,
    ring: [[17.0, 66.0], [15.4, 66.5], [13.6, 65.4], [12.2, 63.9], [12.8, 62.2], [15.3, 61.0], [17.3, 61.0], [17.6, 62.5],
      [19.3, 63.5], [20.5, 65.6]],
  },
  SE3: {
    name: 'SE3', label: [15.0, 59.4],
    ring: [[17.3, 61.0], [15.3, 61.0], [12.8, 62.2], [12.2, 61.0], [11.3, 59.1], [11.9, 58.0], [12.6, 57.2], [15.9, 56.3],
      [16.6, 57.5], [16.7, 58.6], [18.4, 59.4], [18.9, 60.1]],
  },
  SE4: { name: 'SE4', label: [14.0, 56.0], context: true, ring: [[12.6, 57.2], [12.9, 55.5], [14.2, 55.4], [15.9, 56.3]] },
  NO4: {
    name: 'NO4', label: [20.0, 69.7],
    ring: [[15.4, 66.5], [16.5, 67.5], [18.1, 68.5], [20.6, 69.1], [23.5, 68.6], [25.8, 69.0], [26.9, 70.0], [28.4, 69.8],
      [29.9, 69.7], [28.0, 71.0], [24.0, 71.1], [19.0, 70.2], [15.0, 68.9], [13.0, 67.3], [12.7, 66.0], [13.6, 65.4]],
  },
  EE: {
    name: 'Estonia', label: [25.6, 58.75],
    ring: [[23.4, 59.0], [24.5, 59.5], [26.0, 59.6], [28.0, 59.5], [27.4, 58.9], [27.6, 57.9], [25.9, 57.6], [24.3, 57.9], [23.6, 58.4]],
  },
}

// Interconnector endpoints [FI side, neighbour side] (schematic)
export const LINKS: Record<string, { from: [number, number]; to: [number, number]; name: string }> = {
  SE1: { from: [24.4, 65.95], to: [21.6, 66.5], name: 'FI–SE1 (AC, north)' },
  SE3: { from: [21.5, 61.1], to: [18.2, 60.3], name: 'FI–SE3 (Fenno-Skan HVDC)' },
  EE: { from: [24.9, 60.15], to: [25.4, 59.45], name: 'FI–EE (Estlink HVDC)' },
  NO4: { from: [27.6, 69.65], to: [28.9, 70.2], name: 'FI–NO4 (small AC link)' },
}

const LON0 = 10.5
const LON1 = 32.5
const LAT0 = 54.8
const LAT1 = 71.6
const KX = Math.cos((64 * Math.PI) / 180) // equirectangular, scaled for ~64°N
const SCALE = 940 / (LAT1 - LAT0) // fit the latitude span into the frame
export const VIEW = { w: Math.round((LON1 - LON0) * KX * SCALE + 60), h: 1000 }

export function project([lon, lat]: [number, number]): [number, number] {
  return [(lon - LON0) * KX * SCALE + 30, (LAT1 - lat) * SCALE + 30]
}

export function pathOf(rings: Ring[]): string {
  return rings.map((ring) => ring.map((p, i) => `${i ? 'L' : 'M'}${project(p).map((v) => v.toFixed(1)).join(',')}`).join(' ') + ' Z').join(' ')
}
