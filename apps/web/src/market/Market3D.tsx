// The market twin: the real Nordic landscape (ETOPO 2022 elevation, heights exaggerated), each bidding zone lit by its
// day-ahead price: one luminance ramp for the ground tint, the 100 m contours and the outline. Interconnectors carry
// particle streams (density ∝ measured MW; amber = into Finland, lilac = out). Finland's generation fleet is Blender
// models sized by MW; exact shares are in the panel. Camera: drei CameraControls (eased framing of the selected zone).
import { CameraControls, Environment, Grid, Lightformer, Line, useGLTF } from '@react-three/drei'
import { Handover, type Shared } from '../scene/handover'
import { Html } from '../scene/Html'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { EffectComposer, Vignette } from '@react-three/postprocessing'
import { Suspense, use, useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import type { MarketScene } from '../api'
import { num } from '../format'
import { C, MIX_COLOR, priceFill } from '../palette'
import { LINKS, ZONES } from './geo'
import { Lamps, flood, type Lamp } from './Floodlights'
import { TownLights } from './Lights'
import { OUTLINES, ZONE_CODE, groundAt, indexAt, loadTerrain, lonLat, rise, toWorld, type Terrain } from './terrain'

const LIFT = 0.03 // outlines float just above the ground

const VERT = /* glsl */ `
attribute float aZone; attribute float aLand; attribute float aMetres;
flat varying int vZone; varying float vLand; varying float vMetres; varying vec3 vN;
void main() {
  vZone = int(aZone + 0.5); vLand = aLand; vMetres = aMetres; vN = normal;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}`
// hillshaded graphite; the zone's price light tints the ground and draws a contour every 100 m
const FRAG = /* glsl */ `
uniform vec3 uLight[9]; uniform float uGlow[9]; uniform int uSelected;
flat varying int vZone; varying float vLand; varying float vMetres; varying vec3 vN;
void main() {
  if (vLand < 0.5) discard;
  float shade = clamp(dot(normalize(vN), normalize(vec3(-0.55, 0.62, -0.5))), 0.0, 1.0);
  vec3 light = uLight[vZone]; float glow = uGlow[vZone];
  vec3 col = mix(vec3(0.006, 0.010, 0.015), vec3(0.070, 0.092, 0.115), shade) * mix(0.5, 1.0, glow);
  col += light * glow * (0.035 + 0.13 * shade) * (vZone == uSelected ? 1.8 : 1.0);
  col *= 0.52; // seen at night at every hour, so that brightness still only ever means price
  float c = vMetres / 100.0; float w = fwidth(c);
  float line = (1.0 - smoothstep(0.0, 1.3, abs(fract(c - 0.5) - 0.5) / max(w, 1e-4))) * (1.0 - smoothstep(0.25, 0.7, w)) * step(0.5, c);
  col += light * line * 0.22 * glow;
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`

function terrainGeometry(t: Terrain) {
  const { rows, cols, height, zone } = t
  const n = rows * cols
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), land = new Float32Array(n), metres = new Float32Array(n), code = new Float32Array(n)
  const at = (r: number, c: number) => Math.min(rows - 1, Math.max(0, r)) * cols + Math.min(cols - 1, Math.max(0, c))
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const i = r * cols + c
    const [x, z] = toWorld(lonLat(r, c))
    pos.set([x, rise(height[i]), z], i * 3)
    // slopes shaded steeper than drawn, so Finland's low relief stays readable
    const dx = (height[at(r, c + 1)] - height[at(r, c - 1)]) / 90, dz = (height[at(r + 1, c)] - height[at(r - 1, c)]) / 90
    const len = Math.hypot(dx, 1, dz)
    nor.set([-dx / len, 1 / len, -dz / len], i * 3)
    let k = 0
    for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) k += zone[at(r + a, c + b)] ? 1 : 0
    land[i] = k / 9
    metres[i] = height[i]
    let zc = zone[i]
    if (!zc) for (const [a, b] of [[0, 1], [1, 0], [0, -1], [-1, 0], [1, 1], [-1, -1], [1, -1], [-1, 1]]) if (!zc) zc = zone[at(r + a, c + b)]
    code[i] = zc
  }
  const idx: number[] = []
  for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
    const i = r * cols + c
    if (land[i] + land[i + 1] + land[i + cols] + land[i + cols + 1] > 0) idx.push(i, i + cols, i + 1, i + 1, i + cols, i + cols + 1)
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  g.setAttribute('normal', new THREE.BufferAttribute(nor, 3))
  g.setAttribute('aLand', new THREE.BufferAttribute(land, 1))
  g.setAttribute('aMetres', new THREE.BufferAttribute(metres, 1))
  g.setAttribute('aZone', new THREE.BufferAttribute(code, 1))
  g.setIndex(idx)
  return g
}

