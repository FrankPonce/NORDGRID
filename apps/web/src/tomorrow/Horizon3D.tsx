// Tomorrow as a horizon diorama, seen side-on through a long lens (near-orthographic, so heights stay true):
//   ridge  = median forecast, a paper cut-out on a zero baseline
//   mist   = the 10-90 % range around it
//   power line on pylons = Fingrid's own forecast (demand)
//   town   = windows lit by demand at the chosen hour; rooftop panels glow with solar surplus; snow when < 0 degC
//   sun    = tomorrow's real solar elevation over Finland; sky and light follow it
// Hover or drag across the scene (or use the hour slider) to move through the day; a beam marks the hour.
import { Html, Line, RoundedBox } from '@react-three/drei'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { EffectComposer, TiltShift2, Vignette } from '@react-three/postprocessing'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import type { GridForecast } from '../api'
import { C } from '../palette'

const W = 18 // world width of the day
const HH = 4.6 // world height of the day's maximum
const Z_RIDGE = -1.2
const xOf = (i: number, n: number) => -W / 2 + (i / Math.max(1, n - 1)) * W

/** Solar elevation (deg) at 62N 25E for a UTC instant; same approximation as the backend feature. */
export function elevation(iso: string): number {
  const t = new Date(iso)
  const start = Date.UTC(t.getUTCFullYear(), 0, 0)
  const doy = Math.floor((t.getTime() - start) / 86400000)
  const hr = t.getUTCHours() + t.getUTCMinutes() / 60
  const g = (2 * Math.PI / 365) * (doy - 1 + (hr - 12) / 24)
  const decl = 0.006918 - 0.399912 * Math.cos(g) + 0.070257 * Math.sin(g) - 0.006758 * Math.cos(2 * g) + 0.000907 * Math.sin(2 * g)
    - 0.002697 * Math.cos(3 * g) + 0.00148 * Math.sin(3 * g)
  const eqt = 229.18 * (0.000075 + 0.001868 * Math.cos(g) - 0.032077 * Math.sin(g) - 0.014615 * Math.cos(2 * g) - 0.040849 * Math.sin(2 * g))
  const tst = hr * 60 + 30 + eqt + 4 * 25
  const ha = ((tst / 4 - 180) * Math.PI) / 180
  const la = (62 * Math.PI) / 180
  return (Math.asin(Math.sin(la) * Math.sin(decl) + Math.cos(la) * Math.cos(decl) * Math.cos(ha)) * 180) / Math.PI
}

function useScale(f: GridForecast) {
  return useMemo(() => {
    const vals = [...f.p90, ...f.p50, ...(f.fingrid_forecast ?? [])].filter((v): v is number => v != null)
    const max = Math.max(1e-6, ...vals) * 1.04
    return (v: number) => (Math.max(0, v) / max) * HH
  }, [f])
}

function areaShape(xs: number[], top: number[], bottom: number[]) {
  const s = new THREE.Shape()
  s.moveTo(xs[0], bottom[0])
  xs.forEach((x, i) => s.lineTo(x, top[i]))
  for (let i = xs.length - 1; i >= 0; i--) s.lineTo(xs[i], bottom[i])
  s.closePath()
  return s
}

function Ridge({ f, y }: { f: GridForecast; y: (v: number) => number }) {
  const n = f.p50.length
  const geom = useMemo(() => {
    const xs = f.p50.map((_, i) => xOf(i, n))
    const top = f.p50.map((v) => y(v ?? 0))
    const g = new THREE.ExtrudeGeometry(areaShape(xs, top, xs.map(() => 0)), { depth: 0.18, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.02, bevelSegments: 1, curveSegments: 4 })
    g.translate(0, 0, Z_RIDGE)
    return g
  }, [f, n, y])
  const mist = useMemo(() => {
    const xs = f.p50.map((_, i) => xOf(i, n))
    return new THREE.ShapeGeometry(areaShape(xs, f.p90.map((v) => y(v ?? 0)), f.p10.map((v) => y(v ?? 0))))
  }, [f, n, y])
  return (
    <group>
      <mesh geometry={geom} castShadow receiveShadow>
        <meshStandardMaterial color="#2F5A4B" roughness={0.9} />
      </mesh>
      <mesh geometry={mist} position={[0, 0, Z_RIDGE + 0.32]}>
        <meshBasicMaterial color={C.turquoise} transparent opacity={0.32} depthWrite={false} />
      </mesh>
      {/* paper edge along the median: the line you actually read */}
      <Line points={f.p50.map((v, i) => [xOf(i, n), y(v ?? 0), Z_RIDGE + 0.36] as [number, number, number])} color={C.paper} lineWidth={2.6} />
    </group>
  )
}

