// The village: every home of the community model on its own plot, the shared equipment on the square between them.
// Layout is schematic. What moves or lights up comes from the solver run:
//   beads on a cable ∝ average kW (ivory = from a neighbour or the shared equipment, amber = from the grid,
//   lilac = sold), windows ∝ use, panels ∝ solar used, light column = stored / usable battery energy.
import { Line, OrbitControls, PerformanceMonitor, useGLTF } from '@react-three/drei'
import { drawnInSoftware, Handover, type Shared } from './handover'
import { Html } from './Html'
import { Warm } from './Warm'
import { Alone, Bare } from './alone'
import { grain, Sky, spotFade, Spots, Water, weather, weathered } from './surface'
import { EffectComposer, TiltShift2 } from '@react-three/postprocessing'
import { Canvas, useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import { Suspense, useContext, useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { C } from '../palette'
import { sunElevation } from './sun'

export const IVORY = '#F6EBD2' // energy passed between homes
export type VillageHome = { key: number; kind: 'house' | 'flat' | 'block'; label: string; solarKwp: number; batteryKwh: number; car: boolean; /** the house of the household scale */ own?: boolean }
export type Flows = { load: number; car: number; solar: number; battery: number; soc: number; net: number; local: number }
type Props = {
  homes: VillageHome[]; flows: Flows[] | null
  common: { batteryKwh: number; solarKwp: number; chargers: number; flow: Flows | null }
  grid: { imp: number; exp: number }
  startUtc: string | null
  selected: number | null // key of a home
  onSelect: (key: number | null) => void
  text: { kw: (x: number) => string; grid: string; common: string; hint: string; loading: string }
  reducedMotion: boolean; resetKey: number
}

const M = '/models/twin/' // own work (tools/blender/build_models.py)
const FILES = ['house_village', 'apartment', 'carport', 'charger', 'car', 'battery_container', 'pine', 'birch', 'lamp', 'garden', 'sauna', 'city'].map((f) => `${M}${f}.glb`)
FILES.forEach((f) => useGLTF.preload(f))
const S = 0.31 // model metres -> scene units
const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z)

// plots round the square: tall buildings go to the back so they hide nothing
const PLOTS: { at: [number, number]; turn: number }[] = [
  { at: [-6.6, -5.4], turn: 0.16 }, { at: [0, -6.3], turn: 0 }, { at: [6.6, -5.4], turn: -0.16 },
  { at: [-8.6, 1.5], turn: 0.3 }, { at: [8.6, 1.5], turn: -0.42 /* seen from the same side as in the household view */ }, { at: [-4.9, 6.9], turn: 0.1 }, { at: [4.9, 6.9], turn: -0.1 },
]
const BACK = [1, 2, 0], ANY = [3, 4, 0, 2, 5, 6, 1]
const OWN_PLOT = 4
const SQUARE = V(0, 0.06, 2.05), GATE = V(0, 0.06, 10.4)
// Nordic paint: falu red, ochre, sage, sky, cream. Your own house keeps the dark cladding it has in the household view.
const CLADDING = ['#A97B34', '#5F7565', '#8A2F22', '#6F8797', '#A97B34', '#A39A86', '#5F7565']

/** Which plot each home stands on. Flats share one building; keys keep a home in place while others come and go. */
function place(homes: VillageHome[]) {
  const free = new Set(PLOTS.map((_, i) => i)), out = new Map<number, number>()
  const own = homes.find((h) => h.own)
  if (own) { free.delete(OWN_PLOT); out.set(own.key, OWN_PLOT) } // always the same address
  const take = (order: number[]) => { const p = order.find((i) => free.has(i)) ?? 0; free.delete(p); return p }
  for (const h of homes) if (h.kind === 'block') out.set(h.key, take([...BACK, ...ANY]))
  const flats = homes.filter((h) => h.kind === 'flat')
  if (flats.length) { const p = take([...BACK, ...ANY]); flats.forEach((h) => out.set(h.key, p)) }
  for (const h of homes) if (h.kind === 'house' && !h.own) out.set(h.key, take(ANY))
  return out
}

function useModel(file: string, tint?: string) {
  const { scene } = useGLTF(`${M}${file}.glb`)
  return useMemo(() => {
    const m = scene.clone(true), mats = new Map<string, THREE.MeshStandardMaterial>()
    m.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      mesh.castShadow = mesh.receiveShadow = true
      const src = mesh.material as THREE.MeshStandardMaterial
      const own = `${mesh.name.split('__')[0]}|${src.name}`
      if (!mats.has(own)) {
        const c = src.clone()
        if (tint && src.name === 'Twin_Graphite') c.color.set(tint)
        if (src.name === 'Twin_Glass') { c.transparent = true; c.opacity = 0.35; c.depthWrite = false }
        mats.set(own, weathered(c, 0.9, 0.7))
      }
      mesh.material = mats.get(own)!
    })
    return { m, mats }
  }, [scene, tint])
}
type Mats = Map<string, THREE.MeshStandardMaterial>
const glow = (mats: Mats, key: string, color: string, k: number) => { const m = mats.get(key); if (m) { m.emissive.set(color); m.emissiveIntensity = k } }
const show = (m: THREE.Object3D, group: string, on: boolean) => m.traverse((o) => { if (o.name.startsWith(`${group}__`)) o.visible = on })

