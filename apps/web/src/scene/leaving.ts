// The 3D code loads after the first page; until then leaving a scene has nothing to hand over.
import type { Place } from '../route'

export const leave: { now: (from: Place, to: Place) => void } = { now: () => {} }
