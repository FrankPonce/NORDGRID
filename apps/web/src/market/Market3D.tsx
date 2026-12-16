// The market as a maquette: bidding zones are tiles on the navy table with green land on top; tile height and
// wall colour both encode the day-ahead price. Interconnectors carry particle streams whose density follows
// measured MW. Finland's generation is a set of model plants (size ∝ MW) roughly where those fleets are, plus an
// exact share ring beside the map. A scenario run adds a ghost outline of Finland at the scenario price.
// Camera: drei CameraControls (eased, Cinemachine-style framing of the selected zone).
import { CameraControls, Edges, Environment, Html, Lightformer, Line, RoundedBox, SoftShadows } from '@react-three/drei'
import { Canvas, useFrame } from '@react-three/fiber'
import { EffectComposer, TiltShift2, Vignette } from '@react-three/postprocessing'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import type { MarketScene } from '../api'
import { C, priceFill } from '../palette'
import { LINKS, VIEW, ZONES, project } from './geo'

const S = 1 / 42 // SVG units -> world units
const toWorld = (p: [number, number]): [number, number] => {
  const [x, y] = project(p)
  return [(x - VIEW.w / 2) * S, (y - VIEW.h / 2) * S]
}
export const MIX_COLOR: Record<string, string> = {
  nuclear: '#C9D6E8', hydro: '#5B9BD5', wind: '#22E1CF', chp_district_heat: '#F0A43A', chp_industry: '#C98A3A', reserve_small: '#8F9AA8',
}
export const MIX_LABEL: Record<string, string> = {
  nuclear: 'Nuclear', hydro: 'Hydro', wind: 'Wind', chp_district_heat: 'CHP heat', chp_industry: 'CHP industry', reserve_small: 'Small-scale',
}

const heightOf = (p: number | null | undefined) => (p == null ? 0.08 : 0.15 + Math.min(Math.max(p, 0), 300) / 300 * 2.2)

// Land tints: one green family, varied slightly per zone so borders read; NOT a data encoding.
const LAND: Record<string, string> = { FI: '#6FA068', SE1: '#7BA672', SE3: '#689A62', NO4: '#80AC78', EE: '#74A46C' }

function tileGeometry(ring: [number, number][], depth: number) {
  const sh = new THREE.Shape()
  ring.forEach((pt, i) => {
    const [x, z] = toWorld(pt)
    if (i === 0) sh.moveTo(x, -z)
    else sh.lineTo(x, -z)
  })
  const g = new THREE.ExtrudeGeometry(sh, { depth, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 1 })
  g.rotateX(-Math.PI / 2)
  return g
}

function Tile({ id, price, ghost, selected, onSelect }: { id: string; price: number | null | undefined; ghost?: number; selected: boolean; onSelect: (id: string) => void }) {
  const z = ZONES[id]
  const h = z.context ? 0.06 : heightOf(price)
  const geom = useMemo(() => tileGeometry(z.ring, h), [z.ring, h])
  const ghostGeom = useMemo(() => (ghost == null ? null : tileGeometry(z.ring, heightOf(ghost))), [z.ring, ghost])
  const [lx, lz] = toWorld(z.label)
  return (
    <group>
      <mesh geometry={geom} castShadow receiveShadow onClick={(e) => { e.stopPropagation(); if (!z.context) onSelect(id) }}
        onPointerOver={() => { if (!z.context) document.body.style.cursor = 'pointer' }} onPointerOut={() => { document.body.style.cursor = '' }}>
        {/* ExtrudeGeometry groups: 0 = caps (green maquette land), 1 = walls (price colour; height also = price) */}
        <meshStandardMaterial attach="material-0" color={z.context ? '#1C2E42' : LAND[id] ?? '#6E9A62'} roughness={0.9}
          emissive={selected ? '#22E1CF' : '#000'} emissiveIntensity={selected ? 0.14 : 0} />
        <meshStandardMaterial attach="material-1" color={z.context ? '#16273A' : priceFill(price)} roughness={0.85} />
      </mesh>
      {ghostGeom && (
        // Drawn through the solid tile so a cheaper scenario (ghost lower than the tile) stays visible.
        <mesh geometry={ghostGeom} position={[0, 0.01, 0]} renderOrder={5}>
          <meshBasicMaterial color="#22E1CF" transparent opacity={0.07} depthWrite={false} depthTest={false} />
          <Edges color="#22E1CF" threshold={20} renderOrder={6}>
            <lineBasicMaterial color="#22E1CF" depthTest={false} transparent opacity={0.95} />
          </Edges>
        </mesh>
      )}
      {!z.context && (
        <Html position={[lx, h + 0.35, lz]} center zIndexRange={[20, 0]}>
          <div className={`note zone-note${selected ? ' is-selected' : ''}`} onClick={() => onSelect(id)} role="button" tabIndex={0}
            onKeyDown={(e) => e.key === 'Enter' && onSelect(id)}>
            <b>{z.name}</b>
            <span>{price == null ? 'no price' : `${price.toFixed(1)} €/MWh`}{ghost != null ? ` · scenario ${ghost.toFixed(1)}` : ''}</span>
          </div>
        </Html>
      )}
    </group>
  )
}