/** The scene also hears clicks on the labels above it. Those are the labels' own, not the ground's behind them. */
const onMap = (e: MouseEvent) => e.target instanceof HTMLCanvasElement

/** One continuous landscape: every zone lit by its price, neighbours outside the model left dark. */
function Land({ t, prices, selected, onSelect }: { t: Terrain; prices: Record<string, number | null | undefined>; selected: string | null; onSelect?: (id: string | null) => void }) {
  const geometry = useMemo(() => terrainGeometry(t), [t])
  const uniforms = useMemo(() => ({
    uLight: { value: Array.from({ length: 9 }, () => new THREE.Color('#22323F')) },
    uGlow: { value: new Array<number>(9).fill(0) },
    uSelected: { value: -1 },
  }), [])
  const mat = useRef<THREE.ShaderMaterial>(null)
  useEffect(() => {
    for (const [id, code] of Object.entries(ZONE_CODE)) {
      const p = prices[id]
      uniforms.uLight.value[code].set(p == null ? '#22323F' : priceFill(p))
      uniforms.uGlow.value[code] = p == null ? 0.25 : 1
    }
    if (mat.current) mat.current.uniforms.uSelected.value = selected ? ZONE_CODE[selected] : -1 // a number is copied, not shared
  }, [prices, selected, uniforms])
  const zoneAt = (p: THREE.Vector3) => {
    const i = indexAt(t, p.x, p.z)
    const id = i < 0 ? undefined : Object.keys(ZONE_CODE).find((k) => ZONE_CODE[k] === t.zone[i])
    return id && !ZONES[id].context ? id : null
  }
  return (
    <group>
      <mesh geometry={geometry} renderOrder={-2} raycast={() => null}><shaderMaterial ref={mat} vertexShader={VERT} fragmentShader={FRAG} uniforms={uniforms} side={THREE.DoubleSide} /></mesh>
      {/* a flat pick surface: cheaper than testing every triangle of the landscape */}
      {onSelect && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.1, 0]} onClick={(e) => { e.stopPropagation(); if (onMap(e.nativeEvent)) onSelect(zoneAt(e.point)) }}
          onPointerMove={(e) => { document.body.style.cursor = zoneAt(e.point) ? 'pointer' : '' }} onPointerOut={() => { document.body.style.cursor = '' }}>
          <planeGeometry args={[40, 40]} /><meshBasicMaterial transparent opacity={0} depthWrite={false} />
        </mesh>
      )}
    </group>
  )
}

const FI_TAG: [number, number] = [26.6, 66.9] // over Lapland, so that it covers neither the power stations nor the village
/** A zone's outline as light in its price colour, its label, and the scenario marker when there is one. */
function Zone({ id, t, price, withheld, ghost, base, selected, onSelect, bare }: { id: string; t: Terrain; price: number | null | undefined; withheld?: boolean; ghost?: number; base?: number; selected: boolean; onSelect: (id: string) => void; bare?: boolean }) {
  const z = ZONES[id]
  const lines = useMemo(() => OUTLINES[id].map((ring) => ring.map((p) => {
    const [x, y] = toWorld(p)
    return new THREE.Vector3(x, groundAt(t, x, y) + LIFT, y)
  })), [id, t])
  const [lx, lz] = toWorld(id === 'FI' ? FI_TAG : z.label)
  const light = priceFill(price)
  return (
    <group>
      {lines.map((pts, i) => <Line key={i} points={pts} color={light} lineWidth={selected ? 2.6 : i ? 1 : 1.7} />)}
      {ghost != null && <Line points={lines[0].map((p) => p.clone().setY(p.y + 0.35))} color={C.turquoise} lineWidth={1.6} transparent opacity={0.9} />}
      {!bare && (
        <Html position={[lx, groundAt(t, lx, lz) + 0.5, lz]} center zIndexRange={[20, 0]}>
          <div className={`note zone-note${selected ? ' is-selected' : ''}`} style={{ '--tone': light } as React.CSSProperties}
            onClick={() => onSelect(id)} role="button" tabIndex={0} onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), onSelect(id))}>
            <b>{z.name}</b>
            <span>{price == null ? (withheld ? 'price not shown' : 'no price') : `${price.toFixed(1)} €/MWh`}</span>
            {ghost != null && <span>model {base != null && `${base.toFixed(1)} → `}{ghost.toFixed(1)}</span>}
          </div>
        </Html>
      )}
    </group>
  )
}

