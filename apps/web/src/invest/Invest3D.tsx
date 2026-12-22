// Battery showroom: each option is a cabinet on a paper plinth, stacked from 2.5 kWh modules (size you can see).
// A coral ribbon marks the installed price. After a comparison, each year's savings stack beside the cabinet as a slab
// (same yearly cash flows the payback figure uses: capacity fade included, undiscounted); slabs above the ribbon are
// profit and glow green. If the pile never reaches the ribbon, the battery does not pay back within its lifetime.
// Camera: drei CameraControls glides to the selected option (Cinemachine-style framing).
import { CameraControls, RoundedBox, SoftShadows, useGLTF } from '@react-three/drei'
import { Html } from '../scene/Html'
import { Canvas, useFrame } from '@react-three/fiber'
import { EffectComposer, Vignette } from '@react-three/postprocessing'
import { Suspense, useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { eur } from '../format'
import { C } from '../palette'
import type { Opt } from './options'

export type Tower = { years: number[]; capex: number; payback: number | null; beyond: number | null }

export const SPACING = 3.4
export const EUR_PER_UNIT = 2600 // € -> world height
const MODULE_KWH = 2.5
const xOf = (i: number, n: number) => (i - (n - 1) / 2) * SPACING

const MODULE_GLB = '/models/twin/battery_module.glb' // own work, Blender (tools/blender/build_models.py)
useGLTF.preload(MODULE_GLB)

/** One 2.5 kWh module from the Blender model; its status LED brightens when the option is selected. */
function Module({ lit }: { lit: boolean }) {
  const { scene } = useGLTF(MODULE_GLB)
  const m = useMemo(() => {
    const c = scene.clone(true)
    c.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (mesh.isMesh) { mesh.castShadow = true; mesh.receiveShadow = true; mesh.material = (mesh.material as THREE.Material).clone() }
    })
    return c
  }, [scene])
  useEffect(() => {
    m.traverse((o) => {
      const mat = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined
      if (mat?.name === 'Emit_Data') { mat.emissive.set(C.turquoise); mat.emissiveIntensity = lit ? 3 : 1.2 }
    })
  }, [m, lit])
  return <primitive object={m} rotation={[0, Math.PI, 0]} /> // the model's face points -z; turn it to the camera
}

export function Cabinet({ opt, selected, onSelect, label }: { opt: Opt; selected: boolean; onSelect: () => void; label: string }) {
  const modules = Math.max(1, Math.round(opt.capacity / MODULE_KWH))
  const leds = Math.max(1, Math.min(8, Math.round(opt.power)))
  const h = 0.24
  return (
    <group onClick={(e) => { e.stopPropagation(); onSelect() }}
      onPointerOver={() => { document.body.style.cursor = 'pointer' }} onPointerOut={() => { document.body.style.cursor = '' }}>
      {Array.from({ length: modules }, (_, k) => (
        <group key={k} position={[0, 0.2 + k * (h + 0.03), 0]}>
          <Suspense fallback={null}><Module lit={selected} /></Suspense>
        </group>
      ))}
      {/* base with power LEDs: one per kW */}
      <RoundedBox args={[1, 0.2, 0.62]} radius={0.04} position={[0, 0.1, 0]} castShadow><meshStandardMaterial color="#141D26" roughness={0.6} /></RoundedBox>
      {Array.from({ length: leds }, (_, k) => (
        <mesh key={k} position={[-0.36 + k * 0.08, 0.1, 0.315]}><circleGeometry args={[0.022, 12]} /><meshBasicMaterial color="#DCE6EF" toneMapped={false} /></mesh>
      ))}
      <Html position={[0, 0.2 + modules * (h + 0.03) + 0.25, 0]} center zIndexRange={[20, 0]}>
        <span className="flow-tag">{label}</span>
      </Html>
    </group>
  )
}