function Stream({ from, to, mw, reducedMotion }: { from: [number, number]; to: [number, number]; mw: number; reducedMotion: boolean }) {
  const [a, b] = [toWorld(from), toWorld(to)]
  const curve = useMemo(() => {
    const s = new THREE.Vector3(a[0], 0.6, a[1])
    const e = new THREE.Vector3(b[0], 0.6, b[1])
    const m = s.clone().lerp(e, 0.5).add(new THREE.Vector3(0, 1.1, 0))
    return mw >= 0 ? new THREE.QuadraticBezierCurve3(e, m, s) : new THREE.QuadraticBezierCurve3(s, m, e) // + = into Finland
  }, [a, b, mw])
  const count = Math.min(40, Math.max(2, Math.round(Math.abs(mw) / 120)))
  const ref = useRef<THREE.InstancedMesh>(null)
  const tmp = useMemo(() => new THREE.Object3D(), [])
  useFrame(({ clock }) => {
    const m = ref.current
    if (!m) return
    for (let i = 0; i < count; i++) {
      const t = (i / count + (reducedMotion ? 0 : clock.elapsedTime * 0.25)) % 1
      tmp.position.copy(curve.getPoint(t))
      tmp.scale.setScalar(0.07)
      tmp.updateMatrix()
      m.setMatrixAt(i, tmp.matrix)
    }
    m.instanceMatrix.needsUpdate = true
  })
  const pts = useMemo(() => curve.getPoints(30), [curve])
  const mid = curve.getPoint(0.5)
  return (
    <group>
      <Line points={pts} color="#22E1CF" lineWidth={1.2} transparent opacity={0.45} />
      <instancedMesh ref={ref} args={[undefined, undefined, count]} key={count}>
        <sphereGeometry args={[1, 10, 10]} />
        <meshBasicMaterial color="#22E1CF" toneMapped={false} />
      </instancedMesh>
      <Html position={[mid.x, mid.y + 0.35, mid.z]} center zIndexRange={[15, 0]}>
        <span className="flow-tag">{Math.abs(mw).toFixed(0)} MW</span>
      </Html>
    </group>
  )
}

const PAPER = C.paper
/** Paper-model plants, placed roughly where each fleet is. Size ∝ √(MW / reference) so area-ish reads fairly;
 *  a plant producing nothing is drawn flat and grey. The share ring below carries the exact proportions. */
const SITES: Record<string, { at: [number, number]; ref: number }> = {
  nuclear: { at: [22.2, 61.3], ref: 4400 },          // Olkiluoto
  hydro: { at: [25.6, 66.4], ref: 3000 },            // Kemijoki
  wind: { at: [24.4, 64.5], ref: 7000 },             // Ostrobothnia / Northern Ostrobothnia
  chp_district_heat: { at: [25.2, 60.55], ref: 3000 }, // Helsinki
  chp_industry: { at: [27.6, 61.9], ref: 2000 },     // Kymi / Saimaa mills
  reserve_small: { at: [23.9, 62.1], ref: 600 },     // Pirkanmaa
}
const sizeOf = (mw: number, ref: number) => 2.1 * (mw <= 1 ? 0.35 : 0.55 + 0.75 * Math.sqrt(Math.min(mw, ref * 1.4) / ref))

