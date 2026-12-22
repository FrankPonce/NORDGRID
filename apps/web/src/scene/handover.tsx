// Moving between scales without a cut. The village stands on the map, and the house stands in the village, so the picture on
// screen can zoom into (or out of) that very spot while the next scene arrives there at the same size, and the two dissolve.
// The old scene is held as a still picture: it can be taken down at once, and only one 3D scene runs during the move.
import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import type { Place, Scale } from '../route'
import { leave } from './leaving'

/** What a scene shares with its neighbours in scale: a point and a radius, in scene units. */
export type Shared = Partial<Record<Scale, { at: [number, number, number]; r: number }>>
type Spot = { x: number; y: number; size: number } // on screen, in CSS pixels
type Live = { canvas: HTMLCanvasElement; draw: () => void; spot: (other: Scale) => Spot | null }
type Move = { from: Scale; to: Scale; layer: HTMLElement; picture: HTMLElement; spot: Spot; box: DOMRect; frames: number; timer: number; /** where the new scene's top was when the move began */ top?: number; stop?: () => void }

const live = new Map<Scale, Live>()
let move: Move | null = null
const SCENE: Partial<Record<Place, Scale>> = { 'simulate/market': 'market', 'simulate/community': 'community', 'simulate/household': 'household' }
const DRIFT = 2600, TRAVEL = 1100, PATIENCE = 6000 // ms: easing in while the next scene loads, the move itself, and when to give up

let software: boolean | undefined
/** True when the browser draws WebGL on the processor: two or three frames a second, and the page freezes meanwhile. */
export function drawnInSoftware() {
  if (software !== undefined) return software
  const gl = document.createElement('canvas').getContext('webgl2'), info = gl?.getExtension('WEBGL_debug_renderer_info')
  const name = gl && info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : ''
  gl?.getExtension('WEBGL_lose_context')?.loseContext()
  return (software = /swiftshader|llvmpipe|softpipe|basic render/i.test(name))
}

function end() {
  if (!move) return
  window.clearTimeout(move.timer)
  move.stop?.()
  move.layer.remove()
  move = null
}

const stageBox = () => document.querySelector('.stage:not([hidden])')?.getBoundingClientRect()

