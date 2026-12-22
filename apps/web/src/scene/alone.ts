import { createContext } from 'react'

/** True while the scene has the window to itself (scene-only view, guided tour), so it need not leave room for panels. */
export const Alone = createContext(false)