function House({ home, flow, dark, tint }: { home: VillageHome; flow: Flows | null; dark: boolean; tint?: string }) {
  const { m, mats } = useModel('house_village', tint)
  useEffect(() => {
    show(m, 'pv', home.solarKwp > 0); show(m, 'battery', home.batteryKwh > 0)
    // the light panes sit behind the window frames, so the glass itself carries the glow
    const glass = mats.get('body|Twin_Glass'); if (glass) { glass.transparent = false; glass.opacity = 1 }
    glow(mats, 'body|Twin_Glass', '#FFB866', dark ? 0.25 + Math.min(1, Math.max(0, (flow?.load ?? 0) - (flow?.car ?? 0)) / 3) * 0.9 : 0.04)
    glow(mats, 'pv|Twin_PV', C.sun, home.solarKwp > 0 ? ((flow?.solar ?? 0) / home.solarKwp) * 0.6 : 0)
    const b = flow?.battery ?? 0
    glow(mats, 'battery|Emit_Data', b < -0.01 ? C.turquoise : b > 0.01 ? C.lime : '#33424F', Math.abs(b) > 0.01 ? 2.4 : 0.6)
  }, [m, mats, home, flow, dark])
  return <primitive object={m} scale={S} />
}

function Apartment({ lit, dark, solar, solarKwp, tint }: { lit: { slot: number; load: number }[] | 'all'; dark: boolean; solar: number; solarKwp: number; tint: string }) {
  const { m, mats } = useModel('apartment', tint)
  useEffect(() => {
    show(m, 'pv', solarKwp > 0)
    glow(mats, 'pv|Twin_PV', C.sun, solarKwp > 0 ? (solar / solarKwp) * 0.6 : 0)
    glow(mats, 'common|Emit_Window', '#FFB866', dark ? 0.35 : 0.04)
    for (let k = 0; k < 6; k++) { // flats that are not in the model stay dark
      const f = lit === 'all' ? { load: 1.4 } : lit.find((x) => x.slot === k)
      glow(mats, `flat_${k}|Emit_Window`, '#FFB866', f ? (dark ? 0.35 + Math.min(1, f.load / 2) * 1.5 : 0.12) : 0)
    }
  }, [m, mats, lit, dark, solar, solarKwp])
  return <primitive object={m} scale={S} />
}

function Prop({ file, at, turn = 0, tint, led }: { file: string; at: [number, number]; turn?: number; tint?: string; led?: [string, number] }) {
  const { m, mats } = useModel(file, tint)
  const [color, k] = led ?? ['#33424F', 0.6]
  useEffect(() => { glow(mats, 'led|Emit_Data', color, k); glow(mats, 'pv|Twin_PV', C.sun, file === 'carport' ? k : 0) }, [mats, color, k, file])
  return <primitive object={m} scale={S} position={[at[0], 0, at[1]]} rotation={[0, turn, 0]} />
}

/** Beads run in the direction the power goes; `local` of them are ivory: supplied inside the village. */
function Cable({ from, to, kw, local, color, reducedMotion }: { from: THREE.Vector3; to: THREE.Vector3; kw: number; local: number; color: string; reducedMotion: boolean }) {
  const curve = useMemo(() => new THREE.QuadraticBezierCurve3(from, V((from.x + to.x) / 2 + (from.z - to.z) * 0.1, 0.06, (from.z + to.z) / 2), to), [from, to])
  const pts = useMemo(() => curve.getPoints(28), [curve])
  const size = Math.abs(kw), count = size > 0.02 ? Math.min(30, Math.max(3, Math.round(size * 3))) : 0
  const ref = useRef<THREE.InstancedMesh>(null)
  const tmp = useMemo(() => new THREE.Object3D(), [])
  useEffect(() => {
    const mesh = ref.current
    if (!mesh) return
    const a = new THREE.Color(IVORY), b = new THREE.Color(color)
    for (let i = 0; i < count; i++) mesh.setColorAt(i, ((i * 0.618034) % 1) < local ? a : b)
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
  }, [count, local, color])
  useFrame(({ clock }) => {
    const mesh = ref.current
    if (!mesh) return
    const speed = reducedMotion ? 0 : 0.1 + Math.min(size, 15) * 0.008
    for (let i = 0; i < count; i++) {
      const t = (i / count + clock.elapsedTime * speed) % 1
      tmp.position.copy(curve.getPoint(kw >= 0 ? t : 1 - t)) // kw > 0 flows from -> to
      tmp.position.y = 0.12
      tmp.scale.setScalar(0.085)
      tmp.updateMatrix()
      mesh.setMatrixAt(i, tmp.matrix)
    }
    mesh.instanceMatrix.needsUpdate = true
  })
  return (
    <group>
      <Line points={pts} color={count ? (local > 0.5 ? IVORY : color) : '#2C3A47'} lineWidth={count ? 1.8 : 1.2} transparent opacity={count ? 0.55 : 0.6} />
      {count > 0 && <instancedMesh ref={ref} args={[undefined, undefined, count]} key={count} frustumCulled={false}>
        <sphereGeometry args={[1, 8, 8]} /><meshBasicMaterial toneMapped={false} />
      </instancedMesh>}
    </group>
  )
}

