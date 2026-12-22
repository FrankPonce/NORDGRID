// What makes the village and the house look like places: uneven colour, darker feet, grain, ripples, sky in the glass.
// All of it is computed, nothing is downloaded, and none of it stands for data.
import { Environment, Lightformer } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'

/** Colour that varies from place to place and darkens towards the ground, as paint, wood and grass do. */
export function weather<T extends THREE.Material>(m: T, { size, amount, foot = 0, other }: { /** width of a patch */ size: number; amount: number; /** height over which a wall gets lighter */ foot?: number; /** second colour of the patches, as a factor */ other?: [number, number, number] }) {
  const [r, g, b] = other ?? [1, 1, 1]
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vPlace;').replace('#include <begin_vertex>', `#include <begin_vertex>
      vec4 place = vec4(position, 1.0);
      #ifdef USE_INSTANCING
        place = instanceMatrix * place;
      #endif
      vPlace = (modelMatrix * place).xyz;`)
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vPlace;
      float wHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float wNoise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(wHash(i), wHash(i + vec2(1, 0)), f.x), mix(wHash(i + vec2(0, 1)), wHash(i + vec2(1, 1)), f.x), f.y); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
      { vec2 q = (vPlace.xz + vPlace.y * vec2(0.7, 1.3)) / ${size.toFixed(3)};
        float n = wNoise(q) * 0.55 + wNoise(q * 2.7 + 9.0) * 0.3 + wNoise(q * 7.1 + 3.0) * 0.15;
        diffuseColor.rgb *= mix(vec3(1.0), vec3(${r.toFixed(3)}, ${g.toFixed(3)}, ${b.toFixed(3)}), smoothstep(0.35, 0.7, n)) * (1.0 + (n - 0.5) * ${(amount * 2).toFixed(3)});
        ${foot ? `diffuseColor.rgb *= mix(0.6, 1.0, smoothstep(0.0, ${foot.toFixed(3)}, vPlace.y));` : ''} }`)
  }
  m.customProgramCacheKey = () => `weather${size}|${amount}|${foot}|${other}`
  return m
}
const PLAIN = /Glass|PV|Emit/ // these carry data or light
export const weathered = <T extends THREE.Material>(m: T, size: number, foot: number) => (PLAIN.test(m.name) ? m : weather(m, { size, amount: 0.16, foot }))

const cache = new Map<string, THREE.CanvasTexture>()
function drawn(name: string, px: number, value: (x: number, y: number, rnd: () => number) => number, repeats = true) {
  let t = cache.get(name)
  if (!t) {
    const c = document.createElement('canvas'); c.width = c.height = px
    const g = c.getContext('2d')!, d = g.createImageData(px, px)
    let seed = 11
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    for (let i = 0; i < px * px; i++) { const v = value((i % px) / px, Math.floor(i / px) / px, rnd) * 255; d.data.set([v, v, v, 255], i * 4) }
    g.putImageData(d, 0, 0)
    t = new THREE.CanvasTexture(c)
    if (repeats) t.wrapS = t.wrapT = THREE.RepeatWrapping
    t.anisotropy = 8
    cache.set(name, t)
  }
  return t
}
const T = Math.PI * 2
/** Fine speckle: grass blades from above, asphalt, gravel. */
export const grain = (repeat: number) => { const t = drawn(`grain${repeat}`, 256, (_x, _y, r) => 0.72 + r() * 0.28); t.repeat.set(repeat, repeat); return t }
/** Round spot, white in the middle: pools of lamp light, shade under trees, land that ends in mist. */
export const spotFade = (solid = 0) => drawn(`spot${solid}`, 128, (x, y) => { const r = Math.hypot(x - 0.5, y - 0.5) * 2, k = Math.max(0, Math.min(1, (1 - r) / (1 - solid))); return k * k * (3 - 2 * k) }, false)
const ripples = () => drawn('ripples', 256, (x, y) => 0.5 + 0.13 * (Math.sin(T * (3 * x + 5 * y)) + Math.sin(T * (7 * x - 4 * y) + 1) + 0.7 * Math.sin(T * (11 * x + 9 * y) + 2) + 0.6 * Math.sin(T * (4 * x - 15 * y) + 4)))

export function Water({ color, radius, scale, still }: { color: THREE.Color; radius: number; scale: [number, number, number]; still: boolean }) {
  const bump = useMemo(() => { const t = ripples().clone(); t.repeat.set(9, 9); return t }, [])
  useFrame((_, dt) => { if (!still) { bump.offset.x += Math.min(dt, 0.1) * 0.012; bump.offset.y += Math.min(dt, 0.1) * 0.02 } })
  return <mesh rotation={[-Math.PI / 2, 0, 0]} scale={scale} receiveShadow><circleGeometry args={[radius, 96]} /><meshStandardMaterial color={color} roughness={0.22} metalness={0.35} bumpMap={bump} bumpScale={1.6} /></mesh>
}

/** Soft spots on the ground, many in one draw call. */
export function Spots({ at, size, color, opacity, light, y = 0.012 }: { at: [number, number][]; size: number; color: string; opacity: number; light?: boolean; y?: number }) {
  const map = useMemo(() => spotFade(), [])
  const ref = useRef<THREE.InstancedMesh>(null)
  return <instancedMesh key={at.length} renderOrder={1} args={[undefined, undefined, at.length]} ref={(m) => {
    ref.current = m
    if (!m) return
    const o = new THREE.Object3D(); o.rotation.x = -Math.PI / 2; o.scale.setScalar(size)
    at.forEach(([x, z], i) => { o.position.set(x, y, z); o.updateMatrix(); m.setMatrixAt(i, o.matrix) })
    m.instanceMatrix.needsUpdate = true
  }}><planeGeometry args={[1, 1]} /><meshBasicMaterial alphaMap={map} color={color} transparent opacity={opacity} depthWrite={false} blending={light ? THREE.AdditiveBlending : THREE.NormalBlending} /></instancedMesh>
}

/** A plain sky with a bright horizon, only for reflections: windows, solar panels and water have something to mirror. */
export const Sky = ({ k }: { k: number }) => (
  <Environment resolution={64} frames={1} environmentIntensity={k}>
    <color attach="background" args={['#1B2A38']} />
    <Lightformer form="rect" intensity={1.6} color="#BFD6EA" position={[0, 6, -10]} scale={[24, 5, 1]} />
    <Lightformer form="rect" intensity={0.9} color="#DCE8F2" position={[0, 12, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[16, 16, 1]} />
    <Lightformer form="rect" intensity={1.2} color="#FFE3BD" position={[-12, 3, 4]} rotation={[0, Math.PI / 2, 0]} scale={[14, 4, 1]} />
  </Environment>
)
