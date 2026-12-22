// The digital twin: the Blender house on an instrument floor, ringed by the day's price bars.
// Every animated or filled element is a projection of the solver run:
//   particle density ∝ interval-average kW, battery fill = stored / usable capacity,
//   panel glow ∝ solar used, rim bar height ∝ all-in buy price, rim colour = battery action.
// The sun marker on the rim is the light source; dragging it scrubs time without re-solving.
import { Grid, Line, OrbitControls, useGLTF } from '@react-three/drei'
import { drawnInSoftware, Handover, type Shared } from './handover'
import { Html } from './Html'
import { Warm } from './Warm'
import { Alone, Bare } from './alone'
import { grain, Sky, spotFade, weather, weathered } from './surface'
import { Canvas, useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import { useContext, useEffect } from 'react'
import { Suspense, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import type { Interval, Profile } from '../api'
import { C } from '../palette'
import { fmtTime } from '../format'
import { sunElevation } from './sun'

export type AssetId = 'house' | 'solar' | 'battery' | 'grid'

type Props = {
  intervals: Interval[]
  index: number
  onIndex: (i: number) => void
  profile: Profile
  selected: AssetId | null
  onSelect: (a: AssetId | null) => void
  reducedMotion: boolean
  resetKey: number
  paused?: boolean
  tiltShift?: boolean
}

const R = 6.2 // floor disc radius
const RIM = R + 0.75 // price-bar ring radius
const HOUSE_GLB = '/models/twin/house.glb' // own work, authored in Blender (tools/blender/build_models.py)
useGLTF.preload(HOUSE_GLB)
const GARDEN_GLB = '/models/twin/garden.glb'
useGLTF.preload(GARDEN_GLB)
const PINE_GLB = '/models/twin/pine.glb'
useGLTF.preload(PINE_GLB)
const S = 0.6 // model metres -> scene units (the 9 m house is ~5.4 units wide)
const K = S / 0.47 // anchors below were measured at S = 0.47

/** The same house stands in the village and on the map: half its width is what the scenes share. */
const SHARED: Shared = { market: { at: [0, 1.7, 0], r: 2.7 }, community: { at: [0, 1.7, 0], r: 2.7 } }

const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z)
// anchors, from the model's named empties (Blender x, y, z -> three x, z, -y, times S)
const A = {
  pv: V(0, 3.63, 0.56).multiplyScalar(K),
  inverter: V(2.19, 0.8, 0.19).multiplyScalar(K),
  battery: V(2.35, 0.89, -0.56).multiplyScalar(K),
  meter: V(2.3, 0.61, 0.75).multiplyScalar(K),
  kiosk: V(-5.2, 0.62, 2.6),
}
const PATHS = {
  grid: [A.kiosk, V(-1.2, 0.12, 3.4), A.meter],
  solar: [A.pv, V(3.3, 3.7, 1.15), A.inverter],
  battery: [A.inverter, V(3.5, 1.45, -0.13), A.battery],
}

/** Angle on the dial: interval 0 at the back (north), clockwise seen from above. */
const angleOf = (i: number, n: number) => -Math.PI / 2 + ((i + 0.5) / n) * Math.PI * 2
const onRim = (a: number, r = RIM) => V(Math.cos(a) * r, 0, Math.sin(a) * r)

function Flow({ path, kw, color, reverse, reducedMotion }: { path: THREE.Vector3[]; kw: number; color: string; reverse: boolean; reducedMotion: boolean }) {
  const curve = useMemo(() => new THREE.QuadraticBezierCurve3(path[0], path[1], path[2]), [path])
  const count = kw > 0.005 ? Math.min(36, Math.max(2, Math.round(kw * 4))) : 0
  const ref = useRef<THREE.InstancedMesh>(null)
  const tmp = useMemo(() => new THREE.Object3D(), [])
  useFrame(({ clock }) => {
    const m = ref.current
    if (!m) return
    const speed = reducedMotion ? 0 : 0.16 + Math.min(kw, 10) * 0.02
    for (let i = 0; i < count; i++) {
      let t = (i / count + clock.elapsedTime * speed) % 1
      if (reverse) t = 1 - t
      tmp.position.copy(curve.getPoint(t))
      tmp.scale.setScalar(0.065 + 0.03 * Math.sin(Math.PI * t))
      tmp.updateMatrix()
      m.setMatrixAt(i, tmp.matrix)
    }
    m.instanceMatrix.needsUpdate = true
  })
  const pts = useMemo(() => curve.getPoints(24), [curve])
  return (
    <group>
      <Line points={pts} color={count ? color : '#2C3A47'} lineWidth={count ? 1.4 : 1} transparent opacity={count ? 0.6 : 0.5} />
      {count > 0 && (
        <instancedMesh ref={ref} args={[undefined, undefined, count]} key={count}>
          <sphereGeometry args={[1, 10, 10]} />
          <meshBasicMaterial color={color} toneMapped={false} />
        </instancedMesh>
      )}
    </group>
  )
}

/** The Blender house with its data-driven parts lit from the solver run. */
function TwinHouse({ load, lit, pvFrac, batteryState }: { load: number; lit: boolean; pvFrac: number; batteryState: 'charge' | 'discharge' | 'idle' }) {
  const { scene } = useGLTF(HOUSE_GLB)
  const model = useMemo(() => {
    const m = scene.clone(true)
    m.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      mesh.castShadow = true
      mesh.receiveShadow = true
      mesh.material = weathered((mesh.material as THREE.Material).clone(), 1.7, 1.3)
    })
    return m
  }, [scene])
  useEffect(() => {
    model.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      const mat = mesh.material as THREE.MeshStandardMaterial
      if (mat.name === 'Twin_Glass') {
        mat.emissive.set('#FFB866') // the lit panes sit behind the frames, so the glass itself carries the glow, as in the village
        mat.emissiveIntensity = lit ? 0.3 + Math.min(1, load / 3) * 0.9 : 0.03
      } else if (mat.name === 'Emit_Window') {
        mat.emissive.set('#FFB866')
        mat.emissiveIntensity = lit ? 0.25 + Math.min(1, load / 3) * 1.6 : 0.04
      } else if (mat.name === 'Emit_Data') {
        mat.emissive.set(batteryState === 'charge' ? C.turquoise : batteryState === 'discharge' ? C.lime : '#33424F')
        mat.emissiveIntensity = batteryState === 'idle' ? 0.6 : 2.4
      } else if (mat.name === 'Twin_PV') {
        mat.emissive.set(C.sun)
        mat.emissiveIntensity = pvFrac * 0.55
      }
    })
  }, [model, load, lit, pvFrac, batteryState])
  return <primitive object={model} scale={S} />
}