/** Battery level as a column of light, as beside the single house. */
function Level({ at, fill, h }: { at: [number, number]; fill: number; h: number }) {
  const f = Math.min(1, Math.max(0.001, fill))
  return (
    <group position={[at[0], 0, at[1]]}>
      <mesh position={[0, h / 2, 0]}><cylinderGeometry args={[0.1, 0.1, h, 20, 1, true]} /><meshStandardMaterial color="#9DB0C0" transparent opacity={0.16} side={THREE.DoubleSide} depthWrite={false} /></mesh>
      <mesh position={[0, (h * f) / 2, 0]}><cylinderGeometry args={[0.075, 0.075, h * f, 20]} /><meshBasicMaterial color={C.turquoise} toneMapped={false} /></mesh>
    </group>
  )
}

/** Many copies of one model, one draw call per material. */
function Many({ file, at, lit }: { file: string; at: THREE.Matrix4[]; lit?: number }) {
  const { scene } = useGLTF(`${M}${file}.glb`)
  const parts = useMemo(() => {
    const a: { geometry: THREE.BufferGeometry; material: THREE.MeshStandardMaterial }[] = []
    scene.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) a.push({ geometry: m.geometry, material: weathered((m.material as THREE.MeshStandardMaterial).clone(), 0.8, 0.8) }) })
    return a
  }, [scene])
  useEffect(() => { for (const p of parts) if (p.material.name === 'Emit_Window') { p.material.emissive.set('#FFC878'); p.material.emissiveIntensity = lit ?? 0 } }, [parts, lit])
  return <>{parts.map((p) => <instancedMesh key={`${p.geometry.uuid}${at.length}`} args={[p.geometry, p.material, at.length]} castShadow receiveShadow
    ref={(m) => { if (m) { at.forEach((s, i) => m.setMatrixAt(i, s)); m.instanceMatrix.needsUpdate = true } }} />)}</>
}
const spot = (x: number, z: number, turn = 0, k = 1) => new THREE.Matrix4().compose(V(x, 0, z), new THREE.Quaternion().setFromAxisAngle(V(0, 1, 0), turn), V(S * k, S * k, S * k))
const BIRCHES = [[-4.1, -4.4, 1], [3.5, -7.6, 2], [-9.9, 4.4, 3], [-6.4, 3.6, 1.2], [6.2, 4.6, 2.2], [10.6, 4.1, 0.4], [-2.2, 8.2, 2.7], [2.3, 8.0, 0.9], [-8.4, -2.2, 0.2], [4.1, -3.9, 1.7]].map(([x, z, a], i) => spot(x, z, a, 0.8 + (i % 4) * 0.13))
const LAMP_SPOTS = [[-6.35, -1.6], [-2.2, -3.75], [2.2, -3.75], [6.35, -1.6], [-6.35, 3.2], [6.35, 3.2], [-0.85, 5.4], [0.85, 8.2]]
const LAMP_AT = LAMP_SPOTS.map(([x, z]) => spot(x, z))

/** A plot as people keep it: hedge, fence, path, flowers. Scenery, like the birches, the lamps, the sauna and the town. */
const Garden = () => { const { m } = useModel('garden'); return <primitive object={m} scale={S} /> }

function Sauna({ dark }: { dark: boolean }) {
  const { m, mats } = useModel('sauna')
  useEffect(() => glow(mats, 'body|Emit_Window', '#FFB866', dark ? 1.1 : 0.05), [mats, dark])
  return <primitive object={m} scale={S} position={[-11.9, 0, -4.3]} rotation={[0, 0.75, 0]} />
}

const HAZE = new THREE.Color('#0C1822') // distance: the town must never compete with the homes
/** The town across the water. Its windows light up with the evening; they stand for no data. */
function Town({ dark }: { dark: number }) {
  const { scene } = useGLTF(`${M}city.glb`)
  const m = useMemo(() => {
    const c = scene.clone(true)
    c.traverse((o) => { const x = o as THREE.Mesh; if (!x.isMesh) return; const k = (x.material as THREE.MeshStandardMaterial).clone(); k.color.lerp(HAZE, 0.62); x.material = k })
    return c
  }, [scene])
  useEffect(() => m.traverse((o) => {
    const a = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined
    if (a?.name === 'Emit_Window') { a.emissive.set('#FFB866'); a.emissiveIntensity = 0.06 + dark * 0.85 }
  }), [m, dark])
  return <primitive object={m} />
}

