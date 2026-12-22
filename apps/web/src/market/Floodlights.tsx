// Floodlights at the foot of the power stations: small warm lamps that wash up the walls and spill onto the ground. An
// illustration, like the town lights: they are the same at any output and say nothing about it. Drawn in the materials'
// own shader instead of as real lights, which would cost every surface in the scene.
import { useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { nightAt } from './Lights'

export type Lamp = [x: number, y: number, z: number, reach: number] // in the model's own units
const MAX = 10
const GLOW = 'vec3(1.0, 0.55, 0.2)' // linear light; on screen the yellow of the village windows
const ring = (reach: number, y: number, at: [number, number][]) => at.map(([x, z]): Lamp => [x, y, z, reach])
/** Where the lamps stand, by model file (tools/blender/build_models.py; its y is −z here). */
const LAMPS: Record<string, Lamp[]> = {
  nuclear: ring(0.62, 0.14, [[-2.75, 0.5], [-2.8, -0.9], [-2.15, 1.15], [-1.0, 1.15], [-0.2, 0.5], [0.6, 0.5], [1.7, 1.15], [1.8, 0.35], [2.95, 0.15]]),
  chp: ring(0.5, 0.12, [[-1.65, 1.0], [-0.55, 0.98], [0.2, 0.9], [0.85, 0.9], [1.5, 0.9], [1.75, -0.2], [-1.68, -0.2]]),
  dam: [...ring(0.85, 0.12, [[-1.05, 0.35], [-0.45, 0.75], [0.45, 0.75], [1.05, 0.35]]), ...ring(0.4, 1.72, [[-1.35, -0.04], [-0.7, -0.37], [0.7, -0.37], [1.35, -0.04]])],
  turbine: ring(0.75, 0.05, [[-0.32, 0.26], [0.32, 0.26]]),
}
/** Lamps for a model that has no list of its own: at the corners and along the front of its base. */
function around(model: THREE.Object3D): Lamp[] {
  const b = new THREE.Box3().setFromObject(model), s = b.getSize(new THREE.Vector3())
  const x0 = b.min.x - 0.06 * s.x, x1 = b.max.x + 0.06 * s.x, z1 = b.max.z + 0.08 * s.z
  return ring(0.22 * Math.max(s.x, s.z), b.min.y + 0.05 * s.y, [[x0, z1], [(x0 + x1) / 2, z1], [x1, z1], [x0, b.min.z], [x1, b.min.z]])
}

/** Give a model's materials (its own copies) the wash. Call before the model is scaled or placed. */
export function flood(model: THREE.Object3D, url: string): { lamps: Lamp[]; night: { value: number } } {
  model.updateMatrixWorld(true)
  const lamps = LAMPS[url.replace(/^.*\/|\.glb$/g, '')] ?? around(model), night = { value: 1 }
  const uLamp = { value: Array.from({ length: MAX }, (_, i) => new THREE.Vector4(...(lamps[i] ?? [0, 0, 0, 0]))) }
  model.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh) return
    const mat = mesh.material as THREE.MeshStandardMaterial, uRoot = { value: mesh.matrixWorld.clone() }
    const kept = mat.name === 'Twin_Hill' || url.includes('turbine') ? '1.0' : '0.55' // what the lamps miss is left to the night, except thin masts and the hills
    mat.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { uLamp, uRoot, uFlood: night })
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nuniform mat4 uRoot; varying vec3 vFloodP; varying vec3 vFloodN;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvFloodP = (uRoot * vec4(position, 1.0)).xyz; vFloodN = mat3(uRoot) * normal;')
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nuniform vec4 uLamp[${MAX}]; uniform float uFlood; varying vec3 vFloodP; varying vec3 vFloodN;`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
          float wash = 0.0;
          for (int i = 0; i < ${MAX}; i++) if (uLamp[i].w > 0.0) {
            vec3 l = uLamp[i].xyz - vFloodP; float d = length(l) / uLamp[i].w;
            wash += clamp(dot(normalize(vFloodN), l / max(length(l), 1e-4)) * 0.75 + 0.25, 0.0, 1.0) * exp(-d * d * 0.7);
          }
          totalEmissiveRadiance += (diffuseColor.rgb + 0.1) * ${GLOW} * min(wash, 1.6) * uFlood;
          diffuseColor.rgb *= ${kept};`)
    }
    mat.customProgramCacheKey = () => `flood${kept}`
  })
  return { lamps, night }
}

