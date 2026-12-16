// The maquette: a round island on a navy plinth, ringed by the day's price bars.
// Every animated or filled element is a projection of the solver run:
//   particle density ∝ interval-average kW, battery fill = stored / usable capacity,
//   panel glow ∝ solar used, rim bar height ∝ all-in buy price, rim colour = battery action.
// The sun marker on the rim is the light source; dragging it scrubs time without re-solving.
import { Clone, Html, Line, OrbitControls, useGLTF } from '@react-three/drei'
import { Canvas, useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import { useEffect } from 'react'
import { EffectComposer, TiltShift2, Vignette } from '@react-three/postprocessing'
import { Suspense, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import type { Interval, Profile } from '../api'
import { C } from '../palette'
import { fmtTime } from '../format'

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

const R = 6.2 // island radius
const RIM = R + 0.75 // price-bar ring radius
const PF = '/models/polyfork/'
const MODELS = {
  spruce: `${PF}snow-laden-spruce-36716e.glb`,
  birch: `${PF}birch-tree-181b33.glb`,
  pine: `${PF}young-pine-0d7695.glb`,
  pole: `${PF}timber-utility-pole-a93693.glb`,
  logs: `${PF}snow-capped-log-pile-8719e7.glb`,
  fence: `${PF}low-wooden-fence-run-33d96a.glb`,
  rock: `${PF}medium-rock-e08405.glb`,
  mat: `${PF}dwarf-pine-mat-faee77.glb`,
}
Object.values(MODELS).forEach((m) => useGLTF.preload(m))
const M_PER_UNIT = 0.36 // Polyfork models are in metres; one scene unit ≈ 2.8 m

const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z)
const POLE_TOP = V(-5.0, 3.0, 1.3)
const PATHS = {
  grid: [POLE_TOP, V(-3.6, 2.5, 1.1), V(-2.15, 1.45, 0.9)],
  solar: [V(0.3, 2.65, 0.95), V(0.6, 2.1, 1.2), V(0.6, 1.2, 1.55)],
  battery: [V(1.6, 0.9, 1.56), V(2.2, 1.5, 1.8), V(2.85, 1.25, 2.1)],
}

/** Angle on the dial: interval 0 at the back (north), clockwise seen from above. */
const angleOf = (i: number, n: number) => -Math.PI / 2 + ((i + 0.5) / n) * Math.PI * 2
const onRim = (a: number, r = RIM) => V(Math.cos(a) * r, 0, Math.sin(a) * r)

function localMonth(iso: string) {
  return Number(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Helsinki', month: 'numeric' }).format(new Date(iso)))
}

/** Approximate solar elevation for Helsinki (lighting only; solar *output* comes from the model). */
function sunElevation(iso: string): number {
  const d = new Date(iso)
  const start = Date.UTC(d.getUTCFullYear(), 0, 0)
  const doy = (d.getTime() - start) / 86400000
  const decl = 23.44 * Math.sin(((2 * Math.PI) / 365) * (doy - 81)) * (Math.PI / 180)
  const hourUtc = d.getUTCHours() + d.getUTCMinutes() / 60
  const ha = ((hourUtc + 24.94 / 15 - 12) * 15 * Math.PI) / 180
  const lat = (60.17 * Math.PI) / 180
  return Math.asin(Math.sin(lat) * Math.sin(decl) + Math.cos(lat) * Math.cos(decl) * Math.cos(ha))
}

function ModelInner({ url, p, s = 1, r = 0 }: { url: string; p: [number, number, number]; s?: number; r?: number }) {
  const { scene } = useGLTF(url)
  return <Clone object={scene} position={p} scale={s * M_PER_UNIT} rotation={[0, r, 0]} castShadow receiveShadow />
}
/** Scenery streams in on its own; the solver-driven parts of the model never wait for it. */
function Model(props: { url: string; p: [number, number, number]; s?: number; r?: number }) {
  return <Suspense fallback={null}><ModelInner {...props} /></Suspense>
}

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
      <Line points={pts} color={count ? color : C.slate} lineWidth={count ? 1.6 : 1} transparent opacity={count ? 0.55 : 0.35} />
      {count > 0 && (
        <instancedMesh ref={ref} args={[undefined, undefined, count]} key={count}>
          <sphereGeometry args={[1, 10, 10]} />
          <meshBasicMaterial color={color} toneMapped={false} />
        </instancedMesh>
      )}
    </group>
  )
}