/** Ground that melts into the page instead of ending in an edge. */
function Shore({ color }: { color: THREE.Color }) {
  const fade = useMemo(() => {
    const c = document.createElement('canvas'); c.width = c.height = 256
    const g = c.getContext('2d')!, r = g.createRadialGradient(128, 128, 0, 128, 128, 128)
    r.addColorStop(0, '#fff'); r.addColorStop(0.62, '#fff'); r.addColorStop(1, '#000')
    g.fillStyle = r; g.fillRect(0, 0, 256, 256)
    return new THREE.CanvasTexture(c)
  }, [])
  // only behind the water, where the town stands: towards the viewer the village still floats like the other models
  return <mesh position={[0, -0.12, -19]} rotation={[-Math.PI / 2, 0, 0]} scale={[1.5, 0.62, 1]}><circleGeometry args={[25, 64]} /><meshStandardMaterial color={color} roughness={1} transparent alphaMap={fade} depthWrite={false} /></mesh>
}

function Pines() {
  const { scene } = useGLTF(`${M}pine.glb`)
  const parts = useMemo(() => { const a: { uuid: string; geometry: THREE.BufferGeometry; material: THREE.Material }[] = []; scene.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) a.push({ uuid: m.uuid, geometry: m.geometry, material: weather((m.material as THREE.Material).clone(), { size: 1.6, amount: 0.3, foot: 1.1, other: [1.25, 1.12, 0.8] }) }) }); return a }, [scene])
  const spots = useMemo(() => {
    let seed = 7
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    const out: THREE.Matrix4[] = [], o = new THREE.Object3D()
    for (let i = 0; i < 400 && out.length < 74; i++) {
      const a = rnd() * Math.PI * 2, r = 9.6 + rnd() * 3.6, x = Math.cos(a) * r * 1.12, z = Math.sin(a) * r
      if (z > 3.2 || PLOTS.some((p) => Math.hypot(p.at[0] - x, p.at[1] - z) < 3.1) || Math.hypot(x + 11.9, z + 4.3) < 2.2) continue // open towards the viewer
      o.position.set(x, 0, z); o.rotation.y = rnd() * 6; o.scale.setScalar(S * (0.75 + rnd() * 0.75)); o.updateMatrix(); out.push(o.matrix.clone())
    }
    return out
  }, [])
  const shade = useMemo(() => spots.map((s) => [s.elements[12], s.elements[14]] as [number, number]), [spots])
  return <><Spots at={shade} size={2.3} color="#050A08" opacity={0.5} />{parts.map((p) => <instancedMesh key={p.uuid} args={[p.geometry, p.material, spots.length]} castShadow receiveShadow
    ref={(m) => { if (m) { spots.forEach((s, i) => m.setMatrixAt(i, s)); m.instanceMatrix.needsUpdate = true } }} />)}</>
}

/** Stones where the land meets the water. */
function Stones() {
  const at = useMemo(() => {
    let seed = 23
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    return Array.from({ length: 130 }, () => {
      const a = rnd() * Math.PI * 2, r = 13.15 + rnd() * 0.75, k = 0.09 + rnd() ** 3 * 0.34, o = new THREE.Object3D()
      o.position.set(Math.cos(a) * r * 1.12, -0.05, Math.sin(a) * r); o.rotation.set(rnd() * 3, rnd() * 6, rnd() * 3); o.scale.set(k * 1.3, k * 0.8, k); o.updateMatrix()
      return o.matrix.clone()
    })
  }, [])
  const mat = useMemo(() => weather(new THREE.MeshStandardMaterial({ color: '#69737A', roughness: 0.95, flatShading: true }), { size: 0.3, amount: 0.35 }), [])
  return <instancedMesh args={[undefined, mat, at.length]} castShadow receiveShadow ref={(m) => { if (m) { at.forEach((s, i) => m.setMatrixAt(i, s)); m.instanceMatrix.needsUpdate = true } }}><icosahedronGeometry args={[1, 0]} /></instancedMesh>
}

