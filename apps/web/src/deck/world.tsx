// What stands behind the slides at /deck: the site's own map, village, house and batteries as still models in one dark
// room. Each slide has a camera position; a new slide sends the camera there and then nothing is drawn until the next one.
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import * as THREE from 'three'
import type { Interval, MarketScene, Profile } from '../api'
import { Cabinet } from '../invest/Invest3D'
import { World as MarketWorld } from '../market/Market3D'
import { Bare } from '../scene/alone'
import { drawnInSoftware } from '../scene/handover'
import { World as HouseWorld } from '../scene/HouseScene'
import { Sky } from '../scene/surface'
import { World as VillageWorld, type Flows, type VillageHome } from '../scene/VillageScene'

type Three = [number, number, number]
const SETS = { map: [0, 0, 0], village: [80, 0, 0], house: [150, 0, 0], battery: [190, 0, 0] } satisfies Record<string, Three>
/** One per slide: the set, the camera and what it looks at (both in the set's own coordinates), the field of view, and the shift to the right (0.15 unless given). */
const VIEWS: { set: keyof typeof SETS; at: Three; to: Three; fov?: number; right?: number }[] = [
  { set: 'map', at: [-1.6, 17.1, 16.7], to: [-3.7, 0, 0.3], fov: 32 },     // title: the Nordics
  { set: 'map', at: [-0.4, 9.6, 12.8], to: [0, 0, 1.4] },                  // prices: the lights of Finland
  { set: 'map', at: [0.6, 31, 26], to: [-0.2, 0, 0.4], fov: 32 },          // three scales
  { set: 'map', at: [4.7, 1.55, 2.0], to: [1.6, 0.87, -0.7] },             // the wind farms
  { set: 'village', at: [10.3, 5, 14.9], to: [0.8, 1.05, 0], right: 0.1 },
  { set: 'house', at: [10.1, 4.8, 13.9], to: [-2.05, 1.9, 1.45], right: 0.1 },
  { set: 'battery', at: [-1.8, 1.45, 6.7], to: [0, 0, 0], fov: 36, right: 0.36 },
  { set: 'map', at: [0.5, 1.7, 7.5], to: [-0.75, 0.2, 3] },               // demand: the power stations of the south
  { set: 'map', at: [3.8, 2.7, 7.2], to: [0.4, 0.1, 0] },                  // how it works
  { set: 'village', at: [-9, 9, 17], to: [0, 0.5, 0] },                    // limits
  { set: 'map', at: [2.2, 14, 15], to: [0.4, 0, 0.2] },                    // end
]
const DUSK = '2026-03-20T16:45:00Z'

// The slides give the numbers. The map is lit evenly and its power stations have round sizes, so it stands for no hour.
const MARKET = {
  zones: Object.fromEntries(['FI', 'SE1', 'SE3', 'EE', 'NO4'].map((id) => [id, { price: [45], mix_mw: id === 'FI' ? { nuclear: [4000], hydro: [2000], wind: [5000], chp_district_heat: [1800], chp_industry: [1000], reserve_small: [100] } : {} }])),
  flows_mw: {}, hours_utc: [DUSK],
} as unknown as MarketScene

const HOMES: VillageHome[] = [
  { key: 0, kind: 'house', label: '', solarKwp: 6, batteryKwh: 10, car: true, own: true },
  { key: 1, kind: 'house', label: '', solarKwp: 6, batteryKwh: 0, car: false },
  { key: 2, kind: 'house', label: '', solarKwp: 0, batteryKwh: 0, car: true },
  { key: 3, kind: 'flat', label: '', solarKwp: 0, batteryKwh: 0, car: false },
]
const HOME: Flows = { load: 1.8, car: 0, solar: 0, battery: 0, soc: 7, net: 0, local: 0 }
const nothing = () => {}
const plain = () => ''

/** The ring round the house: the day's prices from slide 2, coloured by the plan on slide 6. */
function day(prices: number[]): Interval[] {
  return prices.map((p, i) => ({
    index: i, start_utc: new Date(Date.UTC(2026, 2, 19, 22, i * 15)).toISOString(), end_utc: '', price_eur_mwh: p, buy_eur_kwh: p / 1000, sell_eur_kwh: p / 1000,
    load_kw: 1.8, pv_available_kw: 0, pv_used_kw: 0, import_kw: 0, export_kw: 0, charge_kw: i >= 42 && i < 65 ? 1 : 0, discharge_kw: i >= 65 ? 1 : 0, soc_start_kwh: 9, soc_end_kwh: 9, cost_eur: 0,
  }))
}
const PROFILE = { synthetic: true, solar: { capacity_kwp: 6 }, battery: { capacity_kwh: 11.5, reserve_kwh: 1 }, grid: {}, consumption: {} } as unknown as Profile

