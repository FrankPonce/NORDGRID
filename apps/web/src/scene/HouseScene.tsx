// Procedural low-poly household diorama. Every moving or filled element is driven by solver output:
// particle density ∝ interval-average kW, battery fill = stored / usable capacity, roof glow ∝ solar used.
import { Html, OrbitControls } from '@react-three/drei'
import { Canvas, useFrame, type ThreeEvent } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import type { Interval, Profile } from '../api'
import { C } from '../palette'


export type AssetId = 'house' | 'solar' | 'battery' | 'grid'

type Props = {
  iv: Interval
  profile: Profile
  selected: AssetId | null
  onSelect: (a: AssetId) => void
  reducedMotion: boolean
  resetKey: number
  paused?: boolean
}

const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z)
const PATHS = {
  grid: [V(-5.4, 3.55, 2.4), V(-3.6, 3.4, 1.8), V(-2.05, 1.7, 0.9)],
  solar: [V(0.2, 2.75, 1.0), V(0.2, 2.2, 0.9), V(0.2, 1.3, 0.3)],
  battery: [V(1.6, 1.0, 0.9), V(2.3, 1.6, 1.4), V(3.15, 1.35, 1.75)],
}

// Gable roof: triangle (depth z, height y) extruded along x. Slope = atan(1.3 / 1.7) ≈ 37°.
const ROOF = (() => {
  const sh = new THREE.Shape()
  sh.moveTo(-1.75, 0)
  sh.lineTo(1.75, 0)
  sh.lineTo(0, 1.3)
  sh.closePath()
  const g = new THREE.ExtrudeGeometry(sh, { depth: 4.3, bevelEnabled: false })
  g.rotateY(Math.PI / 2)
  return g
})()

function localHour(iso: string): { hour: number; month: number } {
  const d = new Date(iso)
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Helsinki', hour: 'numeric', minute: 'numeric', month: 'numeric', hourCycle: 'h23' }).formatToParts(d)
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value ?? 0)
  return { hour: get('hour') + get('minute') / 60, month: get('month') }
}

function Flow({ path, kw, color, reverse, reducedMotion }: { path: THREE.Vector3[]; kw: number; color: string; reverse: boolean; reducedMotion: boolean }) {
  const curve = useMemo(() => new THREE.QuadraticBezierCurve3(path[0], path[1], path[2]), [path])
  const count = kw > 0.005 ? Math.min(36, Math.max(2, Math.round(kw * 4))) : 0
  const ref = useRef<THREE.InstancedMesh>(null)
  const tmp = useMemo(() => new THREE.Object3D(), [])
  useFrame(({ clock }) => {
    const m = ref.current
    if (!m) return
    const speed = reducedMotion ? 0 : 0.18 + Math.min(kw, 10) * 0.02
    for (let i = 0; i < count; i++) {
      let t = (i / count + clock.elapsedTime * speed) % 1
      if (reverse) t = 1 - t
      tmp.position.copy(curve.getPoint(t))
      tmp.scale.setScalar(0.07 + 0.03 * Math.sin(Math.PI * t))
      tmp.updateMatrix()
      m.setMatrixAt(i, tmp.matrix)
    }
    m.instanceMatrix.needsUpdate = true
  })
  const tube = useMemo(() => new THREE.TubeGeometry(curve, 24, 0.025, 6, false), [curve])
  return (
    <group>
      <mesh geometry={tube}>
        <meshStandardMaterial color={count ? color : '#3B4A5A'} transparent opacity={count ? 0.35 : 0.25} />
      </mesh>
      {count > 0 && (
        <instancedMesh ref={ref} args={[undefined, undefined, count]} key={count}>
          <sphereGeometry args={[1, 10, 10]} />
          <meshBasicMaterial color={color} toneMapped={false} />
        </instancedMesh>
      )}
    </group>
  )
}

function Pine({ p, s = 1, snow }: { p: [number, number, number]; s?: number; snow: boolean }) {
  return (
    <group position={p} scale={s}>
      <mesh position={[0, 0.25, 0]} castShadow>
        <cylinderGeometry args={[0.08, 0.1, 0.5, 6]} />
        <meshStandardMaterial color="#4A3726" />
      </mesh>
      {[0, 1, 2].map((k) => (
        <mesh key={k} position={[0, 0.75 + k * 0.42, 0]} castShadow>
          <coneGeometry args={[0.62 - k * 0.15, 0.8, 7]} />
          <meshStandardMaterial color={snow && k === 2 ? '#C9D6D2' : C.forest} flatShading />
        </mesh>
      ))}
    </group>
  )
}

function Tag({ pos, children, tone }: { pos: [number, number, number]; children: React.ReactNode; tone?: string }) {
  return (
    <Html position={pos} center distanceFactor={11} zIndexRange={[10, 0]}>
      <div className="tag" style={tone ? { borderColor: tone } : undefined}>{children}</div>
    </Html>
  )
}