const IDLE = '#6E7A88'
const WHITE = '#FFFFFF'
const STONE = '#D9D4C7'
const ROOF = '#3C4B5C'
const BRICK = '#C8553D'

function Mat({ c = PAPER, idle, rough = 0.75 }: { c?: string; idle?: boolean; rough?: number }) {
  return <meshStandardMaterial color={idle ? IDLE : c} roughness={rough} />
}

/** Rising puffs (vapour / smoke), faceted low-poly clouds. Rate ∝ output; frozen mid-rise under reduced motion. */
function Plume({ rate, color = '#F4F6F8', size = 0.07, rise = 0.7, reducedMotion }: { rate: number; color?: string; size?: number; rise?: number; reducedMotion: boolean }) {
  const n = 7
  const refs = useRef<(THREE.Mesh | null)[]>([])
  const speed = 0.18 + rate * 0.35
  const place = (t: number) => {
    refs.current.forEach((m, i) => {
      if (!m) return
      const p = (t * speed + i / n) % 1
      m.position.set(Math.sin(i * 2.1 + p * 3) * 0.035 + p * p * 0.18, p * rise, Math.cos(i * 1.7) * 0.02)
      m.rotation.set(i, p * 2, i * 0.5)
      m.scale.setScalar(size * (0.5 + p * 1.8))
      ;(m.material as THREE.MeshStandardMaterial).opacity = rate > 0 ? 0.85 * Math.min(1, p * 6) * (1 - p) : 0
    })
  }
  useFrame(({ clock }) => { if (!reducedMotion) place(clock.elapsedTime) })
  useEffect(() => { place(0) })
  return (
    <group>
      {Array.from({ length: n }, (_, i) => (
        <mesh key={i} ref={(m) => { refs.current[i] = m }}>
          <icosahedronGeometry args={[1, 1]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.35} transparent opacity={0.6} depthWrite={false} roughness={1} flatShading />
        </mesh>
      ))}
    </group>
  )
}

function Nuclear({ idle, reducedMotion }: { idle: boolean; reducedMotion: boolean }) {
  // Hyperboloid cooling tower from a smooth profile, open at the top with a lip.
  const tower = useMemo(() => {
    const pts: THREE.Vector2[] = []
    for (let k = 0; k <= 16; k++) {
      const y = (k / 16) * 0.62
      const r = 0.165 + 0.11 * Math.pow((y - 0.42) / 0.42, 2) * (y < 0.42 ? 1 : 0.35)
      pts.push(new THREE.Vector2(r, y))
    }
    return new THREE.LatheGeometry(pts, 48)
  }, [])
  return (
    <group>
      <mesh geometry={tower} position={[0.34, 0, -0.05]} castShadow receiveShadow>
        <meshStandardMaterial color={idle ? IDLE : STONE} roughness={0.9} side={THREE.DoubleSide} />
      </mesh>
      <group position={[0.34, 0.62, -0.05]}><Plume rate={idle ? 0 : 1} size={0.1} rise={0.9} reducedMotion={reducedMotion} /></group>
      {/* containment: cylinder + dome */}
      <mesh position={[-0.12, 0.15, 0.02]} castShadow><cylinderGeometry args={[0.15, 0.15, 0.3, 40]} /><Mat c={WHITE} idle={idle} rough={0.5} /></mesh>
      <mesh position={[-0.12, 0.3, 0.02]} castShadow><sphereGeometry args={[0.15, 40, 16, 0, Math.PI * 2, 0, Math.PI / 2]} /><Mat c={MIX_COLOR.nuclear} idle={idle} rough={0.4} /></mesh>
      {/* turbine hall */}
      <RoundedBox args={[0.36, 0.17, 0.2]} radius={0.015} position={[-0.2, 0.085, 0.24]} castShadow><Mat c={STONE} idle={idle} /></RoundedBox>
      <RoundedBox args={[0.37, 0.025, 0.21]} radius={0.008} position={[-0.2, 0.18, 0.24]} castShadow><Mat c={ROOF} idle={idle} /></RoundedBox>
      <mesh position={[0.02, 0.24, 0.24]} castShadow><cylinderGeometry args={[0.018, 0.022, 0.48, 16]} /><Mat c={WHITE} idle={idle} /></mesh>
    </group>
  )
}