/** The plot the house has in the village, with its hedge, fence and flower beds. Scenery: it stands for no data. */
function Plot({ day }: { day: number }) {
  const { scene } = useGLTF(GARDEN_GLB)
  const model = useMemo(() => {
    const m = scene.clone(true)
    m.traverse((o) => { o.castShadow = o.receiveShadow = true; const x = o as THREE.Mesh; if (x.isMesh) x.material = weathered((x.material as THREE.Material).clone(), 0.9, 0.5) })
    return m
  }, [scene])
  const turf = useMemo(() => { const t = grain(10); return weather(new THREE.MeshStandardMaterial({ roughness: 1, map: t, bumpMap: t, bumpScale: 0.6 }), { size: 1.9, amount: 0.22, other: [1.18, 1.08, 0.8] }) }, [])
  const meadow = useMemo(() => { const m = turf.clone(); m.transparent = true; m.alphaMap = spotFade(0.88); m.depthWrite = false; return weather(m, { size: 2.6, amount: 0.34, other: [1.25, 1.1, 0.75] }) }, [turf])
  turf.color.set('#24413A').lerp(new THREE.Color('#5C8A62'), day)
  meadow.color.set('#1A302A').lerp(new THREE.Color('#446A50'), day)
  return (
    <group>
      <mesh position={[0, 0.006, 0.29]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[7.36, 7.16]} /><primitive object={turf} attach="material" /></mesh>
      {/* the meadow round the plot ends before the price dial, which stays on its dark plinth */}
      <mesh position={[0, 0.003, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow renderOrder={-1}><circleGeometry args={[R + 0.35, 72]} /><primitive object={meadow} attach="material" /></mesh>
      <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]} scale={[8.2, 6.6, 1]} renderOrder={1}><planeGeometry /><meshBasicMaterial color="#040807" alphaMap={spotFade(0.4)} transparent opacity={0.38} depthWrite={false} /></mesh>
      <primitive object={model} scale={S} />
    </group>
  )
}

