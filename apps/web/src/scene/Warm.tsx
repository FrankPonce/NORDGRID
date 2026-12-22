// Preparing a scene's shaders takes a second or more, and three.js normally does it in the first frame, with the page frozen.
// This asks the browser to prepare them in the background instead; the scene starts drawing when they are done.
import { useGLTF } from '@react-three/drei'
import { useThree } from '@react-three/fiber'
import { useEffect } from 'react'
import * as THREE from 'three'

export function Warm({ files, inEffects, onReady }: { files: string[]; /** drawn through an effect composer, so not straight to the screen */ inEffects: boolean; onReady: () => void }) {
  useGLTF(files) // suspends until every model is there
  const { gl, scene, camera } = useThree()
  useEffect(() => {
    let done = false
    const go = () => { if (!done) { done = true; onReady() } }
    const target = inEffects ? new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType }) : null
    const start = window.setTimeout(() => { // after the models have been put into the scene
      const before = gl.getRenderTarget()
      gl.setRenderTarget(target) // a shader differs between screen and effects, so prepare the one that will be used
      const wait = gl.compileAsync(scene, camera)
      gl.setRenderTarget(before)
      wait.then(go, go)
    }, 0)
    const late = window.setTimeout(go, 6000) // never keep the scene back for good
    return () => { done = true; window.clearTimeout(start); window.clearTimeout(late); target?.dispose() }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}