function Turbine({ speed, reducedMotion, idle }: { speed: number; reducedMotion: boolean; idle: boolean }) {
  const rotor = useRef<THREE.Group>(null)
  const blade = useMemo(() => {
    const sh = new THREE.Shape()
    sh.moveTo(-0.012, 0); sh.quadraticCurveTo(-0.022, 0.08, -0.006, 0.36); sh.lineTo(0.004, 0.36); sh.quadraticCurveTo(0.014, 0.1, 0.012, 0)
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.006, bevelEnabled: false })
    g.translate(0, 0.02, -0.003)
    return g
  }, [])
  useFrame((_, dt) => { if (rotor.current && !reducedMotion) rotor.current.rotation.z -= dt * speed })
  const c = idle ? IDLE : WHITE
  return (
    <group>
      <mesh position={[0, 0.42, 0]} castShadow><cylinderGeometry args={[0.01, 0.024, 0.84, 16]} /><meshStandardMaterial color={c} roughness={0.45} /></mesh>
      <RoundedBox args={[0.05, 0.045, 0.11]} radius={0.018} position={[0, 0.85, 0.01]} castShadow><meshStandardMaterial color={c} roughness={0.45} /></RoundedBox>
      <group ref={rotor} position={[0, 0.85, 0.075]}>
        {[0, 1, 2].map((k) => (
          <mesh key={k} geometry={blade} rotation={[0, 0, (k * Math.PI * 2) / 3]} castShadow><meshStandardMaterial color={c} roughness={0.4} side={THREE.DoubleSide} /></mesh>
        ))}
        <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0, 0.01]}><coneGeometry args={[0.022, 0.05, 20]} /><meshStandardMaterial color={c} roughness={0.4} /></mesh>
      </group>
    </group>
  )
}

function WindFarm({ mw, reducedMotion }: { mw: number; reducedMotion: boolean }) {
  const n = Math.max(1, Math.min(7, Math.round(mw / 1000)))   // one model turbine per ~1 GW
  const idle = mw <= 1
  const speed = idle ? 0 : 0.8 + Math.min(mw, 7000) / 1600
  const spots: [number, number][] = [[0, 0], [0.34, -0.2], [-0.32, -0.22], [0.14, 0.32], [-0.22, 0.3], [0.48, 0.16], [-0.5, 0.04]]
  return <group>{spots.slice(0, n).map(([x, z], i) => <group key={i} position={[x, 0, z]} rotation={[0, -0.35, 0]}><Turbine speed={speed} reducedMotion={reducedMotion} idle={idle} /></group>)}</group>
}