/** Forest beyond the dial, dark enough to leave the data alone, and open towards the viewer. */
function Forest() {
  const { scene } = useGLTF(PINE_GLB)
  const { parts, at } = useMemo(() => {
    const parts: { geometry: THREE.BufferGeometry; material: THREE.Material }[] = []
    scene.traverse((o) => {
      const x = o as THREE.Mesh
      if (!x.isMesh) return
      const k = (x.material as THREE.MeshStandardMaterial).clone(); k.color.lerp(new THREE.Color('#0A1218'), 0.66)
      parts.push({ geometry: x.geometry, material: weather(k, { size: 3, amount: 0.35, foot: 2.4 }) })
    })
    let seed = 5
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    const at: THREE.Matrix4[] = [], o = new THREE.Object3D()
    for (let i = 0; i < 900 && at.length < 90; i++) {
      const a = rnd() * Math.PI * 2, r = 10.4 + rnd() ** 1.4 * 9, x = Math.cos(a) * r, z = Math.sin(a) * r
      if (x * 0.5 + z * 0.87 > -4.5) continue // the camera stands to the south-east
      o.position.set(x, -0.02, z); o.rotation.y = rnd() * 6; o.scale.setScalar(S * (0.6 + rnd() * 0.5)); o.updateMatrix(); at.push(o.matrix.clone())
    }
    return { parts, at }
  }, [scene])
  const floor = useMemo(() => { const t = grain(30); return weather(new THREE.MeshStandardMaterial({ color: '#14241F', roughness: 1, map: t, transparent: true, alphaMap: spotFade(0.3), depthWrite: false }), { size: 3.2, amount: 0.4, other: [1.2, 1.05, 0.8] }) }, [])
  return <><mesh position={[-3, -0.015, -4]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={-3}><circleGeometry args={[27, 72]} /><primitive object={floor} attach="material" /></mesh>
    {parts.map((p) => <instancedMesh key={p.geometry.uuid} args={[p.geometry, p.material, at.length]} ref={(m) => { if (m) { at.forEach((s, i) => m.setMatrixAt(i, s)); m.instanceMatrix.needsUpdate = true } }} />)}</>
}

/** Model-style annotation: a leader line from the asset to a label. */
function Note({ from, to, children, tone, onClick, compact }: { from: THREE.Vector3; to: THREE.Vector3; children: React.ReactNode; tone?: string; onClick?: () => void; compact?: boolean }) {
  if (useContext(Bare)) return null
  return (
    <group>
      <Line points={[from, to]} color={tone ?? '#7C8FA0'} lineWidth={1} transparent opacity={0.7} />
      <mesh position={from}><sphereGeometry args={[0.04, 8, 8]} /><meshBasicMaterial color={tone ?? '#A3B4C3'} toneMapped={false} /></mesh>
      <Html position={to} center zIndexRange={[20, 0]}>
        <div className={`note${onClick ? ' is-button' : ''}${compact ? ' is-compact' : ''}`} style={tone ? ({ '--tone': tone } as React.CSSProperties) : undefined}
          onClick={onClick} onKeyDown={(e) => e.key === 'Enter' && onClick?.()} role={onClick ? 'button' : undefined} tabIndex={onClick ? 0 : undefined}>
          {children}
        </div>
      </Html>
    </group>
  )
}

function Selectable({ id, onSelect, children }: { id: AssetId; onSelect: (a: AssetId) => void; children: React.ReactNode }) {
  return (
    <group onClick={(e: ThreeEvent<MouseEvent>) => { e.stopPropagation(); onSelect(id) }}
      onPointerOver={(e) => { e.stopPropagation(); document.body.style.cursor = 'pointer' }}
      onPointerOut={() => { document.body.style.cursor = '' }}>
      {children}
    </group>
  )
}

const NUMERALS = new Map<string, THREE.CanvasTexture>()
function numeralTexture(text: string) {
  let tex = NUMERALS.get(text)
  if (!tex) {
    const c = document.createElement('canvas')
    c.width = 256
    c.height = 96
    const g = c.getContext('2d')!
    g.font = '500 58px "JetBrains Mono", ui-monospace, monospace'
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillStyle = 'rgba(163, 180, 195, 0.85)'
    g.fillText(text, 128, 50)
    tex = new THREE.CanvasTexture(c)
    tex.anisotropy = 8
    NUMERALS.set(text, tex)
  }
  return tex
}

function PriceRim({ intervals, index, onIndex, setDragging }: { intervals: Interval[]; index: number; onIndex: (i: number) => void; setDragging: (d: boolean) => void }) {
  const n = intervals.length
  const buys = intervals.map((x) => x.buy_eur_kwh)
  const lo = Math.min(0, ...buys)
  const hi = Math.max(...buys, 0.01)
  const h = (v: number) => (v >= 0 ? 0.08 + (v / hi) * 0.95 : -0.08 + (v / Math.abs(lo || 1)) * 0.35)
  const arc = (Math.PI * 2 * RIM) / n
  const pick = (e: ThreeEvent<PointerEvent>) => {
    const a = Math.atan2(e.point.z, e.point.x)
    const t = ((((a + Math.PI / 2) / (Math.PI * 2)) % 1) + 1) % 1
    onIndex(Math.min(n - 1, Math.floor(t * n)))
  }
  const dragging = useRef(false)
  const stop = () => { dragging.current = false; setDragging(false) }
  return (
    <group>
      {intervals.map((x, i) => {
        const a = angleOf(i, n)
        const p = onRim(a)
        const hh = h(buys[i])
        const charge = x.charge_kw > 0.01
        const dis = x.discharge_kw > 0.01
        const col = charge ? C.turquoise : dis ? C.lime : buys[i] < 0 ? C.lilac : '#3B5368'
        const top = Math.max(hh, 0)
        return (
          <group key={i}>
            <mesh position={[p.x, hh / 2, p.z]} rotation={[0, -a, 0]} castShadow>
              <boxGeometry args={[0.3, Math.abs(hh), Math.max(0.03, arc * 0.6)]} />
              <meshStandardMaterial color={col} emissive={col} emissiveIntensity={charge || dis ? 0.9 : i === index ? 0.5 : 0.15} roughness={0.5} toneMapped={!(charge || dis)} />
            </mesh>
            {dis && (
              <mesh position={[p.x, top + 0.05, p.z]} rotation={[0, -a, 0]}>
                <boxGeometry args={[0.32, 0.015, Math.max(0.03, arc * 0.6)]} />
                <meshBasicMaterial color="#E8EEF3" toneMapped={false} />
              </mesh>
            )}
          </group>
        )
      })}
      {intervals.map((x, i) => {
        // the dial always starts at local midnight (interval 0); numerals are engraved flat into the plinth
        const t = i === 0 ? '00:00' : fmtTime(x.start_utc)
        if (!['00:00', '06:00', '12:00', '18:00'].includes(t)) return null
        const a = angleOf(i, n)
        const p = onRim(a, RIM + 1.25)
        return (
          <mesh key={`h-${t}`} position={[p.x, 0.004, p.z]} rotation={[-Math.PI / 2, 0, 0]}>
            <planeGeometry args={[1.3, 0.48]} />
            <meshBasicMaterial map={numeralTexture(t)} transparent depthWrite={false} toneMapped={false} />
          </mesh>
        )
      })}
      {/* invisible drag surface over the rim */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.25, 0]}
        onPointerDown={(e) => { e.stopPropagation(); dragging.current = true; setDragging(true); pick(e) }}
        onPointerMove={(e) => { if (dragging.current) pick(e) }}
        onPointerUp={stop}
        onPointerLeave={() => dragging.current && stop()}
        onPointerOver={() => { document.body.style.cursor = 'grab' }}
        onPointerOut={() => { document.body.style.cursor = '' }}>
        <ringGeometry args={[RIM - 0.5, RIM + 0.7, 96]} />
        <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>
    </group>
  )
}