// Gable roof: triangle (depth z, height y) extruded along x. Slope ≈ 37°.
function prism(w: number, d: number, h: number) {
  const sh = new THREE.Shape()
  sh.moveTo(-d / 2, 0)
  sh.lineTo(d / 2, 0)
  sh.lineTo(0, h)
  sh.closePath()
  const g = new THREE.ExtrudeGeometry(sh, { depth: w, bevelEnabled: false })
  g.rotateY(Math.PI / 2)
  g.translate(-w / 2, 0, 0)
  return g
}
const ROOF = prism(4.6, 3.6, 1.35)
const ROOF_SNOW = prism(4.62, 3.62, 1.37)

/** Model-style annotation: a leader line from the asset to a label. */
function Note({ from, to, children, tone, onClick, compact }: { from: THREE.Vector3; to: THREE.Vector3; children: React.ReactNode; tone?: string; onClick?: () => void; compact?: boolean }) {
  return (
    <group>
      <Line points={[from, to]} color={tone ?? C.ivory} lineWidth={1} transparent opacity={0.7} />
      <mesh position={from}><sphereGeometry args={[0.045, 8, 8]} /><meshBasicMaterial color={tone ?? C.ivory} /></mesh>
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
    g.font = '700 64px "Schibsted Grotesk", system-ui, sans-serif'
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillStyle = 'rgba(242, 236, 220, 0.78)'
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
        const col = i === index ? C.ivory : charge ? C.turquoise : dis ? C.teal : buys[i] < 0 ? C.lilac : C.slate
        const top = -0.25 + Math.max(hh, 0)
        return (
          <group key={i}>
            <mesh position={[p.x, -0.25 + hh / 2, p.z]} rotation={[0, -a, 0]} castShadow>
              <boxGeometry args={[i === index ? 0.5 : 0.3, Math.abs(hh), Math.max(0.03, arc * 0.6)]} />
              <meshStandardMaterial color={col} emissive={col} emissiveIntensity={i === index ? 0.55 : charge ? 0.3 : dis ? 0.15 : 0} roughness={0.6} />
            </mesh>
            {dis && i !== index && (
              <mesh position={[p.x, top + 0.05, p.z]} rotation={[0, -a, 0]}>
                <boxGeometry args={[0.34, 0.07, Math.max(0.03, arc * 0.6)]} />
                <meshStandardMaterial color={C.ivory} />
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
          <mesh key={`h-${t}`} position={[p.x, -0.245, p.z]} rotation={[-Math.PI / 2, 0, 0]}>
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

function World(props: Props & { setDragging: (d: boolean) => void }) {
  const { intervals, index, profile, selected, onSelect, reducedMotion } = props
  const iv = intervals[index]
  const n = intervals.length
  const month = localMonth(iv.start_utc)
  const winter = month <= 3 || month >= 11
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
  const lit = day < 0.35
  const fmt = (x: number) => (x < 0.005 ? '0' : x.toFixed(x < 10 ? 2 : 1))
  const sel = (id: AssetId) => onSelect(selected === id ? null : id)
  const panels = Math.min(12, Math.max(2, Math.round(kwp * 1.6)))
  const narrow = useThree((st) => st.size.width) < 1100

  return (
    <>
      {/* drei <Html> under React 19 sometimes drops the first Html root created in a tree (its root is unmounted
          mid-render). An empty first instance absorbs that, so every real label survives. */}
      <Html position={[0, -50, 0]}><span aria-hidden="true" /></Html>
      <ambientLight intensity={0.42 + day * 0.3} color={day > 0.2 ? '#FFF6E6' : '#9DB3D6'} />
      <hemisphereLight args={[day > 0.2 ? '#CFE3F5' : '#3A5578', C.navy, 0.35 + day * 0.25]} />
      <directionalLight position={lightPos} intensity={day > 0 ? 0.35 + day * 1.5 : 0.4} color={day > 0.1 ? '#FFE9C4' : '#A9BCE0'} castShadow
        shadow-mapSize={[2048, 2048]} shadow-camera-left={-10} shadow-camera-right={10} shadow-camera-top={10} shadow-camera-bottom={-10} shadow-bias={-0.0004} />

      {/* the table the model stands on */}
      <mesh position={[0, -0.96, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[40, 64]} />
        <meshStandardMaterial color="#0B1724" roughness={0.95} />
      </mesh>
      {/* plinth + island */}
      <mesh position={[0, -0.6, 0]} receiveShadow>
        <cylinderGeometry args={[R + 1.75, R + 1.95, 0.7, 96]} />
        <meshStandardMaterial color={C.plinth} roughness={0.85} />
      </mesh>
      <mesh position={[0, -0.2, 0]} receiveShadow castShadow>
        <cylinderGeometry args={[R, R + 0.15, 0.4, 72]} />
        <meshStandardMaterial color={winter ? '#D5DDE2' : '#3E6448'} roughness={0.95} />
      </mesh>
      <mesh position={[0, 0.001, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[R, 72]} />
        <meshStandardMaterial color={winter ? C.snow : C.moss} roughness={1} />
      </mesh>
      <mesh position={[-1.5, 0.012, 3.3]} rotation={[-Math.PI / 2, 0, 0.12]} receiveShadow>
        <planeGeometry args={[0.9, 3.6]} />
        <meshStandardMaterial color={winter ? '#C9D2D8' : '#A39A86'} roughness={1} />
      </mesh>

      <PriceRim intervals={intervals} index={index} onIndex={props.onIndex} setDragging={props.setDragging} />

      {/* the sun / moon on the rim is the light source */}
      <group position={[orb.x, orbY, orb.z]}>
        <mesh>
          <sphereGeometry args={[0.26, 24, 24]} />
          <meshBasicMaterial color={day > 0.05 ? C.sun : C.moon} toneMapped={false} />
        </mesh>
        <pointLight color={day > 0.05 ? C.sun : C.moon} intensity={1.4} distance={5} />
      </group>
      <Line points={[V(orb.x, 0, orb.z), V(orb.x, orbY - 0.26, orb.z)]} color={C.ivory} lineWidth={1} transparent opacity={0.5} dashed dashSize={0.12} gapSize={0.08} />

      {/* house */}
      <Selectable id="house" onSelect={sel}>
        <mesh position={[0, 0.12, 0]} receiveShadow castShadow>
          <boxGeometry args={[4.4, 0.24, 3.2]} />
          <meshStandardMaterial color="#3B4B5C" />
        </mesh>
        <mesh position={[0, 1.15, 0]} castShadow receiveShadow>
          <boxGeometry args={[4.2, 1.9, 3.0]} />
          <meshStandardMaterial color={C.ivory} roughness={0.9} />
        </mesh>
        <mesh geometry={ROOF} position={[0, 2.1, 0]} castShadow>
          <meshStandardMaterial color={C.roof} flatShading roughness={0.7} />
        </mesh>
        {winter && (
          <mesh geometry={ROOF_SNOW} position={[0, 2.13, -0.18]} scale={[1, 0.97, 0.9]}>
            <meshStandardMaterial color={C.snow} flatShading roughness={1} />
          </mesh>
        )}
        <mesh position={[1.2, 3.05, -0.55]} castShadow>
          <boxGeometry args={[0.34, 0.9, 0.34]} />
          <meshStandardMaterial color="#5A3E33" />
        </mesh>
        {[-0.45, 0.75].map((x) => (
          <group key={x} position={[x, 1.3, 1.505]}>
            <mesh><planeGeometry args={[0.62, 0.74]} /><meshStandardMaterial color={C.roof} /></mesh>
            <mesh position={[0, 0, 0.004]}>
              <planeGeometry args={[0.5, 0.62]} />
              <meshStandardMaterial color={lit ? '#FFD88A' : '#2C4157'} emissive={lit ? '#FFB24D' : '#000'}
                emissiveIntensity={lit ? 0.35 + Math.min(1, iv.load_kw / 3) * 1.1 : 0} />
            </mesh>
          </group>
        ))}
        <mesh position={[-1.45, 0.78, 1.506]}>
          <planeGeometry args={[0.6, 1.2]} />
          <meshStandardMaterial color={C.forest} />
        </mesh>
        <mesh position={[-1.45, 0.2, 1.75]} castShadow receiveShadow>
          <boxGeometry args={[0.9, 0.16, 0.5]} />
          <meshStandardMaterial color="#6E5A47" />
        </mesh>
        <mesh position={[-2.12, 1.35, 0.9]}>
          <boxGeometry args={[0.06, 0.42, 0.32]} />
          <meshStandardMaterial color="#8A97A6" />
        </mesh>
      </Selectable>

      {kwp > 0 && (
        <Selectable id="solar" onSelect={sel}>
          <group position={[0, 2.8, 0.86]} rotation={[-0.92, 0, 0]}>
            {/* output shows as a thin glow around each cell, never by recolouring the cells */}
            {Array.from({ length: panels }).map((_, i) => {
              const cols = Math.min(6, panels)
              const r = Math.floor(i / cols)
              const c = i % cols
              return (
                <group key={i} position={[(c - (cols - 1) / 2) * 0.62, panels > 6 ? (r - 0.5) * 0.66 : 0, 0.06]}>
                  <mesh position={[0, 0, -0.02]}>
                    <boxGeometry args={[0.61, 0.65, 0.02]} />
                    <meshStandardMaterial color="#0B1626" emissive={C.sun} emissiveIntensity={pvFrac * 1.4} />
                  </mesh>
                  <mesh castShadow>
                    <boxGeometry args={[0.56, 0.6, 0.05]} />
                    <meshStandardMaterial color="#14284A" metalness={0.6} roughness={0.25} />
                  </mesh>
                </group>
              )
            })}
          </group>
        </Selectable>
      )}

      {bat && cap > 0 && (
        <Selectable id="battery" onSelect={sel}>
          <group position={[2.85, 0.24, 2.1]}>
            <mesh position={[0, 0.7, 0]} castShadow>
              <boxGeometry args={[0.78, 1.4, 0.52]} />
              <meshPhysicalMaterial color="#E9E3D2" transparent opacity={0.42} roughness={0.2} />
            </mesh>
            <mesh position={[0, 0.06 + (1.28 * fill) / 2, 0]}>
              <boxGeometry args={[0.64, Math.max(0.001, 1.28 * fill), 0.4]} />
              <meshStandardMaterial color={C.turquoise} emissive={C.turquoise} emissiveIntensity={0.45} />
            </mesh>
            <mesh position={[0, 0.06 + 1.28 * reserveFrac, 0.27]}>
              <boxGeometry args={[0.8, 0.025, 0.02]} />
              <meshBasicMaterial color={C.amber} />
            </mesh>
          </group>
        </Selectable>
      )}

      <Selectable id="grid" onSelect={sel}>
        <Model url={MODELS.pole} p={[-5.0, 0, 1.3]} s={0.95} r={Math.PI / 2} />
      </Selectable>

      {/* scenery: Polyfork, CC BY 4.0 (see /models/CREDITS.md) */}
      {winter ? (
        <>
          <Model url={MODELS.spruce} p={[-3.6, 0, -3.4]} s={1.15} />
          <Model url={MODELS.spruce} p={[-1.4, 0, -4.7]} s={0.9} r={1.2} />
          <Model url={MODELS.spruce} p={[3.7, 0, -3.0]} s={1.25} r={2.1} />
          <Model url={MODELS.spruce} p={[4.9, 0, -0.4]} s={0.75} r={0.4} />
          <Model url={MODELS.logs} p={[-3.3, 0, -0.6]} s={1} r={Math.PI / 2} />
        </>
      ) : (
        <>
          <Model url={MODELS.pine} p={[-3.6, 0, -3.4]} s={1.6} />
          <Model url={MODELS.birch} p={[-1.4, 0, -4.7]} s={0.85} r={1.2} />
          <Model url={MODELS.birch} p={[3.7, 0, -3.0]} s={0.95} r={2.1} />
          <Model url={MODELS.pine} p={[4.9, 0, -0.4]} s={1.2} r={0.4} />
          <Model url={MODELS.mat} p={[-3.4, 0, -0.6]} s={0.9} />
        </>
      )}
      <Model url={MODELS.birch} p={[1.6, 0, -4.4]} s={0.7} r={0.7} />
      <Model url={MODELS.mat} p={[4.3, 0, 3.0]} s={0.7} r={1} />
      <Model url={MODELS.rock} p={[-4.3, 0, 3.4]} s={1.3} r={0.6} />
      <Model url={MODELS.rock} p={[2.0, 0, 4.4]} s={0.9} r={2.2} />
      {[-0.2, 1.0, 2.2, 3.4].map((x, i) => <Model key={i} url={MODELS.fence} p={[x - 0.6, 0, 4.9]} s={1.25} />)}

      <Flow path={PATHS.grid} kw={iv.import_kw > 0 ? iv.import_kw : iv.export_kw} color={iv.import_kw > 0 ? C.amber : C.lilac} reverse={iv.import_kw <= 0} reducedMotion={reducedMotion} />
      {kwp > 0 && <Flow path={PATHS.solar} kw={iv.pv_used_kw} color={C.sun} reverse={false} reducedMotion={reducedMotion} />}
      {bat && cap > 0 && (
        <Flow path={PATHS.battery} kw={iv.charge_kw > 0 ? iv.charge_kw : iv.discharge_kw} color={C.turquoise} reverse={iv.charge_kw <= 0} reducedMotion={reducedMotion} />
      )}

      <Note from={V(-5.0, 3.05, 1.3)} to={V(-5.4, 4.5, 2.4)} tone={iv.import_kw > 0.005 ? C.amber : iv.export_kw > 0.005 ? C.lilac : undefined} onClick={() => sel('grid')} compact={narrow && selected !== 'grid'}>
        <b>{iv.import_kw > 0.005 ? `Buying ${fmt(iv.import_kw)} kW` : iv.export_kw > 0.005 ? `Selling ${fmt(iv.export_kw)} kW` : 'Grid idle'}</b>
        {selected === 'grid' && <span>{(iv.buy_eur_kwh * 100).toFixed(1)} c/kWh to buy, {(iv.sell_eur_kwh * 100).toFixed(1)} c/kWh to sell. Spot {iv.price_eur_mwh.toFixed(2)} €/MWh. Fuse {profile.grid.import_limit_kw} kW.</span>}
      </Note>
      <Note from={V(-0.6, 3.4, -0.2)} to={V(-1.4, 5.0, -0.8)} onClick={() => sel('house')} compact={narrow && selected !== 'house'}>
        <b>Home uses {fmt(iv.load_kw)} kW</b>
        {selected === 'house' && <span>{profile.consumption.annual_kwh.toLocaleString('en-GB')} kWh a year, {profile.consumption.heating === 'none' ? 'not electrically heated' : profile.consumption.heating.replace('_', ' ')}. This quarter-hour costs €{iv.cost_eur.toFixed(3)}. {profile.synthetic ? 'Synthetic profile.' : 'Your data.'}</span>}
      </Note>
      {kwp > 0 && (
        <Note from={V(1.2, 2.95, 1.0)} to={V(2.2, 4.4, 0.4)} tone={iv.pv_used_kw > 0.005 ? C.sun : undefined} onClick={() => sel('solar')} compact={narrow && selected !== 'solar'}>
          <b>Solar {fmt(iv.pv_used_kw)} kW</b>
          {selected === 'solar' && <span>{kwp} kWp array. Modelled {fmt(iv.pv_available_kw)} kW, curtailed {fmt(iv.pv_available_kw - iv.pv_used_kw)} kW.</span>}
        </Note>
      )}
      {bat && cap > 0 && (
        <Note from={V(2.85, 1.7, 2.1)} to={V(4.4, 3.0, 2.9)} tone={C.turquoise} onClick={() => sel('battery')} compact={narrow && selected !== 'battery'}>
          <b>{iv.charge_kw > 0.005 ? `Charging ${fmt(iv.charge_kw)} kW` : iv.discharge_kw > 0.005 ? `Discharging ${fmt(iv.discharge_kw)} kW` : 'Holding'}</b>
          <span>{iv.soc_end_kwh.toFixed(1)} of {cap} kWh stored</span>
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
    cam.zoom = size.width < 760 ? Math.min(1, Math.max(0.6, aspect / 1.1)) : size.width < 1100 ? 0.74 : 1
    cam.updateProjectionMatrix()
  }, [camera, size])
  return null
}

export default function HouseScene(props: Props) {
  const [dragging, setDragging] = useState(false)
  // on wide screens the model sits left of the receipt; on narrow screens it is centred
  const w = typeof window !== 'undefined' ? window.innerWidth : 1440
  const target: [number, number, number] = w < 760 ? [0, 0.6, 0.6] : w < 1100 ? [3.6, 0.6, 2.2] : [2.2, 0.6, 1.2]
  return (
    <Canvas frameloop={props.paused ? 'never' : 'always'} shadows dpr={[1, 1.75]} gl={{ antialias: false }}
      camera={{ position: [17, 34, 30], fov: 23, near: 1, far: 160 }}
      onPointerMissed={() => props.onSelect(null)}
      aria-label="3D maquette of the house. Drag around the rim to move through the day; the 2D view offers the same data as a table.">
      <color attach="background" args={[C.navyDeep]} />
      <fog attach="fog" args={[C.navyDeep, 52, 95]} />
      <FitToAspect />
      <World {...props} setDragging={setDragging} />
      {/* Tilt-shift: a sharp horizontal band through the house, blur growing towards the top and bottom
          of the frame, so the model reads as a photographed miniature. */}
      {props.tiltShift !== false && <EffectComposer multisampling={4}>
        <TiltShift2 blur={0.24} taper={0.5} start={[0, 0.52]} end={[1, 0.52]} samples={12} />
        <Vignette offset={0.32} darkness={0.55} />
      </EffectComposer>}
      <OrbitControls key={props.resetKey} enabled={!dragging} target={target} enablePan={false} minDistance={26} maxDistance={64}
        maxPolarAngle={1.1} minPolarAngle={0.35} />
    </Canvas>
  )
}