function Dam({ idle, fill, reducedMotion }: { idle: boolean; fill: number; reducedMotion: boolean }) {
  const water = useRef<THREE.MeshStandardMaterial>(null)
  useFrame(({ clock }) => { if (water.current && !reducedMotion) water.current.emissiveIntensity = 0.12 + 0.06 * Math.sin(clock.elapsedTime * 3) })
  const arch = useMemo(() => {
    const a0 = Math.PI / 2 - 0.62, a1 = Math.PI / 2 + 0.62, R = 0.62, r = 0.56
    const sh = new THREE.Shape()
    sh.absarc(0, 0, R, a0, a1, false)
    sh.absarc(0, 0, r, a1, a0, true)
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.3, bevelEnabled: true, bevelThickness: 0.008, bevelSize: 0.008, bevelSegments: 2, curveSegments: 32 })
    g.rotateX(-Math.PI / 2) // extrude up; shape +y becomes -z, so flip to bow downstream
    g.rotateY(Math.PI)
    return g
  }, [])
  return (
    <group>
      {/* arched concrete wall: an annular arc extruded upward, convex face downstream (+z) */}
      <mesh geometry={arch} position={[0, 0, -0.5]} castShadow receiveShadow>
        <meshStandardMaterial color={idle ? IDLE : STONE} roughness={0.85} />
      </mesh>
      {/* reservoir upstream, held back by the arch */}
      <mesh position={[0, 0.25, -0.5]} rotation={[-Math.PI / 2, 0, Math.PI]}><circleGeometry args={[0.57, 40, Math.PI / 2 - 0.62, 1.24]} /><meshStandardMaterial color={MIX_COLOR.hydro} roughness={0.15} metalness={0.1} /></mesh>
      {/* spillway: white water sheet whose width follows output */}
      <mesh position={[0, 0.13, 0.17]} rotation={[-0.35, 0, 0]}>
        <planeGeometry args={[Math.max(0.04, 0.42 * fill), 0.26]} />
        <meshStandardMaterial ref={water} color={idle ? IDLE : '#CFE6FA'} emissive="#9CC6EE" emissiveIntensity={0.12} roughness={0.2} transparent opacity={0.92} />
      </mesh>
      <mesh position={[0, 0.012, 0.32]} rotation={[-Math.PI / 2, 0, 0]}><circleGeometry args={[0.22, 24]} /><meshStandardMaterial color="#8FBDE6" roughness={0.2} /></mesh>
      <RoundedBox args={[0.18, 0.1, 0.12]} radius={0.012} position={[0.34, 0.05, 0.14]} castShadow><Mat c={STONE} idle={idle} /></RoundedBox>
    </group>
  )
}

/** Finnish CHP chimneys wear red/white bands. */
function Chimney({ h, idle }: { h: number; idle: boolean }) {
  return (
    <group>
      <mesh position={[0, h / 2, 0]} castShadow><cylinderGeometry args={[0.03, 0.045, h, 20]} /><Mat c={WHITE} idle={idle} rough={0.6} /></mesh>
      {[0.62, 0.8, 0.96].map((f) => <mesh key={f} position={[0, h * f, 0]}><cylinderGeometry args={[0.04 - f * 0.009, 0.041 - f * 0.009, h * 0.07, 20]} /><Mat c={BRICK} idle={idle} rough={0.6} /></mesh>)}
    </group>
  )
}

function Chp({ industry, idle, mw, reducedMotion }: { industry: boolean; idle: boolean; mw: number; reducedMotion: boolean }) {
  const band = industry ? MIX_COLOR.chp_industry : MIX_COLOR.chp_district_heat
  const rate = idle ? 0 : Math.min(1, mw / 1500)
  return (
    <group>
      {industry ? (
        // saw-tooth mill halls
        [0, 1, 2].map((k) => (
          <group key={k} position={[-0.22 + k * 0.16, 0, 0]}>
            <RoundedBox args={[0.15, 0.14, 0.3]} radius={0.012} position={[0, 0.07, 0]} castShadow><Mat c={STONE} idle={idle} /></RoundedBox>
            <mesh position={[0, 0.16, 0]} rotation={[Math.PI / 2, 0, 0]} castShadow><cylinderGeometry args={[0.075, 0.075, 0.3, 3, 1, false, Math.PI / 6, Math.PI * 2]} /><Mat c={k === 1 ? band : ROOF} idle={idle} /></mesh>
          </group>
        ))
      ) : (
        <>
          <RoundedBox args={[0.4, 0.22, 0.26]} radius={0.015} position={[-0.06, 0.11, 0]} castShadow><Mat c={STONE} idle={idle} /></RoundedBox>
          <RoundedBox args={[0.41, 0.03, 0.27]} radius={0.01} position={[-0.06, 0.23, 0]} castShadow><Mat c={band} idle={idle} /></RoundedBox>
        </>
      )}
      <group position={[0.26, 0, -0.06]}>
        <Chimney h={0.62} idle={idle} />
        <group position={[0, 0.62, 0]}><Plume rate={rate} color="#E3E7EB" size={0.05} rise={0.6} reducedMotion={reducedMotion} /></group>
      </group>
      {!industry && (
        <group position={[0.38, 0, 0.06]}>
          <Chimney h={0.5} idle={idle} />
          <group position={[0, 0.5, 0]}><Plume rate={rate * 0.8} color="#E3E7EB" size={0.04} rise={0.5} reducedMotion={reducedMotion} /></group>
        </group>
      )}
    </group>
  )
}