export function World(props: Props & { setDragging: (d: boolean) => void; plain: boolean }) {
  const invalidate = useThree((st) => st.invalidate)
  useEffect(() => invalidate()) // a canvas drawing on demand does not notice what effects change
  const { intervals, index, profile, selected, onSelect, reducedMotion } = props
  const iv = intervals[index]
  const n = intervals.length
  const elev = sunElevation(iv.start_utc)
  const day = Math.max(0, Math.min(1, (elev + 0.05) / 0.35))
  const orb = onRim(angleOf(index, n), RIM)
  const orbY = 1.4 + Math.max(0, elev) * 5
  const lightPos: [number, number, number] = [orb.x * 1.6, day > 0 ? 3 + Math.max(0, elev) * 14 : 9, orb.z * 1.6]

  const bat = profile.battery
  const cap = bat?.capacity_kwh ?? 0
  const fill = cap > 0 ? Math.min(1, Math.max(0, iv.soc_end_kwh / cap)) : 0
  const reserveFrac = cap > 0 && bat ? bat.reserve_kwh / cap : 0
  const kwp = profile.solar.capacity_kwp
  const pvFrac = kwp > 0 ? iv.pv_used_kw / kwp : 0
  const lit = day < 0.35, bare = useContext(Bare)
  const fmt = (x: number) => (x < 0.005 ? '0' : x.toFixed(x < 10 ? 2 : 1))
  const sel = (id: AssetId) => onSelect(selected === id ? null : id)
  const narrow = useThree((st) => st.size.width) < 440

  return (
    <>
      {!bare && <><Sky k={0.25 + day * 0.35} />
      <ambientLight intensity={0.45 + day * 0.1} color="#DCE6EF" />
      <hemisphereLight args={['#C9D8E6', '#0A0F14', 0.55]} />
      {/* studio key + rim: the twin is always legible; time of day is the sun marker and the data, not darkness */}
      <directionalLight position={[-9, 14, 10]} intensity={0.9} color="#E6EEF5" />
      <directionalLight position={[8, 6, -10]} intensity={0.5} color="#7FA8C9" />
      <directionalLight position={lightPos} intensity={day > 0 ? 0.35 + day * 2 : 0.4} color={day > 0.1 ? '#FFE9C4' : '#A9BCE0'} castShadow
        shadow-mapSize={[2048, 2048]} shadow-camera-left={-10} shadow-camera-right={10} shadow-camera-top={10} shadow-camera-bottom={-10} shadow-bias={-0.0004} />

      {/* instrument floor: a dark disc with a fine survey grid, the price dial around it */}
      <mesh position={[0, -0.02, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[40, 64]} />
        <meshBasicMaterial color="#070B10" toneMapped={false} />
      </mesh></>}
      <mesh position={[0, -0.01, 0]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={-2}>
        <circleGeometry args={[R + 1.9, 96]} />
        <meshBasicMaterial color="#0B1118" toneMapped={false} transparent />
      </mesh>
      <Grid position={[0, 0, 0]} args={[2 * R, 2 * R]} cellSize={0.5} cellThickness={0.5} cellColor="#1A2632"
        sectionSize={2.5} sectionThickness={0.9} sectionColor="#24394A" fadeDistance={R * 1.6} fadeStrength={2} infiniteGrid={false} />
      <Line points={Array.from({ length: 129 }, (_, k) => V(Math.cos((k / 128) * Math.PI * 2) * (R + 0.2), 0.005, Math.sin((k / 128) * Math.PI * 2) * (R + 0.2)))}
        color="#2C4356" lineWidth={1} />

      <PriceRim intervals={intervals} index={index} onIndex={props.onIndex} setDragging={props.setDragging} />

      {/* the sun's position for this quarter-hour: the light source and the time marker */}
      <group position={[orb.x, orbY, orb.z]}>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.24, 0.06, 10, 32]} />
          <meshBasicMaterial color={C.sun} toneMapped={false} />
        </mesh>
      </group>
      <Line points={[V(orb.x, 0, orb.z), V(orb.x, orbY - 0.2, orb.z)]} color="#7C8FA0" lineWidth={1} transparent opacity={0.6} dashed dashSize={0.12} gapSize={0.08} />

      <Selectable id="house" onSelect={sel}>
        <Suspense fallback={null}>
          <TwinHouse load={iv.load_kw} lit={lit} pvFrac={kwp > 0 ? pvFrac : 0}
            batteryState={iv.charge_kw > 0.005 ? 'charge' : iv.discharge_kw > 0.005 ? 'discharge' : 'idle'} />
          <Plot day={day} />{!props.plain && <Forest />}
          <Handover id="household" shared={SHARED} />
        </Suspense>
      </Selectable>
      {kwp > 0 && (
        <Selectable id="solar" onSelect={sel}>
          {/* hit area over the roof array */}
          <mesh position={[0, 4.0, 0.96]} rotation={[-0.95, 0, 0]} visible={false}><planeGeometry args={[5.2, 2.2]} /></mesh>
        </Selectable>
      )}

      {bat && cap > 0 && (
        <Selectable id="battery" onSelect={sel}>
          {/* state of charge as a column of light beside the cabinet; amber tick = reserve */}
          <group position={[3.75, 0, -0.72]}>
            <mesh position={[0, 0.9, 0]}>
              <cylinderGeometry args={[0.13, 0.13, 1.8, 24, 1, true]} />
              <meshStandardMaterial color="#9DB0C0" transparent opacity={0.12} roughness={0.1} side={THREE.DoubleSide} depthWrite={false} />
            </mesh>
            <mesh position={[0, 0.02 + (1.76 * fill) / 2, 0]}>
              <cylinderGeometry args={[0.1, 0.1, Math.max(0.001, 1.76 * fill), 24]} />
              <meshStandardMaterial color={C.turquoise} emissive={C.turquoise} emissiveIntensity={0.9} toneMapped={false} />
            </mesh>
            <mesh position={[0, 0.02 + 1.76 * reserveFrac, 0]} rotation={[Math.PI / 2, 0, 0]}>
              <torusGeometry args={[0.15, 0.012, 6, 32]} />
              <meshBasicMaterial color={C.amber} toneMapped={false} />
            </mesh>
          </group>
        </Selectable>
      )}

      <Selectable id="grid" onSelect={sel}>
        {/* substation kiosk where the house meets the distribution grid */}
        <group position={[-5.2, 0, 2.6]}>
          <mesh position={[0, 0.42, 0]} castShadow receiveShadow>
            <boxGeometry args={[0.9, 0.84, 0.62]} />
            <meshStandardMaterial color="#1A2129" roughness={0.8} />
          </mesh>
          <mesh position={[0, 0.62, 0.312]}>
            <planeGeometry args={[0.6, 0.04]} />
            <meshBasicMaterial color={iv.import_kw > 0.005 ? C.amber : iv.export_kw > 0.005 ? C.lilac : '#33424F'} toneMapped={false} />
          </mesh>
        </group>
      </Selectable>

      <Flow path={PATHS.grid} kw={iv.import_kw > 0 ? iv.import_kw : iv.export_kw} color={iv.import_kw > 0 ? C.amber : C.lilac} reverse={iv.import_kw <= 0} reducedMotion={reducedMotion} />
      {kwp > 0 && <Flow path={PATHS.solar} kw={iv.pv_used_kw} color={C.sun} reverse={false} reducedMotion={reducedMotion} />}
      {bat && cap > 0 && (
        <Flow path={PATHS.battery} kw={iv.charge_kw > 0 ? iv.charge_kw : iv.discharge_kw} color={iv.charge_kw > 0 ? C.turquoise : C.lime} reverse={iv.charge_kw <= 0} reducedMotion={reducedMotion} />
      )}

      <Note from={V(-5.2, 0.9, 2.6)} to={V(-5.6, 2.6, 3.4)} tone={iv.import_kw > 0.005 ? C.amber : iv.export_kw > 0.005 ? C.lilac : undefined} onClick={() => sel('grid')} compact={narrow && selected !== 'grid'}>
        <b>{iv.import_kw > 0.005 ? `Buying ${fmt(iv.import_kw)} kW` : iv.export_kw > 0.005 ? `Selling ${fmt(iv.export_kw)} kW` : 'Grid idle'}</b>
        {selected === 'grid' && <span>{(iv.buy_eur_kwh * 100).toFixed(1)} c/kWh to buy, {(iv.sell_eur_kwh * 100).toFixed(1)} c/kWh to sell. Spot {iv.price_eur_mwh.toFixed(2)} €/MWh. Fuse {profile.grid.import_limit_kw} kW.</span>}
      </Note>
      <Note from={V(-1.5, 3.3, 0.26)} to={V(-3.6, 4.2, 1.6)} onClick={() => sel('house')} compact={narrow && selected !== 'house'}>
        <b>Home uses {fmt(iv.load_kw)} kW</b>
        {selected === 'house' && <span>{profile.consumption.annual_kwh.toLocaleString('en-GB')} kWh a year, {profile.consumption.heating === 'none' ? 'not electrically heated' : profile.consumption.heating.replace('_', ' ')}. This quarter-hour costs €{iv.cost_eur.toFixed(3)}. {profile.synthetic ? 'Synthetic profile.' : 'Your data.'}</span>}
      </Note>
      {kwp > 0 && (
        <Note from={A.pv} to={V(1.9, 6.4, 0.7)} tone={iv.pv_used_kw > 0.005 ? C.sun : undefined} onClick={() => sel('solar')} compact={narrow && selected !== 'solar'}>
          <b>Solar {fmt(iv.pv_used_kw)} kW</b>
          {selected === 'solar' && <span>{kwp} kWp array. Modelled {fmt(iv.pv_available_kw)} kW, curtailed {fmt(iv.pv_available_kw - iv.pv_used_kw)} kW.</span>}
        </Note>
      )}
      {bat && cap > 0 && (
        <Note from={V(3.75, 1.85, -0.72)} to={V(5.9, 4.6, -0.6)} tone={iv.discharge_kw > 0.005 ? C.lime : C.turquoise} onClick={() => sel('battery')} compact={narrow && selected !== 'battery'}>
          <b>{iv.charge_kw > 0.005 ? `Charging ${fmt(iv.charge_kw)} kW` : iv.discharge_kw > 0.005 ? `Discharging ${fmt(iv.discharge_kw)} kW` : 'Holding'}</b>
          <span className="note-line">{iv.soc_end_kwh.toFixed(1)} of {cap} kWh stored</span>
          {selected === 'battery' && <span>Limit {bat.max_charge_kw} kW, reserve {bat.reserve_kwh} kWh, {Math.round(bat.eta_charge * bat.eta_discharge * 100)}% round trip, wear {(bat.wear_eur_per_kwh * 100).toFixed(1)} c/kWh.</span>}
        </Note>
      )}
    </>
  )
}