/** Panels on a tilted frame, one per kWp. */
function Panels({ opt, selected, onSelect, label }: { opt: Opt; selected: boolean; onSelect: () => void; label: string }) {
  const n = Math.round(opt.solar ?? 0), cols = Math.min(4, Math.ceil(Math.sqrt(n))), rows = Math.ceil(n / cols)
  const w = 0.29, h = 0.42
  return (
    <group onClick={(e) => { e.stopPropagation(); onSelect() }}
      onPointerOver={() => { document.body.style.cursor = 'pointer' }} onPointerOut={() => { document.body.style.cursor = '' }}>
      <group position={[0, 0.12, 0.35]} rotation={[-0.75, 0, 0]}>
        {Array.from({ length: n }, (_, k) => (
          <group key={k} position={[(k % cols - (cols - 1) / 2) * w, h / 2 + Math.floor(k / cols) * h, 0]}>
            <mesh castShadow receiveShadow><boxGeometry args={[w * 0.95, h * 0.96, 0.03]} /><meshStandardMaterial color={selected ? '#B9C6D2' : '#7C8A97'} metalness={0.7} roughness={0.35} /></mesh>
            <mesh position={[0, 0, 0.017]}><planeGeometry args={[w * 0.89, h * 0.91]} /><meshStandardMaterial color="#16335C" metalness={0.5} roughness={0.22} emissive="#1D4A86" emissiveIntensity={selected ? 0.55 : 0.3} /></mesh>
          </group>
        ))}
      </group>
      <Html position={[0, 0.35 + rows * h * 0.7, 0]} center zIndexRange={[20, 0]}><span className="flow-tag">{label}</span></Html>
    </group>
  )
}

/** Year slabs rising one after another; heights in € via EUR_PER_UNIT. */
function SavingsTower({ tower, reducedMotion }: { tower: Tower; reducedMotion: boolean }) {
  const t0 = useRef<number | null>(null)
  const refs = useRef<(THREE.Group | null)[]>([])
  const tops = useMemo(() => {
    let acc = 0
    return tower.years.map((v) => { const y0 = acc; acc += Math.max(0, v); return [y0, acc] as [number, number] })
  }, [tower])
  useFrame(({ clock }) => {
    if (t0.current == null) t0.current = clock.elapsedTime
    const t = reducedMotion ? 1e9 : clock.elapsedTime - t0.current
    refs.current.forEach((g, i) => {
      if (!g) return
      const p = Math.min(1, Math.max(0, (t - i * 0.12) / 0.35))
      g.scale.y = reducedMotion ? 1 : 1 - Math.pow(1 - p, 3)
      g.visible = p > 0 || reducedMotion
    })
  })
  return (
    <group position={[0.95, 0.2, 0]}>
      {tops.map(([a, b], i) => {
        const hgt = (b - a) / EUR_PER_UNIT
        // split a slab that straddles the price line: below = paper, above = profit green
        const line = tower.capex
        const below = Math.max(0, Math.min(b, line) - a) / EUR_PER_UNIT
        const above = hgt - below
        return (
          <group key={i} ref={(g) => { refs.current[i] = g }} position={[0, a / EUR_PER_UNIT, 0]}>
            {below > 0.001 && (
              <mesh position={[0, below / 2, 0]} castShadow><boxGeometry args={[0.52, Math.max(0.004, below - 0.012), 0.52]} />
                <meshStandardMaterial color={i % 2 ? '#2A3642' : '#34414E'} roughness={0.7} /></mesh>
            )}
            {above > 0.001 && (
              <mesh position={[0, below + above / 2, 0]} castShadow><boxGeometry args={[0.52, Math.max(0.004, above - 0.012), 0.52]} />
                <meshStandardMaterial color={i % 2 ? '#3FAE7E' : '#5FD6A2'} emissive="#5FD6A2" emissiveIntensity={0.45} roughness={0.5} /></mesh>
            )}
          </group>
        )
      })}
      {/* payback marker: a small turquoise ring where the pile crosses the price line */}
      {tower.payback != null && (
        <mesh position={[0, tower.capex / EUR_PER_UNIT, 0]}><boxGeometry args={[0.6, 0.025, 0.6]} /><meshBasicMaterial color={C.turquoise} toneMapped={false} /></mesh>
      )}
    </group>
  )
}

/** The installed price as a line of light at its height: the pile has to reach it to pay back. */
function PriceRibbon({ capex, met }: { capex: number; met: boolean | null }) {
  const y = 0.2 + capex / EUR_PER_UNIT
  return (
    <group position={[0.4, y, 0]}>
      <mesh><boxGeometry args={[1.8, 0.018, 0.018]} /><meshBasicMaterial color={met === false ? '#9AA9B7' : '#F2F6FA'} toneMapped={false} /></mesh>
      {/* a faint plane so the line reads as a level, seen from any angle */}
      <mesh rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[1.8, 0.7]} /><meshBasicMaterial color="#F2F6FA" transparent opacity={0.05} depthWrite={false} side={THREE.DoubleSide} /></mesh>
      <Html position={[0, 0.2, 0]} center zIndexRange={[19, 0]}>
        <span className="price-tag is-centred">{eur(capex, 0)} installed</span>
      </Html>
    </group>
  )
}