function Rooftops({ idle }: { idle: boolean }) {
  const gable = useMemo(() => {
    const sh = new THREE.Shape()
    sh.moveTo(-0.085, 0); sh.lineTo(0, 0.08); sh.lineTo(0.085, 0); sh.lineTo(-0.085, 0)
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.16, bevelEnabled: false })
    g.translate(0, 0, -0.08)
    return g
  }, [])
  const walls = ['#E9D9B8', '#F2ECDC', '#D97E5C']
  return (
    <group>
      {[[-0.2, 0, 0.3], [0.04, 0.11, -0.2], [0.26, -0.05, 0.6]].map(([x, z, r], i) => (
        <group key={i} position={[x, 0, z]} rotation={[0, r, 0]}>
          <RoundedBox args={[0.15, 0.12, 0.14]} radius={0.01} position={[0, 0.06, 0]} castShadow><Mat c={walls[i]} idle={idle} /></RoundedBox>
          <mesh geometry={gable} position={[0, 0.12, 0]} castShadow><Mat c={ROOF} idle={idle} /></mesh>
          {/* rooftop PV panel */}
          <mesh position={[0, 0.165, 0.04]} rotation={[-0.75, 0, 0]}><boxGeometry args={[0.1, 0.004, 0.06]} /><meshStandardMaterial color={idle ? IDLE : '#24466E'} roughness={0.3} metalness={0.3} /></mesh>
        </group>
      ))}
    </group>
  )
}

// Footprint radius of each model in its own units (before scaling).
const FOOT: Record<string, number> = { nuclear: 0.55, hydro: 0.75, wind: 0.62, chp_district_heat: 0.45, chp_industry: 0.45, reserve_small: 0.36 }

function insidePoly(poly: [number, number][], [x, z]: [number, number]) {
  let inside = false
  for (let a = 0, b = poly.length - 1; a < poly.length; b = a++) {
    const [xa, za] = poly[a], [xb, zb] = poly[b]
    if ((za > z) !== (zb > z) && x < ((xb - xa) * (z - za)) / (zb - za) + xa) inside = !inside
  }
  return inside
}

/** The map is schematic, so real plant coordinates can fall off Finland's outline. Relax the layout: each footprint
 *  (a ring of 12 points) must lie on Finland, and footprints must not overlap; offenders slide inland. */
function settle(start: Record<string, [number, number]>, radius: Record<string, number>) {
  const poly = ZONES.FI.ring.map(toWorld)
  const cx = poly.reduce((a, p) => a + p[0], 0) / poly.length
  const cz = poly.reduce((a, p) => a + p[1], 0) / poly.length
  const pos: Record<string, [number, number]> = Object.fromEntries(Object.entries(start).map(([k, v]) => [k, [...v] as [number, number]]))
  const fits = (k: string) => Array.from({ length: 12 }, (_, i) => (i / 12) * Math.PI * 2)
    .every((a) => insidePoly(poly, [pos[k][0] + Math.cos(a) * radius[k], pos[k][1] + Math.sin(a) * radius[k]]))
  const keys = Object.keys(pos)
  for (let it = 0; it < 80; it++) {
    let moved = false
    for (let a = 0; a < keys.length; a++) for (let b = a + 1; b < keys.length; b++) {
      const [ka, kb] = [keys[a], keys[b]]
      const dx = pos[kb][0] - pos[ka][0], dz = pos[kb][1] - pos[ka][1]
      const d = Math.hypot(dx, dz) || 1e-3, need = radius[ka] + radius[kb]
      if (d < need) {
        const push = (need - d) / 2 + 0.01
        pos[ka] = [pos[ka][0] - (dx / d) * push, pos[ka][1] - (dz / d) * push]
        pos[kb] = [pos[kb][0] + (dx / d) * push, pos[kb][1] + (dz / d) * push]
        moved = true
      }
    }
    for (const k of keys) {
      if (!fits(k)) {
        pos[k] = [pos[k][0] + (cx - pos[k][0]) * 0.08, pos[k][1] + (cz - pos[k][1]) * 0.08]
        moved = true
      }
    }
    if (!moved) break
  }
  return pos
}