/** Ground materials keep one object, so the shader is prepared once; only their colour follows the daylight. */
function useGround(day: number) {
  const m = useMemo(() => {
    const make = (repeat: number, size: number, amount: number, other?: [number, number, number]) => { const t = grain(repeat); return weather(new THREE.MeshStandardMaterial({ roughness: 1, map: t, bumpMap: t, bumpScale: 0.6 }), { size, amount, other }) }
    return { grass: make(26, 3.4, 0.3, [1.3, 1.12, 0.72]), lawn: make(9, 1.1, 0.16, [1.12, 1.06, 0.85]), sand: make(30, 1.4, 0.3), road: make(1.5, 1.2, 0.18), square: make(5, 1.6, 0.16) }
  }, [])
  const set = (k: keyof typeof m, night: string, noon: string) => m[k].color.set(night).lerp(new THREE.Color(noon), day)
  set('grass', '#1B2F29', '#4A7355'); set('lawn', '#24413A', '#5C8A62'); set('sand', '#2B2F2F', '#8C8371'); set('road', '#232B34', '#59636D'); set('square', '#2C353F', '#757F88')
  return m
}

/** Paint on the asphalt. */
const PAINT = (() => {
  const a: [number, number, number, number][] = [] // x, z, width, depth
  for (let x = -4; x <= 4; x += 1) a.push([x, -2.95, 0.42, 0.05], [x, 4.35, 0.42, 0.05])
  for (let z = -1.2; z <= 2.7; z += 1) a.push([-5.65, z, 0.05, 0.42], [5.65, z, 0.05, 0.42])
  for (let k = 0; k < 5; k++) a.push([-0.36 + k * 0.18, 5.15, 0.09, 0.5]) // crossing where the road comes in
  for (let z = 6.2; z < 12.8; z += 1) a.push([0, z, 0.05, 0.42])
  return a
})()
function Paint() {
  return <instancedMesh args={[undefined, undefined, PAINT.length]} receiveShadow ref={(m) => {
    if (!m) return
    const o = new THREE.Object3D(); o.rotation.x = -Math.PI / 2
    PAINT.forEach(([x, z, w, d], i) => { o.position.set(x, 0.008, z); o.scale.set(w, d, 1); o.updateMatrix(); m.setMatrixAt(i, o.matrix) }); m.instanceMatrix.needsUpdate = true
  }}><planeGeometry args={[1, 1]} /><meshStandardMaterial color="#B9C2C8" roughness={1} transparent opacity={0.55} depthWrite={false} /></instancedMesh>
}

function Tag({ at, tone, on, onClick, name, value, compact }: { at: [number, number, number]; tone?: string; on?: boolean; onClick?: () => void; name: string; value: string; compact?: boolean }) {
  return (
    <Html position={at} center zIndexRange={[20, 0]}>
      <button type="button" className={`note village-tag is-button${on ? ' is-on' : ''}${compact ? ' is-compact' : ''}`} style={tone ? ({ '--tone': tone } as React.CSSProperties) : undefined} onClick={(e) => { e.stopPropagation(); onClick?.() }} aria-pressed={on}>
        <b>{name}</b><span>{value}</span>
      </button>
    </Html>
  )
}

const roadShape = (() => {
  const ring = (w: number, h: number, r: number) => { const s = new THREE.Shape(); s.moveTo(-w + r, -h); s.lineTo(w - r, -h); s.quadraticCurveTo(w, -h, w, -h + r); s.lineTo(w, h - r); s.quadraticCurveTo(w, h, w - r, h); s.lineTo(-w + r, h); s.quadraticCurveTo(-w, h, -w, h - r); s.lineTo(-w, -h + r); s.quadraticCurveTo(-w, -h, -w + r, -h); return s }
  const outer = ring(6.1, 4.1, 2.2); outer.holes.push(ring(5.2, 3.2, 1.6)); return outer
})()

