// Tomorrow as an instrument: the day's forecast as a lit ridge seen at three-quarters.
//   ridge (solid light) = most likely; haze = the 10-90 % range; dashed line = Fingrid's own forecast
//   the value axis starts at a stated floor with labelled gridlines, so the three separate visibly
// Neutral whites only: the flow colours (turquoise, amber, lilac, sun) keep their single meanings elsewhere.
// Hover or drag across the scene (or use the hour slider) to move through the day; a beam marks the hour.
import { Html, Line } from '@react-three/drei'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import type { GridForecast } from '../api'
import { num } from '../format'

const W = 18 // world width of the day
const HH = 6 // world height from the floor to the top gridline
const xOf = (i: number, n: number) => -W / 2 + (i / Math.max(1, n - 1)) * W

const nice = (v: number) => {
  const p = 10 ** Math.floor(Math.log10(Math.max(1e-9, v)))
  return [1, 2, 2.5, 5, 10].map((k) => k * p).find((s) => s >= v) ?? 10 * p
}

/** Value axis: floor and step chosen so the band fills the height (demand floor > 0, stated on the axis). */
export function axisOf(f: GridForecast) {
  const vals = [...f.p10, ...f.p90, ...(f.fingrid_forecast ?? [])].filter((v): v is number => v != null)
  const lo = vals.length ? Math.min(...vals) : 0
  const hi = vals.length ? Math.max(...vals) : 1
  const step = nice(Math.max(1e-6, (hi - (f.task === 'solar' ? 0 : lo)) / 3))
  const floor = f.task === 'solar' ? 0 : Math.floor(lo / step) * step
  const top = Math.max(floor + step, Math.ceil(hi / step) * step)
  const ticks: number[] = []
  for (let v = floor; v <= top + 1e-9; v += step) ticks.push(v)
  return { floor, top, ticks, y: (v: number) => ((Math.max(floor, v) - floor) / (top - floor)) * HH }
}

function shape(xs: number[], top: number[], bottom: number[]) {
  const s = new THREE.Shape()
  s.moveTo(xs[0], bottom[0])
  xs.forEach((x, i) => s.lineTo(x, top[i]))
  for (let i = xs.length - 1; i >= 0; i--) s.lineTo(xs[i], bottom[i])
  s.closePath()
  return s
}

function Forecast({ f, ax }: { f: GridForecast; ax: ReturnType<typeof axisOf> }) {
  const n = f.p50.length
  const xs = useMemo(() => f.p50.map((_, i) => xOf(i, n)), [f, n])
  const body = useMemo(() => {
    const g = new THREE.ExtrudeGeometry(shape(xs, f.p50.map((v) => ax.y(v ?? ax.floor)), xs.map(() => 0)), { depth: 0.5, bevelEnabled: false })
    g.translate(0, 0, -0.5)
    return g
  }, [f, xs, ax])
  const mist = useMemo(() => new THREE.ShapeGeometry(shape(xs, f.p90.map((v) => ax.y(v ?? ax.floor)), f.p10.map((v) => ax.y(v ?? ax.floor)))), [f, xs, ax])
  const p50 = useMemo(() => f.p50.map((v, i) => [xs[i], ax.y(v ?? ax.floor), 0.01] as [number, number, number]), [f, xs, ax])
  const tso = useMemo(() => (f.fingrid_forecast ?? []).map((v, i) => (v == null ? null : [xs[i], ax.y(v), 0.03] as [number, number, number]))
    .filter((p): p is [number, number, number] => p != null), [f, xs, ax])
  return (
    <group>
      <mesh geometry={body} receiveShadow castShadow>
        <meshStandardMaterial color="#16212B" roughness={0.85} />
      </mesh>
      <mesh geometry={mist} position={[0, 0, 0.02]}>
        <meshBasicMaterial color="#9DB0C2" transparent opacity={0.22} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      <Line points={p50} color="#F2F6FA" lineWidth={2.6} />
      {tso.length > 1 && <Line points={tso} color="#B8C6D3" lineWidth={1.4} dashed dashSize={0.18} gapSize={0.12} />}
    </group>
  )
}

