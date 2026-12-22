// drei's <Html> makes a new React root whenever its container changes, and the container changes once when the canvas
// connects its events and again when it is taken down. The old root then clears nodes the new one already replaced:
// the first label vanished and leaving a 3D view threw. Naming one container for good avoids both.
import { Html as DreiHtml } from '@react-three/drei'
import { useThree } from '@react-three/fiber'
import { Bare } from './alone'
import { useContext, useState, type ComponentProps, type RefObject } from 'react'

export function Html(props: ComponentProps<typeof DreiHtml>) {
  const canvas = useThree((s) => s.gl.domElement)
  const [portal] = useState(() => ({ current: canvas.parentElement }) as RefObject<HTMLElement>)
  return useContext(Bare) ? null : <DreiHtml portal={portal} {...props} />
}