export function World({ homes, flows, common, grid, startUtc, selected, onSelect, text, reducedMotion, lite }: Props & { lite: boolean }) {
  const narrow = useThree((s) => s.size.width) < 560, invalidate = useThree((s) => s.invalidate)
  useEffect(() => invalidate()) // lights are set in effects, which a canvas drawing on demand does not notice
  const elev = startUtc ? sunElevation(startUtc) : 0.4, bare = useContext(Bare)
  const day = Math.max(0, Math.min(1, (elev + 0.05) / 0.35)), dark = day < 0.35
  const hour = startUtc ? new Date(startUtc).getUTCHours() + 1.7 + new Date(startUtc).getUTCMinutes() / 60 : 12
  const az = ((hour - 12) / 24) * Math.PI * 2 // south is towards the viewer
  const sun: [number, number, number] = [-Math.sin(az) * 16, 4 + Math.max(0, elev) * 18, Math.cos(az) * 16]
  const plotOf = useMemo(() => place(homes), [homes])
  const shared = useMemo<Shared>(() => {
    const p = PLOTS[OWN_PLOT].at, whole = { at: [0, 0, 0] as [number, number, number], r: 13.4 }
    return { market: whole, household: homes.some((h) => h.own) ? { at: [p[0], 0.88, p[1]], r: 1.395 } : whole }
  }, [homes])
  const flats = homes.map((h, i) => ({ h, i })).filter(({ h }) => h.kind === 'flat')
  const flatSlots = [2, 3, 4, 5, 0, 1] // middle floor first
  const flatLit = useMemo(() => flats.map(({ i }, k) => ({ slot: flatSlots[k], load: flows?.[i]?.load ?? 0 })), [homes, flows]) // eslint-disable-line react-hooks/exhaustive-deps
  const used = new Set(plotOf.values())
  const pick = (key: number) => (e: ThreeEvent<MouseEvent>) => { e.stopPropagation(); onSelect(selected === key ? null : key) }
  const hover = { onPointerOver: (e: ThreeEvent<PointerEvent>) => { e.stopPropagation(); document.body.style.cursor = 'pointer' }, onPointerOut: () => { document.body.style.cursor = '' } }
  const cf = common.flow
  const tone = (f: Flows | null | undefined) => (!f || Math.abs(f.net) < 0.02 ? undefined : f.net < 0 ? (f.local > 0.5 ? IVORY : C.lilac) : f.local > 0.5 ? IVORY : C.amber)
  const anchors = useMemo(() => PLOTS.map((p) => { const d = V(-p.at[0], 0, 2 - p.at[1]).normalize(); return V(p.at[0] + d.x * 1.7, 0.06, p.at[1] + d.z * 1.7) }), [])
  const soil = useGround(day)
  const ground = (night: string, noon: string) => new THREE.Color(night).lerp(new THREE.Color(noon), day)
  return (
    <>
      {!bare && <><Sky k={0.18 + day * 0.4} />
      <ambientLight intensity={0.42 + day * 0.3} color="#DCE6EF" />
      <hemisphereLight args={['#C9D8E6', '#0A0F14', 0.6]} />
      <directionalLight position={[-9, 14, 10]} intensity={0.8} color="#E6EEF5" />
      <directionalLight position={[8, 6, -10]} intensity={0.45} color="#7FA8C9" />
      <directionalLight position={sun} intensity={0.35 + day * 2.2} color={day > 0.1 ? '#FFE9C4' : '#A9BCE0'} castShadow={!lite} shadow-mapSize={[1536, 1536]}
        shadow-camera-left={-15} shadow-camera-right={15} shadow-camera-top={15} shadow-camera-bottom={-15} shadow-camera-far={60} shadow-bias={-0.0005} />

      <mesh position={[0, -0.3, 0]} rotation={[-Math.PI / 2, 0, 0]}><circleGeometry args={[60, 64]} /><meshBasicMaterial color="#070B10" toneMapped={false} /></mesh></>}
      <mesh position={[0, -0.02, 0]} rotation={[-Math.PI / 2, 0, 0]} scale={[1.12, 1, 1]} receiveShadow><circleGeometry args={[13.4, 96]} /><primitive object={soil.grass} attach="material" /></mesh>
      <mesh position={[0, -0.04, 0]} rotation={[-Math.PI / 2, 0, 0]} scale={[1.12, 1, 1]} receiveShadow><ringGeometry args={[13.3, 13.85, 96]} /><primitive object={soil.sand} attach="material" /></mesh>
      <Stones />
      <Shore color={ground('#0F1A1A', '#22352F')} />
      <group position={[0, -0.06, 0]}><Water color={ground('#0D2231', '#2F6179')} radius={15.3} scale={[1.12, 1, 1]} still={reducedMotion} /></group>
      <Suspense fallback={null}>
        <Town dark={1 - day} /><Sauna dark={dark} />
        <Many file="birch" at={BIRCHES} /><Many file="lamp" at={LAMP_AT} lit={dark ? 2.2 : 0.05} />
      </Suspense>
      <mesh position={[0, 0, 0.7]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><shapeGeometry args={[roadShape, 24]} /><primitive object={soil.road} attach="material" /></mesh>
      <mesh position={[0, -0.005, 8.9]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[0.95, 8.6]} /><primitive object={soil.road} attach="material" /></mesh>
      <Paint />
      {dark && <Spots at={LAMP_SPOTS as [number, number][]} size={5.4} color="#FFC98A" opacity={0.17} light y={0.02} />}
      <mesh position={[0, 0.004, 0.7]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[9, 5]} /><primitive object={soil.square} attach="material" /></mesh>
      <Suspense fallback={null}><Pines /><Handover id="community" shared={shared} /></Suspense>

      {PLOTS.map((p, i) => !used.has(i) ? (
        <Line key={i} points={[[-1.5, -1.2], [1.5, -1.2], [1.5, 1.2], [-1.5, 1.2], [-1.5, -1.2]].map(([x, z]) => V(p.at[0] + x * Math.cos(p.turn) + z * Math.sin(p.turn), 0.01, p.at[1] - x * Math.sin(p.turn) + z * Math.cos(p.turn)))} color="#A9C7B6" lineWidth={1.4} dashed dashSize={0.25} gapSize={0.2} />
      ) : null)}

      {homes.map((h, i) => {
        if (h.kind === 'flat' && flats[0].i !== i) return null
        const p = PLOTS[plotOf.get(h.key) ?? 0], f = flows?.[i] ?? null, w = h.kind === 'house' ? 1.9 : 2.7
        const here = h.kind === 'flat' ? flats.map((x) => x.h.key) : [h.key]
        return (
          <group key={h.kind === 'flat' ? 'flats' : h.key} position={[p.at[0], 0, p.at[1]]} rotation={[0, p.turn, 0]}>
            <mesh position={[0, 0.002, 0.15]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[w * 2, 3.7]} /><primitive object={soil.lawn} attach="material" /></mesh>
            <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]} scale={[w * 2.5, 4.4, 1]} renderOrder={1}><planeGeometry /><meshBasicMaterial color="#040807" alphaMap={spotFade(0.35)} transparent opacity={0.55} depthWrite={false} /></mesh>
            {selected != null && here.includes(selected) && <Line points={[[-w, -1.7], [w, -1.7], [w, 2], [-w, 2], [-w, -1.7]].map(([x, z]) => V(x, 0.03, z))} color={C.turquoise} lineWidth={2.5} />}
            {h.kind === 'house' && <Suspense fallback={null}><Garden /></Suspense>}
            <group onClick={pick(h.key)} {...hover}>
              <Suspense fallback={null}>
                {h.kind === 'house' ? <House home={h} flow={f} dark={dark} tint={h.own ? undefined : CLADDING[h.key % CLADDING.length]} />
                  : <Apartment lit={h.kind === 'block' ? 'all' : flatLit} dark={dark} solar={f?.solar ?? 0} solarKwp={h.kind === 'block' ? h.solarKwp : 0} tint={h.kind === 'block' ? '#3B4752' : '#4B453D'} />}
              </Suspense>
            </group>
            {h.batteryKwh > 0 && <Level at={h.kind === 'house' ? [1.75, -0.2] : [2.55, 0.6]} fill={(f?.soc ?? 0) / h.batteryKwh} h={1.15} />}
            {h.car && <Suspense fallback={null}><Prop file="car" at={[-0.6, 1.62]} turn={0.05} tint="#6D7B88" /><Prop file="charger" at={[0.35, 1.5]} turn={-0.6} led={(f?.car ?? 0) > 0.02 ? [C.turquoise, 2.4] : undefined} /></Suspense>}
          </group>
        )
      })}

      {/* the square: shared equipment and the point where the village meets the grid */}
      <Suspense fallback={null}>
        {(common.solarKwp > 0 || common.chargers > 0) && <group position={[-2.35, 0, 0]}>
          <Prop file="carport" at={[0, 0]} led={[C.sun, common.solarKwp > 0 ? ((cf?.solar ?? 0) / common.solarKwp) * 0.7 : 0]} />
          {Array.from({ length: common.chargers }, (_, k) => <group key={k}>
            <Prop file="car" at={[-1.45 + (k % 3) * 1.45 - 0.05, k < 3 ? 0.62 : -0.42]} />
            <Prop file="charger" at={[-0.85 + (k % 3) * 1.45, k < 3 ? 0.62 : -0.42]} turn={-0.4} led={(cf?.car ?? 0) > 0.02 ? [C.turquoise, 2.4] : undefined} />
          </group>)}
        </group>}
        {common.batteryKwh > 0 && <group position={[2.6, 0, 0]}>
          {Array.from({ length: Math.min(3, Math.ceil(common.batteryKwh / 40)) }, (_, k) => <Prop key={k} file="battery_container" at={[k * 1.02 - 0.5, -0.2]}
            led={cf && cf.battery < -0.01 ? [C.turquoise, 2.4] : cf && cf.battery > 0.01 ? [C.lime, 2.4] : undefined} />)}
          <Level at={[-1.15, 0.35]} fill={(cf?.soc ?? 0) / common.batteryKwh} h={1.3} />
        </group>}
      </Suspense>
      <mesh position={[SQUARE.x, 0.3, SQUARE.z]} castShadow><boxGeometry args={[0.62, 0.6, 0.42]} /><meshStandardMaterial color="#1E262E" roughness={0.8} /></mesh>
      <mesh position={[SQUARE.x, 0.42, SQUARE.z + 0.215]}><planeGeometry args={[0.42, 0.05]} /><meshBasicMaterial color={grid.imp > 0.02 ? C.amber : grid.exp > 0.02 ? C.lilac : '#33424F'} toneMapped={false} /></mesh>

      {[...plotOf.entries()].filter(([, p], k, a) => a.findIndex(([, q]) => q === p) === k).map(([, p]) => {
        const at = homes.map((h, i) => (plotOf.get(h.key) === p ? flows?.[i] : null)).filter((f): f is Flows => !!f)
        const net = at.reduce((a, f) => a + f.net, 0), loc = at.length ? at.reduce((a, f) => a + f.local * Math.abs(f.net), 0) / Math.max(1e-6, at.reduce((a, f) => a + Math.abs(f.net), 0)) : 0
        return <Cable key={p} from={SQUARE} to={anchors[p]} kw={net} local={loc} color={net >= 0 ? C.amber : C.lilac} reducedMotion={reducedMotion} />
      })}
      <Cable from={GATE} to={SQUARE} kw={grid.imp > 0.02 ? grid.imp : -grid.exp} local={0} color={grid.imp > 0.02 ? C.amber : C.lilac} reducedMotion={reducedMotion} />

      {homes.map((h, i) => {
        const p = PLOTS[plotOf.get(h.key) ?? 0], k = flats.findIndex((x) => x.i === i), f = flows?.[i]
        const y = h.kind === 'house' ? 3.15 : h.kind === 'block' ? 4.9 : 4.9 + (flats.length - 1 - k) * 1.45
        return <Tag key={h.key} at={[p.at[0], y, p.at[1]]} tone={tone(f)} on={selected === h.key} compact={narrow && selected !== h.key} name={h.label} onClick={() => onSelect(selected === h.key ? null : h.key)} value={f ? text.kw(f.load) : '…'} />
      })}
      <Tag at={[0, 1.55, GATE.z - 0.9]} tone={grid.imp > 0.02 ? C.amber : grid.exp > 0.02 ? C.lilac : undefined} name={text.grid} value={text.kw(grid.imp > 0.02 ? grid.imp : grid.exp)} compact={narrow} />
      {(common.batteryKwh > 0 || common.solarKwp > 0 || common.chargers > 0) && cf && <Tag at={[0.2, 2.15, 0]} tone={tone(cf)} name={text.common} value={text.kw(Math.abs(cf.net))} compact={narrow} />}
    </>
  )
}