function Sets({ prices }: { prices: number[] }) {
  const intervals = useMemo(() => day(prices), [prices])
  return (
    <Bare value={true}>
      <MarketWorld scene={MARKET} hour={0} focus={null} onFocus={nothing} reducedMotion bare village=" " />
      <group position={SETS.village}>
        <VillageWorld homes={HOMES} flows={HOMES.map((h) => ({ ...HOME, soc: h.batteryKwh * 0.7 }))} common={{ batteryKwh: 40, solarKwp: 10, chargers: 2, flow: { ...HOME, soc: 28 } }} grid={{ imp: 0, exp: 0 }} startUtc={DUSK}
          selected={null} onSelect={nothing} text={{ kw: plain, grid: '', common: '', hint: '', loading: '' }} reducedMotion resetKey={0} lite />
      </group>
      <group position={SETS.house}>
        <HouseWorld intervals={intervals} index={75} onIndex={nothing} profile={PROFILE} selected={null} onSelect={nothing} reducedMotion resetKey={0} setDragging={nothing} plain={false} />
      </group>
      <group position={SETS.battery}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><circleGeometry args={[4.5, 64]} /><meshStandardMaterial color="#121B24" roughness={0.9} /></mesh>
        {[10, 15].map((kwh, i) => <group key={kwh} position={[(i - 0.5) * 1.3, 0, 0]} rotation={[0, -0.2, 0]}><Cabinet opt={{ label: '', capacity: kwh, power: kwh / 2, capex: 0 }} selected={i === 0} onSelect={nothing} label="" /></group>)}
      </group>
    </Bare>
  )
}

type Pose = { at: THREE.Vector3; to: THREE.Vector3; fov: number; /** how far the picture sits right of the middle, clear of the text: share of the width */ right: number }
const ease = (u: number) => (u < 0.5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2)