function Plants({ mix, base, reducedMotion }: { mix: Record<string, number>; base: number; reducedMotion: boolean }) {
  const y = base + 0.04
  const sc = (k: string) => (k === 'wind' ? 1.9 : sizeOf(mix[k] ?? 0, SITES[k].ref))
  const idle = (k: string) => (mix[k] ?? 0) <= 1
  // Layout depends only on the (rounded) model sizes, so it re-settles when sizes change noticeably, not every frame.
  const sizeKey = Object.keys(SITES).map((k) => sc(k).toFixed(1)).join(',')
  const pos = useMemo(() => settle(
    Object.fromEntries(Object.keys(SITES).map((k) => [k, toWorld(SITES[k].at)])),
    Object.fromEntries(Object.keys(SITES).map((k) => [k, FOOT[k] * sc(k) + 0.08])),
  ), [sizeKey]) // eslint-disable-line react-hooks/exhaustive-deps
  const at = (k: string) => [pos[k][0], y, pos[k][1]] as [number, number, number]
  return (
    <group>
      <group position={at('nuclear')} scale={sc('nuclear')}><Nuclear idle={idle('nuclear')} reducedMotion={reducedMotion} /></group>
      <group position={at('hydro')} scale={sc('hydro')}><Dam idle={idle('hydro')} fill={Math.min(1, (mix.hydro ?? 0) / SITES.hydro.ref)} reducedMotion={reducedMotion} /></group>
      <group position={at('wind')} scale={sc('wind')}><WindFarm mw={mix.wind ?? 0} reducedMotion={reducedMotion} /></group>
      <group position={at('chp_district_heat')} scale={sc('chp_district_heat')}><Chp industry={false} idle={idle('chp_district_heat')} mw={mix.chp_district_heat ?? 0} reducedMotion={reducedMotion} /></group>
      <group position={at('chp_industry')} scale={sc('chp_industry')}><Chp industry idle={idle('chp_industry')} mw={mix.chp_industry ?? 0} reducedMotion={reducedMotion} /></group>
      <group position={at('reserve_small')} scale={sc('reserve_small')}><Rooftops idle={idle('reserve_small')} /></group>
    </group>
  )
}

/** Exact shares: a paper ring lying on the table east of Finland, one segment per source. */
function ShareRing({ mix }: { mix: [string, number][] }) {
  const [x, z] = toWorld([32.2, 60.2])
  const total = mix.reduce((a, [, v]) => a + v, 0) || 1
  let a0 = Math.PI / 2
  return (
    <group position={[x, 0.05, z]} scale={0.85}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><circleGeometry args={[1.05, 48]} /><meshStandardMaterial color={PAPER} roughness={0.95} /></mesh>
      {mix.map(([name, mw]) => {
        const len = (mw / total) * Math.PI * 2
        const seg = (
          <mesh key={name} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0]}>
            <ringGeometry args={[0.55, 0.95, 48, 1, a0, Math.max(0.0001, len - 0.02)]} />
            <meshStandardMaterial color={MIX_COLOR[name]} roughness={0.7} />
          </mesh>
        )
        a0 += len
        return seg
      })}
      <Html position={[1.2, 0.1, -0.3]} zIndexRange={[18, 0]}>
        <div className="note stack-note">
          <b>Finland's generation</b>
          {mix.map(([n, mw]) => <span key={n}><i style={{ background: MIX_COLOR[n] }} />{MIX_LABEL[n]} {mw.toFixed(0)} MW · {(100 * mw / total).toFixed(0)}%</span>)}
        </div>
      </Html>
    </group>
  )
}