/** Called just before the page changes, while the old scene is still there. */
leave.now = (before: Place, after: Place) => {
  end()
  const from = SCENE[before], to = SCENE[after], old = from && live.get(from)
  if (!from || !to || from === to || !old || matchMedia('(prefers-reduced-motion: reduce)').matches || drawnInSoftware()) return
  const box = old.canvas.getBoundingClientRect(), spot = old.spot(to)
  if (!spot || box.width < 10 || box.bottom < 0 || box.top > innerHeight) return // a table or flat map is showing, or the scene is scrolled away
  const picture = document.createElement('canvas')
  picture.width = old.canvas.width; picture.height = old.canvas.height
  old.draw() // a WebGL canvas can only be copied in the same task as it was drawn
  picture.getContext('2d')?.drawImage(old.canvas, 0, 0)
  const layer = document.createElement('div')
  layer.className = 'handover'; layer.ariaHidden = 'true'
  Object.assign(layer.style, { left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`, height: `${box.height}px` })
  Object.assign(picture.style, { height: `${box.height}px` })
  layer.append(picture)
  document.querySelector('.app')?.append(layer)
  const inward = ORDER[to] > ORDER[from]
  layer.style.zIndex = inward ? '-1' : '1' // the smaller picture is always the one in front
  picture.animate([{ transform: 'none' }, { transform: about(spot, box, inward ? 1.35 : 0.96, spot), '--edge': inward ? '145%' : edge(0) }], { duration: DRIFT, easing: 'cubic-bezier(0.2, 0.7, 0.3, 1)', fill: 'forwards' })
  const base = box.top
  requestAnimationFrame(function follow() { // on a phone the new page's text pushes its scene down, also while the move runs
    if (!move || move.layer !== layer) return
    const now = stageBox()
    if (now) { layer.style.translate = `0px ${now.top - (move.top ?? base)}px`; if (!move.stop) layer.style.height = `${now.height}px` }
    requestAnimationFrame(follow)
  })
  move = { from, to, layer, picture, spot, box, frames: 0, timer: window.setTimeout(giveUp, PATIENCE) }
}
const ORDER: Record<Scale, number> = { market: 1, community: 2, household: 3 }

/** A picture smaller than the screen would show its straight edges, so they melt away while it is small. */
const edge = (k: number) => `${(45 + 100 * ramp(k, 0.8, 1)).toFixed(1)}%`
const ramp = (x: number, a: number, b: number) => Math.min(1, Math.max(0, (x - a) / (b - a)))

/** The transform that puts the point `p` of an element lying at `box` on the screen point `to`, at `k` times its size. */
const about = (p: { x: number; y: number }, box: DOMRect, k: number, to: { x: number; y: number }) =>
  `translate(${(to.x - box.left - k * (p.x - box.left)).toFixed(2)}px, ${(to.y - box.top - k * (p.y - box.top)).toFixed(2)}px) scale(${k.toFixed(5)})`

function giveUp() { // the next scene never came (a table is showing, or it is slow): just fade
  const m = move
  if (!m) return
  const a = m.layer.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 260, fill: 'forwards' })
  a.onfinish = () => { if (move === m) end() }
}

/** Called by the new scene once it has drawn itself. */
function arrive(id: Scale) {
  const m = move, next = live.get(id)
  if (!m || m.to !== id || m.stop || !next) return
  window.clearTimeout(m.timer)
  const inner = next.canvas.parentElement!, box = next.canvas.getBoundingClientRect(), spot = next.spot(m.from)
  if (!spot || box.width < 10) { giveUp(); return }
  const slid = stageBox()!.top - m.box.top // what the still has followed so far
  m.box = new DOMRect(m.box.x, m.box.y + slid, m.box.width, m.box.height); m.spot = { ...m.spot, y: m.spot.y + slid }; m.top = stageBox()!.top
  const k0 = new DOMMatrix(getComputedStyle(m.picture).transform).a || 1, S = spot.size / m.spot.size
  const old: Keyframe[] = [], fresh: Keyframe[] = [], N = 36
  for (let i = 0; i <= N; i++) {
    const u = i / N, e = u < 0.5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2
    const k = k0 * (S / k0) ** e, w = S === k0 ? e : (k - k0) / (S - k0) // even steps in size look like even speed
    const at = { x: m.spot.x + (spot.x - m.spot.x) * w, y: m.spot.y + (spot.y - m.spot.y) * w }
    old.push({ transform: about(m.spot, m.box, k, at), opacity: S > 1 ? 1 : 1 - ramp(e, 0.4, 0.85), '--edge': edge(S > 1 ? 1 : 0) })
    fresh.push({ transform: about(spot, box, k / S, at), opacity: S > 1 ? ramp(e, 0.12, 0.55) : 1, '--edge': edge(k / S) })
  }
  const stage = inner.closest<HTMLElement>('.stage')
  Object.assign(m.layer.style, { left: '0', top: '0', width: '100vw', height: '100vh', clipPath: `inset(${Math.max(0, box.top)}px ${Math.max(0, innerWidth - box.right)}px ${Math.max(0, innerHeight - box.bottom)}px ${Math.max(0, box.left)}px)` })
  Object.assign(m.picture.style, { left: `${m.box.left}px`, top: `${m.box.top}px`, width: `${m.box.width}px`, height: `${m.box.height}px` })
  stage?.setAttribute('data-arriving', '')
  const a = m.picture.animate(old, { duration: TRAVEL, fill: 'forwards' }), b = inner.animate(fresh, { duration: TRAVEL })
  inner.style.transformOrigin = '0 0'
  m.stop = () => { a.cancel(); b.cancel(); inner.style.transformOrigin = ''; stage?.removeAttribute('data-arriving') }
  b.onfinish = () => { if (move === m) end() }
}

/** Place inside a scene, within the Suspense boundary of its models, so that it first runs when they are there. */
export function Handover({ id, shared }: { id: Scale; shared: Shared }) {
  const three = useThree()
  const { gl, camera, size, advance } = three
  const v = useMemo(() => new THREE.Vector3(), [])
  useEffect(() => {
    const me: Live = {
      canvas: gl.domElement,
      draw: () => advance(performance.now(), true),
      spot: (other) => {
        const s = shared[other]
        if (!s) return null
        camera.updateMatrixWorld()
        const box = gl.domElement.getBoundingClientRect()
        const px = (p: THREE.Vector3) => { p.project(camera); return { x: box.left + ((p.x + 1) / 2) * box.width, y: box.top + ((1 - p.y) / 2) * box.height } }
        const c = px(v.set(...s.at))
        const e = px(v.setFromMatrixColumn(camera.matrixWorld, 0).multiplyScalar(s.r).add(new THREE.Vector3(...s.at)))
        return { ...c, size: Math.hypot(e.x - c.x, e.y - c.y) }
      },
    }
    live.set(id, me)
    return () => { if (live.get(id) === me) live.delete(id) }
  }, [id, shared, gl, camera, size, advance, v])
  useFrame(() => {
    if (move?.to === id && !move.stop && ++move.frames === 3) arrive(id)
  })
  return null
}
