import { createContext } from 'react'
/** True when the server declares that its data is synthetic (demo and test servers); every "real" claim checks it. */
export const DemoData = createContext(false)