function Camera({ focus, resetKey }: { focus: string | null; resetKey: number }) {
  const ref = useRef<CameraControls>(null)
  useEffect(() => {
    const c = ref.current
    if (!c) return
    if (!focus) {
      void c.setLookAt(1.5, 30, 24, 0.5, 0, 0.8, true)
      return
    }
    const [x, z] = toWorld(ZONES[focus].label)
    void c.setLookAt(x + 3, 12, z + 11, x, 0.5, z, true) // eased dolly + pan, Cinemachine-style framing
  }, [focus, resetKey])
  return <CameraControls ref={ref} minDistance={8} maxDistance={55} maxPolarAngle={1.2} smoothTime={0.6} />
}

export default function Market3D({ scene, hour, ghostFi, focus, onFocus, reducedMotion, resetKey }: {
  scene: MarketScene; hour: number; ghostFi?: number; focus: string | null; onFocus: (z: string | null) => void; reducedMotion: boolean; resetKey: number
}) {
  const fi = scene.zones.FI
  const mix = Object.entries(fi.mix_mw).map(([k, v]) => [k, Math.max(0, v[hour] ?? 0)] as [string, number])
  return (
    <Canvas shadows dpr={[1, 1.75]} camera={{ position: [1.5, 30, 24], fov: 32 }} onPointerMissed={() => onFocus(null)}
      aria-label="3D market maquette: zones raised by price, interconnector flows as particle streams. The flat map offers the same data.">
      <color attach="background" args={['#08121D']} />
      <SoftShadows size={14} samples={10} focus={0.6} />
      {/* studio light from local Lightformers: soft reflections without downloading an HDR */}
      <Environment resolution={128} frames={1}>
        <Lightformer intensity={1.6} position={[0, 6, 4]} scale={[10, 4, 1]} color="#FFF3DD" />
        <Lightformer intensity={0.6} position={[-6, 3, -4]} scale={[6, 3, 1]} color="#BFD7EE" />
      </Environment>
      <ambientLight intensity={0.55} color="#FFF6E6" />
      <hemisphereLight args={['#CFE3F5', '#0D1B2A', 0.4]} />
      <directionalLight position={[-6, 14, 8]} intensity={1.4} color="#FFE9C4" castShadow shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-14} shadow-camera-right={14} shadow-camera-top={14} shadow-camera-bottom={-14} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]} receiveShadow>
        <planeGeometry args={[80, 80]} />
        <meshStandardMaterial color="#0B1724" roughness={1} />
      </mesh>
      {/* drei Html drops the first portal root it mounts (seen on Home too); this empty one absorbs that. */}
      <Html><span /></Html>
      {Object.keys(ZONES).map((id) => (
        <Tile key={id} id={id} price={ZONES[id].context ? null : scene.zones[id]?.price[hour]} ghost={id === 'FI' ? ghostFi : undefined}
          selected={focus === id} onSelect={onFocus} />
      ))}
      {Object.entries(LINKS).map(([z, l]) => {
        const mw = scene.flows_mw[z]?.[hour]
        return mw == null ? null : <Stream key={z} from={l.from} to={l.to} mw={mw} reducedMotion={reducedMotion} />
      })}
      <Plants mix={Object.fromEntries(mix)} base={heightOf(fi.price[hour])} reducedMotion={reducedMotion} />
      <ShareRing mix={mix} />
      <Camera focus={focus} resetKey={resetKey} />
      <EffectComposer multisampling={4}>
        <TiltShift2 blur={0.2} taper={0.55} start={[0, 0.5]} end={[1, 0.5]} samples={10} />
        <Vignette offset={0.3} darkness={0.55} />
      </EffectComposer>
    </Canvas>
  )
}