function Selectable({ id, selected, onSelect, children }: { id: AssetId; selected: AssetId | null; onSelect: (a: AssetId) => void; children: React.ReactNode }) {
  return (
    <group
      onClick={(e: ThreeEvent<MouseEvent>) => { e.stopPropagation(); onSelect(id) }}
      onPointerOver={(e) => { e.stopPropagation(); document.body.style.cursor = 'pointer' }}
      onPointerOut={() => { document.body.style.cursor = '' }}
      scale={selected === id ? 1.03 : 1}
    >
      {children}
    </group>
  )
}

function Diorama({ iv, profile, selected, onSelect, reducedMotion }: Omit<Props, 'resetKey' | 'paused'>) {
  const { hour, month } = localHour(iv.start_utc)
  const winter = month <= 3 || month >= 11
  // Lighting follows local clock time; solar *output* comes from the model, not from this light.
  const sunUp = Math.max(0, Math.sin(((hour - 6) / 12) * Math.PI)) * (winter ? 0.55 : 1)
  const sunPos: [number, number, number] = [Math.cos(((hour - 6) / 12) * Math.PI) * -10, 2 + sunUp * 9, 6]
  const bat = profile.battery
  const fill = bat && bat.capacity_kwh > 0 ? Math.min(1, Math.max(0, iv.soc_end_kwh / bat.capacity_kwh)) : 0
  const reserveFrac = bat && bat.capacity_kwh > 0 ? bat.reserve_kwh / bat.capacity_kwh : 0
  const kwp = profile.solar.capacity_kwp
  const pvFrac = kwp > 0 ? iv.pv_used_kw / kwp : 0
  const windowsLit = sunUp < 0.25
  const fmt = (x: number) => (x < 0.005 ? '0' : x.toFixed(x < 10 ? 2 : 1))

  return (
    <>
      <color attach="background" args={[sunUp > 0.05 ? '#1A3550' : C.navyDeep]} />
      <fog attach="fog" args={[sunUp > 0.05 ? '#1A3550' : C.navyDeep, 18, 34]} />
      <ambientLight intensity={0.35 + sunUp * 0.35} color={C.ivory} />
      <hemisphereLight args={['#9FC3E0', C.forest, 0.25 + sunUp * 0.3]} />
      <directionalLight position={sunPos} intensity={0.25 + sunUp * 1.6} color={sunUp > 0.1 ? '#FFF2D6' : '#8FA8C8'} castShadow
        shadow-mapSize={[1024, 1024]} shadow-camera-left={-9} shadow-camera-right={9} shadow-camera-top={9} shadow-camera-bottom={-9} />

      {/* diorama base */}
      <mesh position={[0, -0.35, 0.5]} receiveShadow>
        <boxGeometry args={[15, 0.7, 10]} />
        <meshStandardMaterial color={C.navy} />
      </mesh>
      <mesh position={[0, 0.005, 0.5]} receiveShadow rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[15, 10]} />
        <meshStandardMaterial color={winter ? C.snow : '#2E6248'} />
      </mesh>
      <mesh position={[-1.9, 0.012, 3.4]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[1.1, 4.2]} />
        <meshStandardMaterial color={winter ? '#C8CFD3' : '#8C8F86'} />
      </mesh>

      {/* house */}
      <Selectable id="house" selected={selected} onSelect={onSelect}>
        <mesh position={[0, 1, 0]} castShadow receiveShadow>
          <boxGeometry args={[4, 2, 3]} />
          <meshStandardMaterial color={C.ivory} flatShading />
        </mesh>
        <mesh geometry={ROOF} position={[-2.15, 2, 0]} castShadow>
          <meshStandardMaterial color={C.roof} flatShading />
        </mesh>
        {[-1.2, 0, 1.2].map((x) => (
          <mesh key={x} position={[x, 1.15, 1.51]}>
            <planeGeometry args={[0.6, 0.7]} />
            <meshStandardMaterial color={windowsLit ? '#FFD88A' : '#2B3D52'} emissive={windowsLit ? '#FFB84D' : '#000'}
              emissiveIntensity={windowsLit ? 0.4 + Math.min(1, iv.load_kw / 3) * 0.9 : 0} />
          </mesh>
        ))}
        <mesh position={[-1.9, 0.6, 1.51]}>
          <planeGeometry args={[0.55, 1.15]} />
          <meshStandardMaterial color={C.forest} />
        </mesh>
      </Selectable>

      {/* solar array on south roof slope */}
      {kwp > 0 && (
        <Selectable id="solar" selected={selected} onSelect={onSelect}>
          <group position={[0, 2.7, 0.9]} rotation={[-0.92, 0, 0]}>
            {Array.from({ length: Math.min(12, Math.max(2, Math.round(kwp * 1.6))) }).map((_, i, arr) => {
              const cols = Math.min(6, arr.length)
              const r = Math.floor(i / cols)
              const c = i % cols
              return (
                <mesh key={i} position={[(c - (cols - 1) / 2) * 0.58, (r - 0.5) * 0.62, 0.05]} castShadow>
                  <boxGeometry args={[0.54, 0.58, 0.04]} />
                  <meshStandardMaterial color="#1F3A66" metalness={0.4} roughness={0.35}
                    emissive={C.sun} emissiveIntensity={pvFrac * 0.55} />
                </mesh>
              )
            })}
          </group>
        </Selectable>
      )}

      {/* battery cabinet with SOC fill */}
      {bat && bat.capacity_kwh > 0 && (
        <Selectable id="battery" selected={selected} onSelect={onSelect}>
          <group position={[3.15, 0, 1.75]}>
            <mesh position={[0, 0.65, 0]} castShadow>
              <boxGeometry args={[0.8, 1.3, 0.55]} />
              <meshStandardMaterial color="#DCD5C3" transparent opacity={0.55} />
            </mesh>
            <mesh position={[0, 0.1 + (1.1 * fill) / 2, 0]}>
              <boxGeometry args={[0.66, Math.max(0.001, 1.1 * fill), 0.42]} />
              <meshStandardMaterial color={C.turquoise} emissive={C.turquoise} emissiveIntensity={0.35} />
            </mesh>
            <mesh position={[0, 0.1 + 1.1 * reserveFrac, 0.29]}>
              <boxGeometry args={[0.82, 0.02, 0.02]} />
              <meshBasicMaterial color={C.amber} />
            </mesh>
          </group>
        </Selectable>
      )}

      {/* grid connection */}
      <Selectable id="grid" selected={selected} onSelect={onSelect}>
        <group position={[-5.4, 0, 2.4]}>
          <mesh position={[0, 1.9, 0]} castShadow>
            <cylinderGeometry args={[0.08, 0.11, 3.8, 6]} />
            <meshStandardMaterial color="#5A4632" />
          </mesh>
          <mesh position={[0, 3.55, 0]}>
            <boxGeometry args={[1.2, 0.08, 0.08]} />
            <meshStandardMaterial color="#5A4632" />
          </mesh>
        </group>
      </Selectable>

      <Pine p={[-4.6, 0, -2.6]} s={1.3} snow={winter} />
      <Pine p={[-6.1, 0, -1.2]} s={1.0} snow={winter} />
      <Pine p={[5.6, 0, -2.4]} s={1.45} snow={winter} />
      <Pine p={[6.2, 0, 0.6]} s={0.9} snow={winter} />
      <Pine p={[4.4, 0, -3.6]} s={1.1} snow={winter} />

      {/* flows: direction from the sign of the solver result */}
      <Flow path={PATHS.grid} kw={iv.import_kw > 0 ? iv.import_kw : iv.export_kw} color={iv.import_kw > 0 ? C.amber : C.lilac}
        reverse={iv.import_kw <= 0} reducedMotion={reducedMotion} />
      {kwp > 0 && <Flow path={PATHS.solar} kw={iv.pv_used_kw} color={C.sun} reverse={false} reducedMotion={reducedMotion} />}
      {bat && bat.capacity_kwh > 0 && (
        <Flow path={PATHS.battery} kw={iv.charge_kw > 0 ? iv.charge_kw : iv.discharge_kw} color={C.turquoise}
          reverse={iv.charge_kw <= 0} reducedMotion={reducedMotion} />
      )}

      <Tag pos={[-5.4, 4.05, 2.4]} tone={iv.import_kw > 0 ? C.amber : iv.export_kw > 0 ? C.lilac : undefined}>
        {iv.import_kw > 0.005 ? <>Import <b>{fmt(iv.import_kw)} kW</b></> : iv.export_kw > 0.005 ? <>Export <b>{fmt(iv.export_kw)} kW</b></> : <>Grid idle</>}
      </Tag>
      <Tag pos={[0, 3.95, 0]}>Home uses <b>{fmt(iv.load_kw)} kW</b></Tag>
      {kwp > 0 && <Tag pos={[-1.3, 3.25, 1.9]} tone={iv.pv_used_kw > 0.005 ? C.sun : undefined}>Solar <b>{fmt(iv.pv_used_kw)} kW</b></Tag>}
      {bat && bat.capacity_kwh > 0 && (
        <Tag pos={[3.15, 2.05, 1.75]} tone={C.turquoise}>
          {iv.charge_kw > 0.005 ? <>Charging <b>{fmt(iv.charge_kw)} kW</b></> : iv.discharge_kw > 0.005 ? <>Discharging <b>{fmt(iv.discharge_kw)} kW</b></> : <>Holding</>}
          <br />
          <span className="tag-sub">{iv.soc_end_kwh.toFixed(1)} / {bat.capacity_kwh} kWh</span>
        </Tag>
      )}
    </>
  )
}

export default function HouseScene(props: Props) {
  return (
    <Canvas frameloop={props.paused ? 'never' : 'always'} shadows dpr={[1, 1.75]} camera={{ position: [10.5, 8.2, 15.5], fov: 36 }} gl={{ antialias: true }}
      aria-label="3D household scene. Use the asset buttons or the 2D view for keyboard access.">
      <Diorama iv={props.iv} profile={props.profile} selected={props.selected} onSelect={props.onSelect} reducedMotion={props.reducedMotion} />
      <OrbitControls key={props.resetKey} target={[-0.6, 1.0, 0.6]} enablePan={false} minDistance={8} maxDistance={28}
        maxPolarAngle={Math.PI / 2.15} minPolarAngle={0.35} />
    </Canvas>
  )
}