function PowerLine({ f, y }: { f: GridForecast; y: (v: number) => number }) {
  const n = f.p50.length
  const pts = useMemo(() => (f.fingrid_forecast ?? []).map((v, i) => (v == null ? null : new THREE.Vector3(xOf(i, n), y(v), Z_RIDGE + 0.45)))
    .filter((p): p is THREE.Vector3 => p != null), [f, n, y])
  if (pts.length < 2) return null
  const pylons = pts.filter((_, k) => k % 3 === 0)
  return (
    <group>
      <Line points={pts} color={C.turquoise} lineWidth={2} />
      {pylons.map((p, k) => (
        <group key={k} position={[p.x, 0, p.z]}>
          <mesh position={[0, p.y / 2, 0]}><cylinderGeometry args={[0.008, 0.02, p.y, 6]} /><meshStandardMaterial color="#1B2A3A" /></mesh>
          <mesh position={[0, p.y, 0]}><boxGeometry args={[0.2, 0.018, 0.018]} /><meshStandardMaterial color="#1B2A3A" /></mesh>
        </group>
      ))}
    </group>
  )
}

const HOUSES = [-7.6, -5.9, -4.4, -2.5, -0.8, 1.1, 2.7, 4.6, 6.3, 7.9]

function Town({ glow, solar, snow }: { glow: number; solar: number; snow: boolean }) {
  const gable = useMemo(() => {
    const s = new THREE.Shape()
    s.moveTo(-0.42, 0); s.lineTo(0, 0.36); s.lineTo(0.42, 0); s.closePath()
    const g = new THREE.ExtrudeGeometry(s, { depth: 0.5, bevelEnabled: false })
    g.translate(0, 0, -0.25)
    return g
  }, [])
  return (
    <group position={[0, 0, 1.6]}>
      {HOUSES.map((x, k) => {
        const h = 0.55 + (k % 3) * 0.18
        return (
          <group key={k} position={[x, 0, (k % 2) * 0.35]}>
            <RoundedBox args={[0.8, h, 0.5]} radius={0.02} position={[0, h / 2, 0]} castShadow receiveShadow>
              <meshStandardMaterial color={k % 3 === 1 ? '#E9D9B8' : k % 3 === 2 ? '#D97E5C' : C.paper} roughness={0.85} />
            </RoundedBox>
            <mesh geometry={gable} position={[0, h, 0]} castShadow><meshStandardMaterial color={snow ? '#F4F7FA' : '#2E3D4F'} roughness={0.8} /></mesh>
            {/* windows: brightness follows the demand forecast at this hour */}
            {[-0.18, 0.18].map((wx) => (
              <mesh key={wx} position={[wx, h * 0.55, 0.252]}><planeGeometry args={[0.16, 0.16]} />
                <meshStandardMaterial color="#3A2E1C" emissive="#FFC766" emissiveIntensity={glow} /></mesh>
            ))}
            {/* rooftop panel: glows with solar surplus */}
            <mesh position={[0.12, h + 0.2, 0.13]} rotation={[-0.72, 0, 0]}><boxGeometry args={[0.34, 0.01, 0.2]} />
              <meshStandardMaterial color="#21406A" emissive={C.turquoise} emissiveIntensity={solar} roughness={0.3} /></mesh>
          </group>
        )
      })}
    </group>
  )
}

function Sky({ elev }: { elev: number }) {
  const { scene } = useThree()
  const day = new THREE.Color('#3E6C93'), night = new THREE.Color('#08121D'), dusk = new THREE.Color('#5A4A63')
  const t = Math.min(1, Math.max(0, (elev + 6) / 30))
  const col = t < 0.25 ? night.clone().lerp(dusk, t / 0.25) : dusk.clone().lerp(day, (t - 0.25) / 0.75)
  useEffect(() => { scene.background = col }, [scene, col])
  return null
}

function Beam({ x, top }: { x: number; top: number }) {
  return (
    <mesh position={[x, top / 2, Z_RIDGE + 0.6]}>
      <planeGeometry args={[0.07, Math.max(0.05, top)]} />
      <meshBasicMaterial color="#FFFFFF" transparent opacity={0.55} depthWrite={false} />
    </mesh>
  )
}