function Camera({ software, onReady }: { software: boolean; onReady: () => void }) {
  const { gl, scene, camera, size, invalidate, setDpr } = useThree()
  const sharp = Math.min(1.5, devicePixelRatio)
  const cam = camera as THREE.PerspectiveCamera, key = useRef<THREE.DirectionalLight>(null), aim = useMemo(() => new THREE.Object3D(), [])
  const now = useRef<Pose | null>(null), trip = useRef<{ from: Pose; to: Pose; t0: number; ms: number; lift: number; set: Three } | null>(null)

  const tools = useMemo(() => {
    const pose = (n: number): Pose => {
      const v = VIEWS[n] ?? VIEWS[0], o = new THREE.Vector3(...SETS[v.set]), to = new THREE.Vector3(...v.to)
      const back = Math.max(1, 1.15 / (size.width / size.height)) // upright screens see less to the sides: step back
      return { at: new THREE.Vector3(...v.at).sub(to).multiplyScalar(back).add(to).add(o), to: to.add(o), fov: v.fov ?? 35, right: size.width > size.height ? v.right ?? 0.15 : 0 }
    }
    const put = (p: Pose) => { now.current = p; cam.position.copy(p.at); cam.lookAt(p.to); cam.fov = p.fov; cam.setViewOffset(size.width, size.height, -p.right * size.width, p.right ? 0 : size.height * 0.16, size.width, size.height) }
    /** The one light with shadows stands by the set on show. Nothing moves, so its shadows are drawn once per visit. */
    const light = (set: Three) => {
      const l = key.current
      if (!l || (aim.position.x === set[0] && !l.shadow.needsUpdate && l.userData.placed)) return
      aim.position.set(...set); l.position.set(set[0] - 9, 14, set[2] + 10); aim.updateMatrixWorld(); l.updateMatrixWorld()
      l.shadow.needsUpdate = true; l.userData.placed = true
    }
    return { pose, put, light }
  }, [cam, size, aim])

  // go where the slide says
  useEffect(() => {
    const jump = software || matchMedia('(prefers-reduced-motion: reduce)').matches
    const go = () => {
      const n = Number(document.body.dataset.view ?? 0), to = tools.pose(n), set = SETS[(VIEWS[n] ?? VIEWS[0]).set]
      if (jump || !now.current) { trip.current = null; tools.put(to); tools.light(set) }
      else {
        const far = now.current.to.distanceTo(to.to)
        trip.current = { from: now.current, to, t0: 0, ms: far > 40 ? 1500 : 1200, lift: far > 40 ? far * 0.16 : 0, set }
        setDpr(Math.min(1, sharp)) // a laptop's own graphics keep up with the flight this way; the picture sharpens on landing
      }
      invalidate()
    }
    now.current = null // a new window size: stand there at once
    go()
    addEventListener('view', go)
    return () => removeEventListener('view', go)
  }, [tools, software, invalidate, setDpr, sharp])

  useFrame(() => {
    const t = trip.current
    if (!t) return
    const time = performance.now()
    t.t0 ||= time
    const u = Math.min(1, (time - t.t0) / t.ms), e = ease(u)
    const to = t.from.to.clone().lerp(t.to.to, e), a = t.from.at.clone().sub(t.from.to), b = t.to.at.clone().sub(t.to.to)
    const reach = a.length() ** (1 - e) * b.length() ** e // even steps in distance look like even speed
    const at = a.normalize().lerp(b.normalize(), e).normalize().multiplyScalar(reach).add(to)
    at.y += Math.sin(Math.PI * e) * t.lift
    tools.put({ at, to, fov: t.from.fov + (t.to.fov - t.from.fov) * e, right: t.from.right + (t.to.right - t.from.right) * e })
    if (e >= 0.5) tools.light(t.set)
    if (u < 1) invalidate(); else { trip.current = null; setDpr(sharp) }
  }, -1)

  // prepare every shader and texture before the first picture, so that no flight has to wait for one
  useEffect(() => {
    let gone = false
    const frame = () => new Promise((ok) => requestAnimationFrame(ok))
    void (async () => {
      await frame()
      if (!software) {
        await Promise.race([gl.compileAsync(scene, camera), new Promise((ok) => setTimeout(ok, 6000))])
        const hidden: THREE.Object3D[] = []
        scene.traverse((o) => { if (o.frustumCulled) { hidden.push(o); o.frustumCulled = false } }) // what is out of sight too
        for (const set of Object.keys(SETS) as (keyof typeof SETS)[]) {
          if (gone) return
          const p = now.current!, n = VIEWS.findIndex((v) => v.set === set)
          tools.put(tools.pose(n)); tools.light(SETS[set]); gl.render(scene, camera); tools.put(p)
          await frame()
        }
        for (const o of hidden) o.frustumCulled = true
        tools.light(SETS[(VIEWS[Number(document.body.dataset.view ?? 0)] ?? VIEWS[0]).set])
      }
      if (!gone) { invalidate(); await frame(); onReady() }
    })()
    return () => { gone = true }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  return <>
    <primitive object={aim} />
    <directionalLight ref={key} target={aim} intensity={1.1} color="#E6EEF5" castShadow={!software} shadow-autoUpdate={false} shadow-mapSize={[2048, 2048]} shadow-bias={-0.0005}
      shadow-camera-left={-16} shadow-camera-right={16} shadow-camera-top={16} shadow-camera-bottom={-16} shadow-camera-far={60} />
  </>
}

function Room({ prices }: { prices: number[] }) {
  const [software] = useState(drawnInSoftware) // then without flights and shadows
  const [ready, setReady] = useState(false)
  useEffect(() => { // the still has done its work once the 3D has faded in; on the dimmed slides it would show through
    if (!ready) return
    const id = setTimeout(() => { document.getElementById('world')!.style.background = 'none' }, 600)
    return () => clearTimeout(id)
  }, [ready])
  return (
    <div className={ready ? 'room on' : 'room'}>
      <Canvas frameloop="demand" shadows={!software} dpr={software ? 0.5 : [1, 1.5]} gl={{ antialias: !software, powerPreference: 'high-performance' }} camera={{ near: 0.2, far: 260, fov: 35 }} style={{ pointerEvents: 'none' }}>
        <color attach="background" args={['#070B10']} />
        <fog attach="fog" args={['#070B10', 48, 100]} />
        <Sky k={0.3} />
        <ambientLight intensity={0.45} color="#DCE6EF" />
        <hemisphereLight args={['#C9D8E6', '#0A0F14', 0.55]} />
        <directionalLight position={[8, 6, -10]} intensity={0.5} color="#7FA8C9" />
        <Suspense fallback={null}>
          <Sets prices={prices} />
          <Camera software={software} onReady={() => setReady(true)} />
        </Suspense>
      </Canvas>
    </div>
  )
}

createRoot(document.getElementById('world')!).render(<Room prices={(window as unknown as { dayPrices: number[] }).dayPrices} />)
