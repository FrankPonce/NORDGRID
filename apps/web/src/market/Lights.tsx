// Finland at night, as seen from orbit: towns as ragged clusters in a haze, roads as faint threads between them. An illustration:
// towns stand where they are and are sized by rough population (thousands), the scatter inside them is made up. It says
// nothing about electricity use, so it stays faint, window-yellow and still, apart from the steel-blue light that shows price.
import { useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { sunElevation } from '../scene/sun'
import { groundAt, indexAt, toWorld, ZONE_CODE, type Terrain } from './terrain'

const TOWNS: Record<string, [lon: number, lat: number, thousands: number]> = {
  Helsinki: [24.94, 60.19, 680], Espoo: [24.7, 60.21, 310], Vantaa: [25.04, 60.3, 245], Jarvenpaa: [25.09, 60.47, 45], Hyvinkaa: [24.86, 60.63, 47], Lohja: [24.07, 60.25, 45],
  Porvoo: [25.66, 60.39, 51], Hanko: [22.97, 59.83, 8], Raasepori: [23.44, 59.98, 27], Salo: [23.13, 60.38, 51], Turku: [22.27, 60.45, 200], Uusikaupunki: [21.41, 60.8, 15], Rauma: [21.51, 61.13, 39], Pori: [21.8, 61.49, 83],
  Forssa: [23.62, 60.81, 17], Hameenlinna: [24.46, 60.99, 68], Riihimaki: [24.78, 60.74, 29], Lahti: [25.66, 60.98, 120], Kouvola: [26.7, 60.87, 79], Kotka: [26.94, 60.47, 51], Hamina: [27.2, 60.57, 20],
  Lappeenranta: [28.19, 61.06, 73], Imatra: [28.77, 61.17, 25], Mikkeli: [27.27, 61.69, 52], Savonlinna: [28.88, 61.87, 32], Heinola: [26.03, 61.2, 18], Tampere: [23.76, 61.5, 255], Nokia: [23.5, 61.48, 35], Valkeakoski: [24.03, 61.27, 21],
  Jyvaskyla: [25.75, 62.24, 147], Jamsa: [25.19, 61.86, 19], Aanekoski: [25.73, 62.6, 18], Pieksamaki: [27.13, 62.3, 17], Varkaus: [27.87, 62.32, 20], Kuopio: [27.68, 62.89, 124], Iisalmi: [27.19, 63.56, 21], Joensuu: [29.76, 62.6, 78],
  Nurmes: [29.14, 63.54, 9], Lieksa: [30.02, 63.32, 10], Seinajoki: [22.84, 62.79, 66], Vaasa: [21.62, 63.1, 68], Kristiinankaupunki: [21.38, 62.27, 6], Kurikka: [22.4, 62.62, 20], Kokkola: [23.13, 63.84, 48], Pietarsaari: [22.7, 63.67, 19],
  Ylivieska: [24.54, 64.07, 15], Raahe: [24.48, 64.68, 24], Oulu: [25.47, 65.01, 215], Kajaani: [27.73, 64.23, 36], Kuhmo: [29.52, 64.13, 8], Pudasjarvi: [26.99, 65.36, 8], Kuusamo: [29.18, 65.97, 15], Kemi: [24.56, 65.74, 20], Tornio: [24.15, 65.85, 21],
  Rovaniemi: [25.73, 66.5, 65], Kemijarvi: [27.43, 66.71, 7], Sodankyla: [26.59, 67.42, 8], Kittila: [24.91, 67.65, 7], Muonio: [23.68, 67.96, 2], Ivalo: [27.55, 68.66, 4], Utsjoki: [27.03, 69.9, 1],
}
const ROADS = ['Helsinki Hyvinkaa Riihimaki Hameenlinna Valkeakoski Tampere Seinajoki Kokkola Ylivieska Oulu Kemi Tornio', 'Helsinki Jarvenpaa Lahti Heinola Jyvaskyla Aanekoski Iisalmi Kajaani', 'Heinola Mikkeli Varkaus Kuopio Iisalmi Kajaani Oulu',
  'Hanko Raasepori Lohja Espoo Helsinki Porvoo Kotka Hamina Lappeenranta Imatra Savonlinna Joensuu Lieksa Nurmes Kuhmo', 'Espoo Salo Turku Uusikaupunki Rauma Pori Kristiinankaupunki Vaasa Pietarsaari Kokkola Raahe Oulu', 'Turku Forssa Hameenlinna Lahti Kouvola Lappeenranta',
  'Pori Nokia Tampere Jamsa Jyvaskyla Pieksamaki Varkaus Joensuu', 'Kouvola Kotka', 'Seinajoki Vaasa', 'Seinajoki Kurikka Kristiinankaupunki', 'Oulu Pudasjarvi Kuusamo Kemijarvi', 'Kemi Rovaniemi Kemijarvi', 'Rovaniemi Sodankyla Ivalo Utsjoki', 'Rovaniemi Kittila Muonio'].map((r) => r.split(' '))

// across the borders, fainter: the map is about Finland
const ABROAD: [number, number, number][] = [[18.06, 59.33, 1600], [17.64, 59.86, 180], [16.55, 59.61, 130], [15.21, 59.27, 126], [16.18, 58.59, 97], [15.62, 58.41, 115], [11.97, 57.71, 600], [14.16, 57.78, 100], [13.5, 59.38, 65], [17.14, 60.67, 78],
  [15.63, 60.6, 45], [22.15, 65.58, 50], [21.48, 65.32, 23], [20.23, 67.86, 18], [20.65, 67.13, 11], [18.96, 69.65, 65], [14.4, 67.28, 43], [17.43, 68.44, 14], [23.27, 69.97, 16], [30.05, 69.73, 5], [24.75, 59.44, 440], [26.72, 58.38, 95], [28.19, 59.38, 54], [24.5, 58.39, 40], [26.35, 59.35, 15], [25.59, 58.36, 17]]

function lights(t: Terrain) {
  let seed = 41
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-9)) * Math.cos(rnd() * Math.PI * 2)
  const pos: number[] = [], size: number[] = [], power: number[] = []
  const put = (x: number, z: number, s: number, p: number, home = true) => {
    const i = indexAt(t, x, z)
    if (i < 0 || !t.zone[i] || t.height[i] <= 0 || (home && t.zone[i] !== ZONE_CODE.FI)) return
    pos.push(x, groundAt(t, x, z) + 0.035, z); size.push(s); power.push(p)
  }
  const at = (k: string) => toWorld([TOWNS[k][0], TOWNS[k][1]])
  // every road once: the main ones by name, then each town to its two nearest neighbours
  const pairs = new Map<string, [string, string]>(), join = (a: string, b: string) => pairs.set([a, b].sort().join(), [a, b])
  for (const road of ROADS) for (let i = 1; i < road.length; i++) join(road[i - 1], road[i])
  for (const a of Object.keys(TOWNS)) {
    const d = (b: string) => Math.hypot(at(a)[0] - at(b)[0], at(a)[1] - at(b)[1])
    Object.keys(TOWNS).filter((b) => b !== a).sort((b, c) => d(b) - d(c)).slice(0, 2).forEach((b) => join(a, b))
  }
  const arms = new Map<string, number[]>() // directions in which a town has grown: along its roads
  for (const [a, b] of pairs.values()) {
    const [p, q] = [at(a), at(b)], dir = Math.atan2(q[1] - p[1], q[0] - p[0])
    arms.set(a, [...(arms.get(a) ?? []), dir]); arms.set(b, [...(arms.get(b) ?? []), dir + Math.PI])
  }
  const town = (x: number, z: number, k: number, dirs: number[], strength: number, home: boolean) => {
    const r = 0.007 + 0.0042 * Math.sqrt(k)
    put(x, z, 0.16 + 0.03 * Math.sqrt(k), 0.13 * strength, home) // haze
    put(x, z, 0.05 + 0.011 * Math.sqrt(k), 0.34 * strength, home)
    for (let i = 0, n = Math.round(4 + 5 * Math.sqrt(k)); i < n; i++) {
      const dir = dirs.length && rnd() < 0.6 ? dirs[Math.floor(rnd() * dirs.length)] + gauss() * 0.16 : rnd() * Math.PI * 2
      const far = r * Math.abs(gauss()) * (dirs.length && rnd() < 0.35 ? 2.6 : 1)
      put(x + Math.cos(dir) * far, z + Math.sin(dir) * far, 0.02 + rnd() * 0.026, (0.22 + 0.5 * rnd() ** 2) * strength * Math.exp(-far / (r * 4)), home)
    }
  }
  for (const [k, v] of Object.entries(TOWNS)) town(...at(k), v[2], arms.get(k) ?? [], 1, true)
  for (const [lon, lat, k] of ABROAD) town(...toWorld([lon, lat]), k, [], 0.55, false)
  for (const [a, b] of pairs.values()) {
    const p = at(a), q = at(b), len = Math.hypot(q[0] - p[0], q[1] - p[1]), w = [gauss() * 0.035 * len, gauss() * 0.02 * len]
    for (let d = 0.02; d < len; d += 0.012 + rnd() * 0.012) { // a thread, brighter near the towns it joins
      const u = d / len, c = Math.sin(u * Math.PI) * w[0] + Math.sin(u * Math.PI * 3) * w[1], near = Math.exp(-Math.min(d, len - d) / 0.16)
      put(p[0] + (q[0] - p[0]) * u - ((q[1] - p[1]) / len) * c, p[1] + (q[1] - p[1]) * u + ((q[0] - p[0]) / len) * c, 0.02, 0.1 + 0.16 * near + (rnd() < 0.05 ? 0.3 : 0))
    }
  }
  for (let i = 0; i < 1500; i++) { // villages: thick in the south-west and along the Ostrobothnian coast, rare in Lapland
    const lat = 59.8 + 10.2 * rnd() ** 2.1, lon = 21 + 10 * rnd() ** 1.25, [x, z] = toWorld([lon, lat]), big = rnd() ** 4
    put(x, z, 0.018 + 0.03 * big, 0.12 + 0.5 * big)
    if (big > 0.3) for (let j = 0; j < 4; j++) put(x + gauss() * 0.02, z + gauss() * 0.02, 0.018, 0.2)
  }
  for (let i = 0; i < 900; i++) put(...toWorld([12 + rnd() * 18, 57.5 + 12.5 * rnd() ** 1.8]), 0.018, 0.1 + 0.25 * rnd() ** 3, false)
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  g.setAttribute('aSize', new THREE.Float32BufferAttribute(size, 1))
  g.setAttribute('aPower', new THREE.Float32BufferAttribute(power, 1))
  return g
}