function Axis({ f, ax }: { f: GridForecast; ax: ReturnType<typeof axisOf> }) {
  const unit = f.task === 'demand' ? 'MW' : 'kWh/site'
  const fmt = (v: number) => (f.task === 'demand' ? num(v) : v.toFixed(2))
  return (
    <group>
      {ax.ticks.map((v, k) => (
        <group key={v}>
          <Line points={[[-W / 2 - 0.3, ax.y(v), -0.55], [W / 2 + 0.3, ax.y(v), -0.55]]} color={k === 0 ? '#3A5168' : '#22323F'} lineWidth={1} />
          <Html position={[-W / 2 - 0.5, ax.y(v), -0.55]} zIndexRange={[10, 0]}>
            <span className="axis-tick">{fmt(v)}{k === ax.ticks.length - 1 ? ` ${unit}` : ''}</span>
          </Html>
        </group>
      ))}
    </group>
  )
}

/** Three-quarter view that fits the whole day, axis labels included, into the part of the canvas the panel leaves free. */
function Rig({ reducedMotion }: { reducedMotion: boolean }) {
  const { camera, size } = useThree()
  const covered = size.width > 960 ? 330 : 0 // on wide windows the instrument panel floats over the canvas
  const dist = Math.max(24, ((covered ? 42 : size.width < 440 ? 54 : 47) * size.height) / Math.max(200, size.width - covered))
  useEffect(() => {
    const cam = camera as THREE.PerspectiveCamera
    if (covered) cam.setViewOffset(size.width, size.height, covered / 2, 0, size.width, size.height)
    else cam.clearViewOffset()
    cam.updateProjectionMatrix()
  }, [camera, size, covered])
  // a whisper of parallax with the pointer
  useFrame(({ camera: c, pointer }) => {
    const tx = -dist * 0.24 + (reducedMotion ? 0 : pointer.x * 0.8)
    c.position.x += (tx - c.position.x) * 0.06
    c.position.y = dist * 0.22
    c.position.z = dist
    c.lookAt(-0.9, HH / 2 - 0.4, 0)
  })
  return null
}

export default function Horizon3D({ f, hour, onHour, reducedMotion }: { f: GridForecast; hour: number; onHour: (i: number) => void; reducedMotion: boolean }) {
  const n = f.p50.length
  const ax = useMemo(() => axisOf(f), [f])
  const val = f.p50[hour] ?? ax.floor
  const pick = (px: number) => {
    const i = Math.round(((px + W / 2) / W) * (n - 1))
    if (i >= 0 && i < n && i !== hour) onHour(i)
  }
  const w = typeof window !== 'undefined' ? window.innerWidth : 1280
  return (
    <Canvas shadows dpr={[1, 1.75]} camera={{ position: [-8, 7, 32], fov: 32 }}
      role="group" aria-label="Tomorrow's forecast as a lit ridge: the solid line is the most likely value each hour, the haze around it the 80 percent range, the dashed line Fingrid's forecast. The flat view has the same numbers.">
      <color attach="background" args={['#070B10']} />
      <ambientLight intensity={0.5} color="#DCE6EF" />
      <hemisphereLight args={['#C9D8E6', '#070B10', 0.45]} />
      <directionalLight position={[-6, 10, 9]} intensity={0.9} color="#E6EEF5" castShadow shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-12} shadow-camera-right={12} shadow-camera-top={8} shadow-camera-bottom={-3} />
      {/* drei Html drops the first portal root it mounts; this empty one absorbs that (see HouseScene). */}
      <Html><span /></Html>
      <mesh position={[0, 2.5, 0.4]} onPointerMove={(e) => pick(e.point.x)} onClick={(e) => pick(e.point.x)} visible={false}>
        <planeGeometry args={[W + 1, HH + 2]} />
      </mesh>
      <Axis f={f} ax={ax} />
      <Forecast f={f} ax={ax} />
      {/* the chosen hour: a beam and a marker on the ridge */}
      <mesh position={[xOf(hour, n), (ax.y(f.p90[hour] ?? val) + 0.3) / 2, 0.06]}>
        <planeGeometry args={[0.05, ax.y(f.p90[hour] ?? val) + 0.3]} />
        <meshBasicMaterial color="#FFFFFF" transparent opacity={0.5} depthWrite={false} />
      </mesh>
      <mesh position={[xOf(hour, n), ax.y(val), 0.08]}><sphereGeometry args={[0.1, 16, 12]} /><meshBasicMaterial color="#FFFFFF" toneMapped={false} /></mesh>
      {f.hours_local.map((h, i) => (i % (w < 961 ? 6 : 3) === 0 || i === n - 1 ? (
        <Html key={i} position={[xOf(i, n), -0.55, 0.6]} center zIndexRange={[10, 0]}><span className="hour-tick">{h}</span></Html>
      ) : null))}
      <Rig reducedMotion={reducedMotion} />
    </Canvas>
  )
}