function Rig({ reducedMotion }: { reducedMotion: boolean }) {
  // a long lens straight on; a whisper of parallax with the pointer so the layers read as a diorama
  useFrame(({ camera, pointer }) => {
    const tx = reducedMotion ? 0 : pointer.x * 1.2
    camera.position.x += (tx - camera.position.x) * 0.05
    camera.lookAt(0, 2.1, 0)
  })
  return null
}

export default function Horizon3D({ f, hour, onHour, reducedMotion }: { f: GridForecast; hour: number; onHour: (i: number) => void; reducedMotion: boolean }) {
  const n = f.p50.length
  const y = useScale(f)
  const elev = elevation(f.hours_utc[hour])
  const sunUp = elev > 0
  const maxP = Math.max(1e-6, ...f.p50.map((v) => v ?? 0))
  const val = f.p50[hour] ?? 0
  const temp = f.drivers?.temp_c?.[hour]
  const glow = f.task === 'demand' ? 0.25 + 1.6 * (val / maxP) ** 2 : (sunUp ? 0.15 : 0.9)
  const solar = f.task === 'solar' ? 1.8 * (val / maxP) : 0.05
  const sunX = xOf(hour, n)
  const sunY = 4.4 + Math.max(-12, Math.min(55, elev)) * 0.035 // stays inside the sky band above the ridge
  const pick = (px: number) => {
    const i = Math.round(((px + W / 2) / W) * (n - 1))
    if (i >= 0 && i < n && i !== hour) onHour(i)
  }
  return (
    <Canvas shadows dpr={[1, 1.75]} camera={{ position: [0, 2.6, 62], fov: 11 }}
      aria-label="Tomorrow as a horizon: the ridge is the most likely value each hour, the mist around it the 80 percent range, the power line Fingrid's forecast. The flat view has the same numbers.">
      <Sky elev={elev} />
      <ambientLight intensity={sunUp ? 0.55 : 0.32} color={sunUp ? '#FFF6E6' : '#AFC3DA'} />
      <directionalLight position={[sunX, Math.max(1, sunY + 4), 8]} intensity={sunUp ? 1.5 : 0.35} color={sunUp ? '#FFE9C4' : '#C9D6E8'} castShadow
        shadow-mapSize={[2048, 2048]} shadow-camera-left={-12} shadow-camera-right={12} shadow-camera-top={8} shadow-camera-bottom={-3} />
      {/* drei Html drops the first portal root it mounts; this empty one absorbs that (see HouseScene). */}
      <Html><span /></Html>
      {/* table + hit plane for scrubbing */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[60, 30]} /><meshStandardMaterial color="#0E1D2C" roughness={1} /></mesh>
      <mesh position={[0, 3, Z_RIDGE + 0.7]} onPointerMove={(e) => pick(e.point.x)} onClick={(e) => pick(e.point.x)} visible={false}>
        <planeGeometry args={[W + 1, 8]} />
      </mesh>
      <mesh position={[sunX, sunY, -6]}>
        <sphereGeometry args={[sunUp ? 0.42 : 0.3, 24, 16]} />
        <meshBasicMaterial color={sunUp ? C.sun : C.moon} toneMapped={false} />
      </mesh>
      <Ridge f={f} y={y} />
      {f.task === 'demand' && <PowerLine f={f} y={y} />}
      <Beam x={xOf(hour, n)} top={y(f.p90[hour] ?? val) + 0.25} />
      <mesh position={[xOf(hour, n), y(val), Z_RIDGE + 0.62]}><sphereGeometry args={[0.09, 16, 12]} /><meshBasicMaterial color="#FFFFFF" toneMapped={false} /></mesh>
      <Town glow={glow} solar={solar} snow={temp != null && temp < 0} />
      {f.hours_local.map((h, i) => (i % 3 === 0 ? (
        <Html key={i} position={[xOf(i, n), -0.05, 2.9]} center zIndexRange={[10, 0]}><span className="hour-tick">{h}</span></Html>
      ) : null))}
      <Rig reducedMotion={reducedMotion} />
      <EffectComposer multisampling={4}>
        <TiltShift2 blur={0.12} taper={0.7} start={[0, 0.55]} end={[1, 0.55]} samples={10} />
        <Vignette offset={0.3} darkness={0.5} />
      </EffectComposer>
    </Canvas>
  )
}
