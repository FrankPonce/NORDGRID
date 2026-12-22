import { createContext } from 'react'

/** True while the scene has the window to itself (scene-only view, guided tour), so it need not leave room for panels. */
export const Alone = createContext(false)

/** True behind the slides: the models alone, without labels or lights of their own. */
export const Bare = createContext(false)