const VERT = /* glsl */ `
attribute float aReach; uniform float uScale;
void main() {
  vec4 p = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * p;
  gl_PointSize = max(aReach * length(modelViewMatrix[0].xyz) * uScale / -p.z, 3.0);
}`
const FRAG = /* glsl */ `
uniform float uNight;
void main() {
  float d = length(gl_PointCoord - 0.5) * 2.0;
  float a = exp(-d * d * 3.2) - 0.041;
  if (a <= 0.0) discard;
  gl_FragColor = vec4(mix(vec3(1.0, 0.63, 0.26), vec3(1.0, 0.85, 0.5), a) * a * 0.75 * uNight, 1.0);
}`
const POOL_VERT = /* glsl */ `
varying vec2 vAt;
void main() { vAt = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`
const POOL_FRAG = /* glsl */ `
uniform float uNight; varying vec2 vAt;
void main() {
  float d = length(vAt);
  if (d > 1.0) discard;
  gl_FragColor = vec4(${GLOW} * (exp(-d * d * 3.5) - 0.03) * 0.16 * uNight, 1.0);
}`
/** Light on the ground: a flat disc under each lamp that stands there. */
function pools(lamps: Lamp[]) {
  const pos: number[] = [], uv: number[] = [], idx: number[] = []
  for (const [x, y, z, reach] of lamps) if (y < 1) {
    const n = pos.length / 3, r = reach * 1.7
    for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { pos.push(x + a * r, 0, z + b * r); uv.push(a, b) }
    idx.push(n, n + 2, n + 1, n, n + 3, n + 2)
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)).setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)).setIndex(idx)
  return g
}

const START = { uScale: { value: 1 }, uNight: { value: 1 } }

/** The lamps themselves, and the wash's strength: always there, and stronger after dark. */
export function Lamps({ lamps, night, utc }: { lamps: Lamp[]; night?: { value: number }; utc?: string }) {
  const geometry = useMemo(() => new THREE.BufferGeometry()
    .setAttribute('position', new THREE.Float32BufferAttribute(lamps.flatMap((l) => l.slice(0, 3)), 3))
    .setAttribute('aReach', new THREE.Float32BufferAttribute(lamps.map((l) => l[3] * 0.62), 1)), [lamps])
  const ground = useMemo(() => pools(lamps), [lamps])
  useEffect(() => () => { geometry.dispose(); ground.dispose() }, [geometry, ground])
  const { size, viewport, camera } = useThree()
  const mat = useRef<THREE.ShaderMaterial>(null), pool = useRef<THREE.ShaderMaterial>(null)
  useEffect(() => {
    if (night) night.value = 1.5 * nightAt(utc)
    if (pool.current) pool.current.uniforms.uNight.value = nightAt(utc)
    const u = mat.current?.uniforms
    if (!u) return
    u.uScale.value = (size.height * viewport.dpr) / (2 * Math.tan((camera as THREE.PerspectiveCamera).fov * Math.PI / 360))
    u.uNight.value = nightAt(utc)
  }, [night, utc, size, viewport.dpr, camera])
  return (
    <>
      {/* drawn right after the land (−2) and before everything that stands on it, so slopes never cut into the light */}
      <mesh geometry={ground} renderOrder={-1} raycast={() => null}>
        <shaderMaterial ref={pool} vertexShader={POOL_VERT} fragmentShader={POOL_FRAG} uniforms={START} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} depthTest={false} depthWrite={false} />
      </mesh>
    <points geometry={geometry} raycast={() => null}>
      <shaderMaterial ref={mat} vertexShader={VERT} fragmentShader={FRAG} uniforms={START} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
    </points>
    </>
  )
}