// where each flow tag sits relative to the middle of its link, clear of the zone tags
const TAG_AT: Record<string, [number, number]> = { SE1: [-0.6, 1.15], SE3: [0.3, 0.7], EE: [2.8, 0.2], NO4: [2.0, 0.3] }

function Stream({ id, from, to, mw, reducedMotion, bare }: { id: string; from: [number, number]; to: [number, number]; mw: number; reducedMotion: boolean; bare?: boolean }) {
  const [a, b] = [toWorld(from), toWorld(to)]
  const color = mw >= 0 ? C.amber : C.lilac // into Finland = import (amber); out = export (lilac)
  const curve = useMemo(() => {
    // extend both ends along the link so the stream runs between the two zones, not a stub at the border
    const d = new THREE.Vector2(b[0] - a[0], b[1] - a[1]).normalize().multiplyScalar(0.9)
    const s = new THREE.Vector3(a[0] - d.x, 0.5, a[1] - d.y)
    const e = new THREE.Vector3(b[0] + d.x, 0.5, b[1] + d.y)
    const m = s.clone().lerp(e, 0.5).add(new THREE.Vector3(0, 1.2, 0))
    return mw >= 0 ? new THREE.QuadraticBezierCurve3(e, m, s) : new THREE.QuadraticBezierCurve3(s, m, e) // + = into Finland
  }, [a, b, mw])
  const count = Math.min(48, Math.max(3, Math.round(Math.abs(mw) / 90)))
  const ref = useRef<THREE.InstancedMesh>(null)
  const tmp = useMemo(() => new THREE.Object3D(), [])
  useFrame(({ clock }) => {
    const m = ref.current
    if (!m) return
    for (let i = 0; i < count; i++) {
      const t = (i / count + (reducedMotion ? 0 : clock.elapsedTime * 0.22)) % 1
      tmp.position.copy(curve.getPoint(t))
      tmp.scale.setScalar(0.06)
      tmp.updateMatrix()
      m.setMatrixAt(i, tmp.matrix)
    }
    m.instanceMatrix.needsUpdate = true
  })
  const pts = useMemo(() => curve.getPoints(40), [curve])
  const tagged = useThree((s) => s.size.width) >= 560 && !bare // on small canvases the tags would cover the map; the card lists the flows
  const mid = curve.getPoint(0.5)
  const [ox, oz] = TAG_AT[id] ?? [0, 0]
  return (
    <group>
      <Line points={pts} color={color} lineWidth={1.4} transparent opacity={0.5} />
      <instancedMesh ref={ref} args={[undefined, undefined, count]} key={count}>
        <sphereGeometry args={[1, 10, 10]} />
        <meshBasicMaterial color={color} toneMapped={false} />
      </instancedMesh>
      {tagged && <Html position={[mid.x + ox, mid.y, mid.z + oz]} center zIndexRange={[15, 0]}>
        <span className="flow-tag">{num(Math.abs(mw))} MW {mw >= 0 ? 'in' : 'out'}</span>
      </Html>}
    </group>
  )
}

// Generation fleet: Blender models (tools/blender/build_models.py), lit from the hour's output.
const GLB = { nuclear: '/models/twin/nuclear.glb', chp: '/models/twin/chp.glb', dam: '/models/twin/dam.glb',
  turbine: '/models/twin/turbine.glb', house: '/models/twin/house.glb' }