function Camera({ focus, n, narrow }: { focus: number; n: number; narrow: boolean }) {
  const ref = useRef<CameraControls>(null)
  useEffect(() => {
    const c = ref.current
    if (!c) return
    if (focus < 0) void c.setLookAt(1.7, 6.2, 14.2, 1.7, 1.9, 0, true) // target right of centre leaves room for the card
    else {
      const x = xOf(focus, n) + 0.5
      if (narrow && window.innerWidth > 960) void c.setLookAt(x + 0.8, 3.2, 10.2, x + 0.6, 0.55, 0, true) // clear of the button below
      else if (narrow) void c.setLookAt(x + 0.4, 3.0, 7.0, x + 0.2, 1.1, 0, true) // portrait: pull back so one option fills the width
      else void c.setLookAt(x + 1.2, 3.8, 8.4, x, 1.3, 0, true)
    }
  }, [focus, n, narrow])
  return <CameraControls ref={ref} minDistance={4} maxDistance={22} maxPolarAngle={1.45} smoothTime={0.55} />
}

export default function Invest3D({ opts, towers, focus, onFocus, reducedMotion, narrow = false, children }: {
  opts: Opt[]; towers: (Tower | null)[]; focus: number; onFocus: (i: number) => void; reducedMotion: boolean; narrow?: boolean
  children?: (i: number) => React.ReactNode
}) {
  const n = opts.length
  return (
    <Canvas shadows dpr={[1, 1.75]} camera={{ position: [1.4, 6.2, 13.5], fov: 34 }} onPointerMissed={() => onFocus(-1)}
      role="group" aria-label="Options as battery cabinets sized by kWh or solar panels sized by kWp; after comparing, yearly savings stack up against a ribbon at the installed price. The table view has the same numbers.">
      <color attach="background" args={['#070B10']} />
      <fog attach="fog" args={['#070B10', 16, 34]} />
      <SoftShadows size={16} samples={10} focus={0.6} />
      <ambientLight intensity={0.55} color="#DCE6EF" />
      <hemisphereLight args={['#CFE3F5', '#0D1B2A', 0.45]} />
      <directionalLight position={[-5, 11, 7]} intensity={1.2} color="#E6EEF5" castShadow shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-9} shadow-camera-right={9} shadow-camera-top={9} shadow-camera-bottom={-9} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[60, 60]} /><meshStandardMaterial color="#080D12" roughness={1} /></mesh>
      {opts.map((o, i) => {
        if (narrow && i !== focus) return null // narrow screens show one battery; the arrows step through them
        const tw = towers[i]
        return (
          <group key={i} position={[xOf(i, n), 0, 0]}>
            <RoundedBox args={[2.5, 0.2, 1.6]} radius={0.05} position={[0.4, 0.1 - 0.2, 0]} receiveShadow castShadow>
              <meshStandardMaterial color={focus === i ? '#1A2632' : '#121A22'} roughness={0.9} />
            </RoundedBox>
            {o.solar ? <Panels opt={o} selected={focus === i} onSelect={() => onFocus(i)} label={`${o.solar} kWp`} />
              : <Cabinet opt={o} selected={focus === i} onSelect={() => onFocus(i)} label={`${o.capacity} kWh`} />}
            {tw && <SavingsTower key={tw.years.join(',') + tw.capex} tower={tw} reducedMotion={reducedMotion} />}
            <PriceRibbon capex={o.capex} met={tw ? tw.payback != null : null} />
            {children && (!narrow || i === focus) && (
              <Html position={[0.4, 0.02, 1.05]} zIndexRange={[25, 0]}>{children(i)}</Html>
            )}
          </group>
        )
      })}
      <Camera focus={focus} n={n} narrow={narrow} />
      <EffectComposer multisampling={4}>
        <Vignette offset={0.3} darkness={0.5} />
      </EffectComposer>
    </Canvas>
  )
}
