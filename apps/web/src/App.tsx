import { Box, RotateCcw, Rows3 } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError, type OptimiseResult, type Profile, type SceneManifest } from './api'
import { PartsTray, Receipt, TimeControl, type Draft } from './components/Chrome'
import { Brief, Lab } from './components/Panels'
import InvestSheet from './invest/InvestSheet'
import TwoD from './components/TwoD'
import MarketView from './market/MarketView'
import TomorrowView from './tomorrow/TomorrowView'
import { helsinkiToday } from './format'
import type { AssetId } from './scene/HouseScene'

// start downloading the 3D chunk (and its models) at boot, in parallel with the first solve
const sceneChunk = import('./scene/HouseScene')
const HouseScene = lazy(() => sceneChunk)

const DEFAULT: Draft = { day: '', capacity: 10, power: 5, solar: 6, annual: 6000, heating: 'none', reserve: 1 }

function webglOk(): boolean {
  try {
    const c = document.createElement('canvas')
    return !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch { return false }
}

function toProfile(d: Draft): Partial<Profile> {
  return {
    consumption: { annual_kwh: d.annual, heating: d.heating, source: 'synthetic' },
    solar: { capacity_kwp: d.solar, tilt_deg: 35, azimuth_deg: 180 },
    battery: d.capacity > 0 ? {
      capacity_kwh: d.capacity, max_charge_kw: d.power, max_discharge_kw: d.power, reserve_kwh: Math.min(d.reserve, d.capacity),
      eta_charge: 0.95, eta_discharge: 0.95, wear_eur_per_kwh: 0.03, allow_grid_charging: true, allow_export_from_battery: false,
    } : null,
  }
}

function yesterday(): string {
  const t = new Date(`${helsinkiToday()}T12:00:00Z`)
  t.setUTCDate(t.getUTCDate() - 1)
  return t.toISOString().slice(0, 10)
}

export default function App() {
  const reducedMotion = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches, [])
  const [gl] = useState(webglOk)
  const [twoD, setTwoD] = useState(!gl)
  // ?day=YYYY-MM-DD opens a specific day (shareable, and used by the browser tests)
  const [draft, setDraft] = useState<Draft>(() => {
    const q = new URLSearchParams(location.search).get('day')
    return { ...DEFAULT, day: q && /^\d{4}-\d{2}-\d{2}$/.test(q) ? q : yesterday() }
  })
  const [applied, setApplied] = useState<Draft | null>(null)
  const [scene, setScene] = useState<SceneManifest | null>(null)
  const [run, setRun] = useState<OptimiseResult | null>(null)
  const [meta, setMeta] = useState<{ sources: { redistribution: string }[]; stale: boolean } | null>(null)
  const [index, setIndex] = useState(34)
  const [playing, setPlaying] = useState(false)
  const [selected, setSelected] = useState<AssetId | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const surfaceOf = () => (location.hash === '#market' ? 'market' : location.hash === '#tomorrow' ? 'tomorrow' : 'home')
  const [surface, setSurface] = useState<'home' | 'market' | 'tomorrow'>(surfaceOf)
  useEffect(() => {
    const onHash = () => setSurface(surfaceOf())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const [sheet, setSheet] = useState<'invest' | 'lab' | 'brief' | null>(null)
  const [resetKey, setResetKey] = useState(0)
  const [range, setRange] = useState({ min: '2023-01-01', max: helsinkiToday() })

  const stale = !applied || JSON.stringify(applied) !== JSON.stringify(draft)

  const accept = useCallback((r: { payload: OptimiseResult; sources: { redistribution: string }[]; freshness: Record<string, unknown> }, d: Draft) => {
    setRun(r.payload)
    if (r.payload.scene) setScene(r.payload.scene)
    setMeta({ sources: r.sources, stale: !!r.freshness?.stale })
    setApplied(d)
    setIndex((i) => Math.min(i, r.payload.intervals.length - 1))
  }, [])

  const simulate = useCallback(async () => {
    setBusy(true); setError(null); setPlaying(false)
    const d = draft
    try {
      let m = scene
      if (!m) { accept(await api.createScene(toProfile(d), d.day), d); return }
      // structured scene operations, exactly as an agent would issue them
      const p = toProfile(d)
      const prev = applied ? toProfile(applied) : null
      const ops: [string, object | null][] = []
      if (!prev || JSON.stringify(prev.consumption) !== JSON.stringify(p.consumption)) ops.push(['house', p.consumption!])
      if (!prev || JSON.stringify(prev.solar) !== JSON.stringify(p.solar)) ops.push(['solar', p.solar!])
      if (!prev || JSON.stringify(prev.battery) !== JSON.stringify(p.battery)) ops.push(['battery', p.battery ?? null])
      for (const [asset, params] of ops) m = (await api.configureAsset(m.scene_id, asset, params, m.revision)).payload.scene
      accept(await api.runScene(m.scene_id, d.day), d)
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError('UNAVAILABLE', String(e)))
    } finally { setBusy(false) }
  }, [draft, scene, applied, accept])

  const booted = useRef(false)
  useEffect(() => {
    if (booted.current) return // StrictMode mounts twice in development; solve once
    booted.current = true
    api.health().then((h) => {
      const f = h.price_freshness
      if (f?.first_interval_start_utc) setRange({ min: f.first_interval_start_utc.slice(0, 10), max: (f.last_interval_end_utc as string).slice(0, 10) })
    }).catch(() => {})
    simulate()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // play: advance one quarter-hour at a time
  useEffect(() => {
    if (!playing || !run) return
    const t = window.setInterval(() => setIndex((i) => (i + 1) % run.intervals.length), reducedMotion ? 900 : 240)
    return () => window.clearInterval(t)
  }, [playing, run, reducedMotion])

  // arrow keys scrub when focus is not in a form control
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!run || sheet || surface !== 'home') return
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return
      if (e.key === 'ArrowRight') setIndex((i) => (i + 1) % run.intervals.length)
      else if (e.key === 'ArrowLeft') setIndex((i) => (i - 1 + run.intervals.length) % run.intervals.length)
      else if (e.key === 'Escape') setSelected(null)
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [run, sheet, surface])

  const internalOnly = meta?.sources.some((s) => s.redistribution === 'internal_only')

  return (
    <div className={`app${twoD ? ' mode-2d' : ''}`}>
      {gl && run && (
        // kept mounted (hidden + paused) in 2D mode: unmounting WebGL + HTML labels mid-render throws
        <div className="stage" hidden={twoD || surface !== 'home'} aria-hidden={twoD || surface !== 'home'}>
          <Suspense fallback={<div className="stage-loading">Setting up the model…</div>}>
            <HouseScene intervals={run.intervals} index={index} onIndex={setIndex} profile={run.profile} selected={selected}
              onSelect={setSelected} reducedMotion={reducedMotion} resetKey={resetKey} paused={twoD || surface !== 'home'} tiltShift={!new URLSearchParams(location.search).has('notilt')} />
          </Suspense>
        </div>
      )}

      <header className="masthead">
        <span className="wordmark">NORDGRID</span>
        <nav aria-label="Surfaces">
          <a href="#market" aria-current={surface === 'market' ? 'page' : undefined} onClick={() => setSurface('market')}>Market</a>
          <a href="#tomorrow" aria-current={surface === 'tomorrow' ? 'page' : undefined} onClick={() => setSurface('tomorrow')}>Tomorrow</a>
          <a href="#home" aria-current={surface === 'home' ? 'page' : undefined} onClick={() => setSurface('home')}>Home</a>
          <a aria-disabled="true" title="Community scenes are planned">Community</a>
          <button className="linklike" onClick={() => setSheet('brief')}>Market brief</button>
          <button className="linklike" onClick={() => setSheet('lab')}>Forecast lab</button>
        </nav>
        <div className="modes" role="group" aria-label="What you are looking at">
          <span aria-disabled="true" title="No household telemetry is connected, so nothing here is a live measurement.">Live</span>
          <span aria-disabled="true" title="Price forecasts are being scored in the Forecast lab. Forecast-driven schedules unlock once they have a track record.">Forecast</span>
          <span className="on" aria-current="true">Simulation</span>
        </div>
      </header>

      {surface === 'home' && <div className="view-tools">
        {!twoD && <button className="tok" onClick={() => setResetKey((k) => k + 1)} aria-label="Reset the camera" title="Reset the camera"><RotateCcw size={15} /></button>}
        <button className="tok wide" onClick={() => setTwoD(!twoD)} disabled={!gl && twoD} aria-pressed={twoD}>
          {twoD ? <><Box size={15} /> Model</> : <><Rows3 size={15} /> Table</>}
        </button>
      </div>}

      {surface === 'market' && <MarketView reducedMotion={reducedMotion} />}
      {surface === 'tomorrow' && <TomorrowView reducedMotion={reducedMotion} />}

      {surface === 'home' && run && <Receipt run={run} index={index} stale={stale} onVerdict={() => setSheet('invest')} />}

      {surface === 'home' && <PartsTray draft={draft} setDraft={setDraft} stale={stale} busy={busy} onRun={simulate} minDay={range.min} maxDay={range.max} />}

      {surface === 'home' && run && <TimeControl run={run} index={index} onIndex={setIndex} playing={playing} onPlaying={setPlaying} />}

      {surface === 'home' && twoD && run && <TwoD run={run} index={index} onIndex={setIndex} />}

      {error && (
        <div className="alert" role="alert">
          <b>{error.message}</b>
          {error.nextStep && <p>{error.nextStep}</p>}
        </div>
      )}

      {surface === 'home' && !run && !error && <div className="boot">Solving the first schedule…</div>}

      <footer className="colophon">
        Prices: published FI day-ahead{internalOnly ? ', private-use licence' : ''}{meta?.stale ? ', latest day not yet archived' : ''}.{' '}
        Models: <a href="/models/CREDITS.md" target="_blank" rel="noreferrer">Polyfork, CC BY 4.0</a>.
      </footer>

      {sheet === 'invest' && <InvestSheet profile={toProfile(draft)} onClose={() => setSheet(null)} reducedMotion={reducedMotion} />}
      {sheet === 'lab' && <Lab onClose={() => setSheet(null)} />}
      {sheet === 'brief' && <Brief onClose={() => setSheet(null)} />}
    </div>
  )
}