Object.values(GLB).forEach((u) => useGLTF.preload(u))
// `turn`: a quarter-turn or less, so that the plants do not stand in rank and file
const SITES: Record<string, { at: [number, number]; ref: number; turn: number }> = {
  nuclear: { at: [22.3, 61.3], ref: 4400, turn: -0.35 },            // Olkiluoto
  hydro: { at: [27.3, 65.75], ref: 3000, turn: 0.2 },               // the Kemijoki and the Iijoki
  wind: { at: [24.9, 63.9], ref: 7000, turn: 0 },                   // Ostrobothnia
  chp_district_heat: { at: [24.1, 60.95], ref: 3000, turn: 0.22 },  // Helsinki region
  chp_industry: { at: [28.2, 61.7], ref: 2000, turn: -0.4 },        // Kymi / Saimaa mills
  reserve_small: { at: [25.3, 62.3], ref: 600, turn: 0.1 },         // central Finland
}
const sizeOf = (mw: number, ref: number) => 1.55 * (mw <= 1 ? 0.35 : 0.55 + 0.75 * Math.sqrt(Math.min(mw, ref * 1.4) / ref))

/** One Blender model: emission follows output (0..1); an optional node spins (turbine rotor). */
function TwinModel({ url, scale, level, color, spin = 0, reducedMotion, utc }: { url: string; scale: number; level: number; color: string; spin?: number; reducedMotion: boolean; utc?: string }) {
  const { scene } = useGLTF(url)
  const { model, lamps, night } = useMemo(() => {
    const m = scene.clone(true)
    m.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      mesh.castShadow = true
      mesh.receiveShadow = true
      mesh.material = (mesh.material as THREE.Material).clone()
    })
    return { model: m, ...flood(m, url) }
  }, [scene, url])
  const rotor = useMemo(() => model.getObjectByName('rotor') ?? null, [model])
  useEffect(() => {
    model.traverse((o) => {
      const mat = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined
      if (!mat || !('emissive' in mat)) return
      if (mat.name.startsWith('Emit_')) {
        mat.emissive.set(level > 0.01 ? color : '#2A3540')
        mat.emissiveIntensity = level > 0.01 ? 0.6 + 2.2 * level : 0.3
      }
    })
  }, [model, level, color])
  useFrame((_, dt) => { if (rotor && !reducedMotion) rotor.rotation.z -= dt * spin })
  return <group scale={scale}><primitive object={model} /><Lamps lamps={lamps} night={night} utc={utc} /></group>
}

function WindFarm({ mw, ground, reducedMotion, utc }: { mw: number; /** the ground's height at each turbine, seen from the farm's middle */ ground: (x: number, z: number) => number; reducedMotion: boolean; utc?: string }) {
  const n = Math.max(1, Math.min(7, Math.round(mw / 1000)))   // one model turbine per ~1 GW
  const level = Math.min(1, mw / 7000)
  const spots: [number, number][] = [[-0.14, 0.04], [0.16, -0.1], [0.02, 0.3], [-0.3, -0.2], [0.34, 0.16], [-0.38, 0.24], [0.4, -0.3]]
  return (
    <group>
      {spots.slice(0, n).map(([x, z], i) => (
        <group key={i} position={[x, ground(x, z), z]} rotation={[0, -0.35, 0]}>
          <TwinModel url={GLB.turbine} scale={0.17} level={level} color={MIX_COLOR.wind} spin={level > 0.01 ? 1 + level * 4 : 0} reducedMotion={reducedMotion} utc={utc} />
        </group>
      ))}
    </group>
  )
}

const VILLAGE_AT: [number, number] = [28.0, 64.15], VILLAGE_R = 0.52
const PINES = [[-0.48, -0.12, 0.05], [-0.36, -0.3, 0.06], [0.33, -0.28, 0.055], [0.47, -0.14, 0.045], [-0.5, 0.2, 0.045], [0.5, 0.2, 0.05], [0.24, -0.4, 0.045]]
const STREET: Lamp[] = [[-0.12, 0.05, 0.16, 0.13], [0.12, 0.05, 0.16, 0.13], [-0.2, 0.05, -0.12, 0.13], [0.2, 0.05, -0.12, 0.13]]
// Footprint radius of each model in its own units (before scaling).
const FOOT: Record<string, number> = { nuclear: 0.4, hydro: 0.46, wind: 0.4, chp_district_heat: 0.36, chp_industry: 0.36, reserve_small: 0.38 }