function Fit({ alone }: { alone: boolean }) {
  const { camera, size } = useThree()
  useEffect(() => {
    const cam = camera as THREE.PerspectiveCamera, a = size.width / size.height
    cam.zoom = size.width < 961 ? Math.min(1.1, a * 0.78) : Math.min(0.92, a * 0.56, (size.width - 320) / 1217)
    // leave room for the panel on the right
    if (size.width >= 961) cam.setViewOffset(size.width, size.height, alone ? 0 : 105, alone ? 30 : -36, size.width, size.height); else cam.setViewOffset(size.width, size.height, 0, -size.height * 0.05, size.width, size.height)
    cam.updateProjectionMatrix()
  }, [camera, size, alone])
  return null
}

/** Sharp along the middle of the picture, softer towards the top and bottom; one pass across, one down. */
const FOCUS = { start: [0, 0.5] as [number, number], end: [1, 0.5] as [number, number], taper: 0.46, blur: 0.2, samples: 11 }

export default function VillageScene(props: Props) {
  const alone = useContext(Alone)
  const [software] = useState(drawnInSoftware) // then draw only when something changes: beads stand still, the page answers
  const [blur, setBlur] = useState(!software)
  const [ready, setReady] = useState(false)
  const [settled, setSettled] = useState(false) // loading models and preparing shaders is slow everywhere; judge after that
  useEffect(() => { const id = window.setTimeout(() => setSettled(true), 8000); return () => window.clearTimeout(id) }, [])
  return (<>
    {!ready && <div className="stage-loading">{props.text.loading}</div>}
    <Canvas resize={{ offsetSize: true }} shadows={!software} frameloop={!ready ? 'never' : software ? 'demand' : 'always'} flat dpr={blur ? [1, 1.75] : 1} gl={{ antialias: true }} camera={{ position: [11, 24, 31], fov: 25, near: 1, far: 140 }}
      onPointerMissed={() => props.onSelect(null)} role="group" aria-label={props.text.hint}>
      <color attach="background" args={['#070B10']} />
      <fog attach="fog" args={['#070B10', 48, 90]} />
      <Fit alone={alone} />
      <World {...props} lite={!blur} />
      <Suspense fallback={null}><Warm files={FILES} inEffects={!software} onReady={() => setReady(true)} /></Suspense>
      {/* tilt-shift: the homes stay sharp, the near and far edges blur as in a photo of a miniature. Labels are page text, so never blurred */}
      {settled && blur && <PerformanceMonitor bounds={() => [18, 60]} onDecline={() => setBlur(false)} />}{/* a slow device keeps the village and drops the blur and shadows */}
      {blur && <EffectComposer multisampling={4}>
        <TiltShift2 {...FOCUS} direction={[1, 0]} />
        <TiltShift2 {...FOCUS} direction={[0, 1]} />
      </EffectComposer>}
      {/* no wheel zoom: the page scrolls on to the tables */}
      <OrbitControls key={props.resetKey} target={[0, 0.6, 0.9]} enablePan={false} enableZoom={false} maxPolarAngle={1.2} minPolarAngle={0.4} />
    </Canvas>
  </>)
}