const VERT = /* glsl */ `
attribute float aSize; attribute float aPower; uniform float uScale; varying float vPower;
void main() {
  vec4 p = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * p;
  float px = aSize * uScale / -p.z;
  gl_PointSize = max(px, 1.6);
  vPower = aPower * min(1.0, px / 1.6);
}`
const FRAG = /* glsl */ `
uniform float uNight; varying float vPower;
void main() {
  float d = length(gl_PointCoord - 0.5) * 2.0;
  float a = exp(-d * d * 3.2) - 0.041;
  if (a <= 0.0) discard;
  gl_FragColor = vec4(mix(vec3(1.0, 0.63, 0.26), vec3(1.0, 0.85, 0.5), min(1.0, a * vPower * 2.4)) * a * vPower * uNight, 1.0);
}`

const START = { uScale: { value: 1 }, uNight: { value: 1 } }

/** How strongly lamps show at this moment: 0.7 by day to 1.3 after dark. */
export const nightAt = (utc?: string) => 0.7 + 0.6 * Math.min(1, Math.max(0, (0.25 - (utc ? sunElevation(utc) : 0)) / 0.35))

export function TownLights({ t, utc }: { t: Terrain; utc?: string }) {
  const geometry = useMemo(() => lights(t), [t])
  useEffect(() => () => geometry.dispose(), [geometry])
  const { size, viewport, camera } = useThree()
  const mat = useRef<THREE.ShaderMaterial>(null) // React Three Fiber keeps its own copy of the uniforms, so set them on the material
  useEffect(() => {
    const uniforms = mat.current?.uniforms
    if (!uniforms) return
    uniforms.uScale.value = (size.height * viewport.dpr) / (2 * Math.tan((camera as THREE.PerspectiveCamera).fov * Math.PI / 360))
    uniforms.uNight.value = nightAt(utc)
  }, [size, viewport.dpr, camera, utc])
  return (
    <points geometry={geometry} raycast={() => null}>
      <shaderMaterial ref={mat} vertexShader={VERT} fragmentShader={FRAG} uniforms={START} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
    </points>
  )
}