function insidePoly(poly: [number, number][], [x, z]: [number, number]) {
  let inside = false
  for (let a = 0, b = poly.length - 1; a < poly.length; b = a++) {
    const [xa, za] = poly[a], [xb, zb] = poly[b]
    if ((za > z) !== (zb > z) && x < ((xb - xa) * (z - za)) / (zb - za) + xa) inside = !inside
  }
  return inside
}

/** Models are far larger than real plants, so at true coordinates they would hang over the coast or overlap. Relax the layout: each footprint
 *  (a ring of 12 points) must lie on Finland, and footprints must not overlap, nor cover the example village; offenders slide inland. */
function settle(start: Record<string, [number, number]>, radius: Record<string, number>) {
  const poly = OUTLINES.FI[0].map(toWorld)
  const cx = poly.reduce((a, p) => a + p[0], 0) / poly.length
  const cz = poly.reduce((a, p) => a + p[1], 0) / poly.length
  const pos: Record<string, [number, number]> = Object.fromEntries(Object.entries(start).map(([k, v]) => [k, [...v] as [number, number]]))
  const fits = (k: string) => Array.from({ length: 12 }, (_, i) => (i / 12) * Math.PI * 2)
    .every((a) => insidePoly(poly, [pos[k][0] + Math.cos(a) * radius[k], pos[k][1] + Math.sin(a) * radius[k]]))
  const keys = Object.keys(pos), [vx, vz] = toWorld(VILLAGE_AT)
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
      const dx = pos[k][0] - vx, dz = pos[k][1] - vz, d = Math.hypot(dx, dz) || 1e-3, need = radius[k] + VILLAGE_R
      if (d < need) { pos[k] = [vx + (dx / d) * (need + 0.01), vz + (dz / d) * (need + 0.01)]; moved = true }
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

function Plants({ mix, t, reducedMotion, utc }: { mix: Record<string, number>; t: Terrain; reducedMotion: boolean; utc?: string }) {
  const sc = (k: string) => (k === 'wind' ? 2.1 : sizeOf(mix[k] ?? 0, SITES[k].ref))
  const lvl = (k: string) => Math.min(1, (mix[k] ?? 0) / SITES[k].ref)
  // Layout depends only on the (rounded) model sizes, so it re-settles when sizes change noticeably, not every frame.
  const sizeKey = Object.keys(SITES).map((k) => sc(k).toFixed(1)).join(',')
  const pos = useMemo(() => settle(
    Object.fromEntries(Object.keys(SITES).map((k) => [k, toWorld(SITES[k].at)])),
    Object.fromEntries(Object.keys(SITES).map((k) => [k, FOOT[k] * sc(k) + 0.06])),
  ), [sizeKey]) // eslint-disable-line react-hooks/exhaustive-deps
  const place = (k: string) => ({ position: [pos[k][0], groundAt(t, ...pos[k]), pos[k][1]] as [number, number, number], rotation: [0, SITES[k].turn, 0] as [number, number, number], scale: sc(k) })
  return (
    <group>
      <group {...place('nuclear')}>
        <TwinModel url={GLB.nuclear} scale={0.11} level={lvl('nuclear')} color={MIX_COLOR.nuclear} reducedMotion={reducedMotion} utc={utc} />
      </group>
      <group {...place('hydro')}>
        <TwinModel url={GLB.dam} scale={0.1} level={lvl('hydro')} color={MIX_COLOR.hydro} reducedMotion={reducedMotion} utc={utc} />
      </group>
      <group {...place('wind')}><WindFarm mw={mix.wind ?? 0} ground={(x, z) => (groundAt(t, pos.wind[0] + x * sc('wind'), pos.wind[1] + z * sc('wind')) - groundAt(t, ...pos.wind)) / sc('wind')} reducedMotion={reducedMotion} utc={utc} /></group>
      {(['chp_district_heat', 'chp_industry'] as const).map((k) => (
        <group key={k} {...place(k)}>
          <TwinModel url={GLB.chp} scale={0.19} level={lvl(k)} color={MIX_COLOR[k]} reducedMotion={reducedMotion} utc={utc} />
        </group>
      ))}
      <group {...place('reserve_small')}>
        {[[-0.2, 0, 0.3], [0.05, 0.12, -0.2], [0.28, -0.05, 0.5]].map(([x, z, r], i) => (
          <group key={i} position={[x, 0, z]} rotation={[0, r, 0]}>
            <TwinModel url={GLB.house} scale={0.022} level={lvl('reserve_small')} color={MIX_COLOR.reserve_small} reducedMotion={reducedMotion} utc={utc} />
          </group>
        ))}
      </group>
    </group>
  )
}

/** The example village of the next scale, standing on the map. Where it stands is made up; the way into it is not. */
function Village({ t, label, utc }: { t: Terrain; label: string; utc?: string }) {
  const { scene: house } = useGLTF('/models/twin/house_village.glb')
  const { scene: flats } = useGLTF('/models/twin/apartment.glb')
  const { scene: pine } = useGLTF('/models/twin/pine.glb')
  const [x, z] = toWorld(VILLAGE_AT), y = groundAt(t, x, z) + 0.01
  const pines = useMemo(() => PINES.map(([px, pz, s]) => { const m = pine.clone(true); m.position.set(px, 0, pz); m.scale.setScalar(s); return m }), [pine])
  const homes = useMemo(() => ([[house, -0.27, 0.05, 0.3], [house, 0.27, 0.05, -0.42], [flats, 0, -0.2, 0]] as const).map(([src, hx, hz, turn]) => {
    const m = src.clone(true)
    m.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      const mat = (mesh.material as THREE.MeshStandardMaterial).clone()
      if (mat.name === 'Emit_Window' || mat.name === 'Twin_Glass') { mat.emissive.set('#FFB866'); mat.emissiveIntensity = 1.2 }
      mesh.material = mat
    })
    m.position.set(hx, 0, hz); m.rotation.y = turn; m.scale.setScalar(0.0235)
    return m
  }), [house, flats])
  const shared = useMemo<Shared>(() => ({ community: { at: [x, y, z], r: VILLAGE_R }, household: { at: [x + 0.27, y + 0.06, z + 0.05], r: 0.11 } }), [x, y, z])
  return (
    <group position={[x, y, z]}>
      {[...homes, ...pines].map((m, i) => <primitive key={i} object={m} />)}
      <Lamps lamps={STREET} utc={utc} />
      <Html position={[0, 0.05, VILLAGE_R + 0.36]} center zIndexRange={[12, 0]}>
        <a className="note village-link" href="#simulate/community">{label}</a>
      </Html>
      <Handover id="market" shared={shared} />
    </group>
  )
}

