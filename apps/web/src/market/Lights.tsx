// Finland at night, as seen from orbit: towns as clusters of light, roads as faint strings between them. An illustration:
// towns stand where they are and are sized by rough population (thousands), the scatter inside them is made up. It says
// nothing about electricity use, so it stays pale gold, small, and apart from the steel-blue light that shows price.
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

function lights(t: Terrain) {
  let seed = 41
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-9)) * Math.cos(rnd() * Math.PI * 2)
  const pos: number[] = [], size: number[] = [], power: number[] = []
  const put = (x: number, z: number, s: number, p: number) => {
    const i = indexAt(t, x, z)
    if (i < 0 || t.zone[i] !== ZONE_CODE.FI || t.height[i] <= 0) return
    pos.push(x, groundAt(t, x, z) + 0.035, z); size.push(s); power.push(p)
  }
  for (const [lon, lat, k] of Object.values(TOWNS)) {
    const [x, z] = toWorld([lon, lat]), r = 0.012 + 0.0062 * Math.sqrt(k)
    put(x, z, 0.2 + 0.042 * Math.sqrt(k), 0.3); put(x, z, 0.08 + 0.02 * Math.sqrt(k), 0.6) // the glow over the town
    for (let i = 0, n = Math.round(5 + 4.2 * Math.sqrt(k)); i < n; i++) put(x + gauss() * r, z + gauss() * r, 0.022 + rnd() * 0.022, 0.55 + rnd() * 0.45)
  }
  for (const road of ROADS) for (let i = 1; i < road.length; i++) {
    const a = toWorld([TOWNS[road[i - 1]][0], TOWNS[road[i - 1]][1]]), b = toWorld([TOWNS[road[i]][0], TOWNS[road[i]][1]])
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]), bend = gauss() * 0.05 * len
    for (let d = 0.03; d < len; d += 0.03 + rnd() * 0.035) {
      const u = d / len, c = Math.sin(u * Math.PI) * bend
      put(a[0] + (b[0] - a[0]) * u - ((b[1] - a[1]) / len) * c + gauss() * 0.008, a[1] + (b[1] - a[1]) * u + ((b[0] - a[0]) / len) * c + gauss() * 0.008, 0.026, 0.42 + rnd() * 0.4)
    }
  }
  for (let i = 0; i < 3400; i++) { // farms and villages: many in the south, few in Lapland
    const lat = 59.8 + 10.2 * rnd() ** 1.9, [x, z] = toWorld([20.6 + rnd() * 11, lat])
    put(x, z, 0.022, 0.16 + rnd() * 0.42)
  }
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
  float a = exp(-d * d * 3.6) - 0.027;
  if (a <= 0.0) discard;
  gl_FragColor = vec4(mix(vec3(1.0, 0.72, 0.38), vec3(1.0, 0.93, 0.76), a * vPower) * a * vPower * uNight, 1.0);
}`

const START = { uScale: { value: 1 }, uNight: { value: 1 } }

export function TownLights({ t, utc }: { t: Terrain; utc?: string }) {
  const geometry = useMemo(() => lights(t), [t])
  useEffect(() => () => geometry.dispose(), [geometry])
  const { size, viewport, camera } = useThree()
  const mat = useRef<THREE.ShaderMaterial>(null) // React Three Fiber keeps its own copy of the uniforms, so set them on the material
  const elev = utc ? sunElevation(utc) : 0
  useEffect(() => {
    const uniforms = mat.current?.uniforms
    if (!uniforms) return
    uniforms.uScale.value = (size.height * viewport.dpr) / (2 * Math.tan((camera as THREE.PerspectiveCamera).fov * Math.PI / 360))
    uniforms.uNight.value = 0.7 + 0.6 * Math.min(1, Math.max(0, (0.25 - elev) / 0.35)) // always there, and stronger after dark
  }, [size, viewport.dpr, camera, elev])
  return (
    <points geometry={geometry} raycast={() => null}>
      <shaderMaterial ref={mat} vertexShader={VERT} fragmentShader={FRAG} uniforms={START} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
    </points>
  )
}
