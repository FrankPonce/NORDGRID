import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/schibsted-grotesk/400.css'
import '@fontsource/schibsted-grotesk/500.css'
import '@fontsource/schibsted-grotesk/700.css'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'
import './index.css'
import App from './App.tsx'
import SharedView from './shared/SharedView'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* #shared/<token>: a read-only shared scenario (no account, no household app behind it) */}
    {location.hash.startsWith('#shared/') ? <SharedView token={decodeURIComponent(location.hash.slice(8))} /> : <App />}
  </StrictMode>,
)