/** Keep the whole island in frame on narrow (portrait) screens by zooming out with the aspect ratio. */
function FitToAspect() {
  const { camera, size } = useThree()
  useEffect(() => {
    const aspect = size.width / size.height
    const cam = camera as THREE.PerspectiveCamera
    cam.zoom = window.innerWidth < 961 ? Math.min(1.25, Math.max(0.6, aspect * 1.05)) : size.width < 1180 ? 0.8 : 1 // narrow: the scene is a band above the instruments
    cam.updateProjectionMatrix()
  }, [camera, size])
  return null
}

export default function HouseScene(props: Props) {
  const alone = useContext(Alone)
  const [software] = useState(drawnInSoftware) // then draw only when something changes, without shadows or forest: beads stand still, the page answers
  const [dragging, setDragging] = useState(false)
  const [ready, setReady] = useState(false)
  // on wide screens the model sits left of the receipt; on narrow screens it is centred
  const w = typeof window !== 'undefined' ? window.innerWidth : 1440
  const target: [number, number, number] = w < 961 ? [0, 0.8, 0.6] : alone ? [0.5, 0.6, 2.1] : w < 1180 ? [3.2, 0.6, 2.0] : [2.2, 0.6, 1.2]
  return (<>
    {!ready && <div className="stage-loading">Setting up the model…</div>}
    <Canvas frameloop={props.paused || !ready ? 'never' : software ? 'demand' : 'always'} shadows={!software} resize={{ offsetSize: true }} dpr={software ? 1 : [1, 1.75]} gl={{ antialias: true }}
      camera={{ position: [17, 34, 30], fov: 23, near: 1, far: 160 }}
      onPointerMissed={() => props.onSelect(null)}
      role="group" aria-label="3D digital twin of the house. Drag around the rim to move through the day; the 2D view offers the same data as a table.">
      <color attach="background" args={['#070B10']} />
      <fog attach="fog" args={['#070B10', 52, 95]} />
      <FitToAspect />
      <World {...props} setDragging={setDragging} plain={software} />
      <Suspense fallback={null}><Warm files={[HOUSE_GLB, GARDEN_GLB, PINE_GLB]} inEffects={false} onReady={() => setReady(true)} /></Suspense>
      <OrbitControls key={props.resetKey} enabled={!dragging} target={target} enablePan={false} minDistance={26} maxDistance={64}
        maxPolarAngle={1.1} minPolarAngle={0.35} />
    </Canvas>
  </>)
}