function Camera({ focus, resetKey, bare, fly, still }: { focus: string | null; resetKey: number; bare?: boolean; fly?: number | null; still: boolean }) {
  const ref = useRef<CameraControls>(null)
  useEffect(() => {
    const c = ref.current
    if (!c) return
    if (fly === 0) { // the tour opens low over the south coast and rises until the whole system is in view
      const [x, z] = toWorld([24.9, 60.2])
      c.smoothTime = 3.4
      void c.setLookAt(x - 5, 5.5, z + 8, x + 0.5, 0, z - 2, false)
      void c.setLookAt(x + 1.5, 24, z + 18, x - 1, 0, z - 1.5, !still)
      return
    }
    if (fly === 1) { // down to the wind farms on the west coast
      const [x, z] = toWorld(SITES.wind.at)
      c.smoothTime = 1.6
      void c.setLookAt(x + 3.5, 10, z + 12, x + 0.4, 0, z + 0.8, !still)
      return
    }
    c.smoothTime = 0.6
    if (bare) { void (window.innerWidth > 960 ? c.setLookAt(-5.4, 23, 21, -4, 0, 1.4, false) : c.setLookAt(0, 30, 25, 0, 0, 0.6, false)); return }
    if (!focus) {
      if (window.innerWidth < 961) void c.setLookAt(0.4, 28, 22, 0.2, 0, 0.6, true) // narrow: the panel sits beside the map, so centre it
      else void c.setLookAt(0.6, 31, 26, -0.2, 0, 0.4, true)
      return
    }
    const [x, z] = toWorld(ZONES[focus].label)
    void c.setLookAt(x + 3, 12, z + 11, x, 0.5, z, true) // eased dolly + pan, Cinemachine-style framing
  }, [focus, resetKey, bare, fly, still])
  return <CameraControls ref={ref} minDistance={6} maxDistance={55} maxPolarAngle={1.2} smoothTime={0.6} enabled={!bare} />
}

export function World({ scene, hour, ghostFi, baseFi, focus, onFocus, reducedMotion, bare, village }: Props) {
  const t = use(loadTerrain())
  const fi = scene.zones.FI
  const mix = useMemo(() => Object.fromEntries(Object.entries(fi.mix_mw).map(([k, v]) => [k, Math.max(0, v[hour] ?? 0)])), [fi, hour])
  const prices = useMemo(() => Object.fromEntries(Object.keys(ZONES).map((id) => [id, ZONES[id].context ? null : scene.zones[id]?.price[hour]])), [scene, hour])
  return (
    <>
      <Land t={t} prices={prices} selected={focus} onSelect={bare ? undefined : onFocus} />
      <TownLights t={t} utc={scene.hours_utc[hour]} />
      {Object.keys(ZONES).filter((id) => !ZONES[id].context).map((id) => (
        <Zone key={id} id={id} t={t} price={prices[id]} withheld={id in (scene.withheld_prices ?? {})} ghost={id === 'FI' ? ghostFi : undefined} base={baseFi} selected={focus === id} onSelect={onFocus} bare={bare} />
      ))}
      {Object.entries(LINKS).map(([z, l]) => {
        const mw = scene.flows_mw[z]?.[hour]
        return mw == null ? null : <Stream key={z} id={z} from={l.from} to={l.to} mw={mw} reducedMotion={reducedMotion} bare={bare} />
      })}
      {/* no measured generation for this hour: no plants, rather than plants at zero */}
      {Object.values(fi.mix_mw).some((s) => s[hour] != null) && <Plants mix={mix} t={t} reducedMotion={reducedMotion} utc={scene.hours_utc[hour]} />}
      {village && <Village t={t} label={village} utc={scene.hours_utc[hour]} />}
    </>
  )
}

type Props = { scene: MarketScene; hour: number; ghostFi?: number; /** the model's price without the change: what the scenario compares with */ baseFi?: number; focus: string | null; onFocus: (z: string | null) => void; reducedMotion: boolean
  /** the Overview's backdrop: no labels, no picking, fixed camera */ bare?: boolean; /** stop of the guided tour */ fly?: number | null
  /** name of the example village; given where the next scale can be reached from the map */ village?: string }

export default function Market3D({ resetKey = 0, ...props }: Props & { resetKey?: number }) {
  return (
    <Canvas resize={{ offsetSize: true }} shadows dpr={[1, 1.75]} camera={{ position: [1.5, 30, 24], fov: 32 }} onPointerMissed={(e) => { if (onMap(e)) props.onFocus(null) }}
      role="group" aria-label="3D market map on real terrain: zones lit by price, interconnector flows as particle streams. The flat map offers the same data.">
      <color attach="background" args={['#070B10']} />
      {/* studio light from local Lightformers: soft reflections without downloading an HDR */}
      <Environment resolution={128} frames={1}>
        <Lightformer intensity={1.2} position={[0, 6, 4]} scale={[10, 4, 1]} color="#E6EEF5" />
        <Lightformer intensity={0.5} position={[-6, 3, -4]} scale={[6, 3, 1]} color="#7FA8C9" />
      </Environment>
      <ambientLight intensity={0.5} color="#DCE6EF" />
      <hemisphereLight args={['#C9D8E6', '#070B10', 0.45]} />
      <directionalLight position={[-6, 14, -8]} intensity={1.4} color="#E6EEF5" castShadow />
      <Grid position={[0, -0.03, 0]} args={[60, 60]} cellSize={0.5} cellThickness={0.3} cellColor="#101922" sectionSize={2.5}
        sectionThickness={0.7} sectionColor="#1B2C3B" fadeDistance={40} fadeStrength={1.5} infiniteGrid={false} />
      <Suspense fallback={null}><World {...props} /></Suspense>
      <Camera focus={props.focus} resetKey={resetKey} bare={props.bare} fly={props.fly} still={props.reducedMotion} />
      <EffectComposer multisampling={4}>
        <Vignette offset={0.35} darkness={0.5} />
      </EffectComposer>
    </Canvas>
  )
}
