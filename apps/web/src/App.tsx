import { Box, RotateCcw, Rows3 } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError, type OptimiseResult, type Profile, type SceneManifest } from './api'
import { PartsTray, Receipt, TimeControl, type Draft } from './components/Chrome'
import { Brief } from './components/Panels'
import InvestSheet from './invest/InvestSheet'
import TwoD from './components/TwoD'
import MarketView from './market/MarketView'
import TomorrowView from './tomorrow/TomorrowView'
import { homeInsight, Insight } from './insight'
import { helsinkiToday } from './format'
import { DemoData } from './demo'
import { startDay } from './start'
import Overview from './overview/Overview'
import { initialLang, Language, translator, type Lang } from './i18n'
import './pages/pages.css'
import type { AssetId } from './scene/HouseScene'

// start downloading the 3D chunk (and its models) at boot, in parallel with the first solve
const sceneChunk = import('./scene/HouseScene')
const HouseScene = lazy(() => sceneChunk)
const LabPage = lazy(() => import('./pages/LabPage'))
const ComparePage = lazy(() => import('./pages/ComparePage'))
const EverydayPage = lazy(() => import('./pages/EverydayPage'))
const CommunityPage = lazy(() => import('./pages/CommunityPage'))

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

const MODES = {
  replay: ['Replay', 'Historical replay: published prices and measured flows for a past day.'],
  simulation: ['Simulation', 'A model result: what would have happened with this battery or in this scenario.'],
  forecast: ['Forecast', 'A prediction for a day that has not happened yet, shown with the model’s track record.'],
  replayed: ['Forecast replay', 'What the model predicts for a past day from what was known at noon the day before. Computed now, not stored then.'],
  results: ['Results', 'Scores of past forecasts and experiments, on data the models had not seen.'],
} as const

const SURFACES = ['overview', 'market', 'compare', 'home', 'everyday', 'community', 'tomorrow', 'lab'] as const
type Surface = (typeof SURFACES)[number]
/** Pages that exist in Finnish as well. The others say that they do not. */
const BILINGUAL: Surface[] = ['overview', 'everyday', 'community']
const NAV: [Surface, string][] = [['overview', 'Overview'], ['market', 'Market'], ['home', 'Household'], ['everyday', 'Everyday'], ['community', 'Community'], ['tomorrow', 'Forecast']]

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
  // no hash: the overview, unless the link asks for a specific day or sheet of the household
  const surfaceOf = (): Surface => {
    const h = location.hash.slice(1)
    if ((SURFACES as readonly string[]).includes(h)) return h as Surface
    const q = new URLSearchParams(location.search)
    if (q.get('sheet') === 'lab') return 'lab' // the lab used to be a sheet: old links still work
    return q.has('day') || q.has('sheet') ? 'home' : 'overview'
  }
  const [surface, setSurface] = useState<Surface>(surfaceOf)
  const [demo, setDemo] = useState(false)
  const [pastForecast, setPastForecast] = useState(false)
  const [scenario, setScenario] = useState(false) // the market is showing a model scenario, not the measured day
  useEffect(() => {
    const onHash = () => setSurface(surfaceOf())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const [lang, setLang] = useState<Lang>(initialLang)
  const { t } = translator(lang)
  useEffect(() => {
    document.documentElement.lang = BILINGUAL.includes(surface) ? lang : 'en'
    try { localStorage.setItem('lang', lang) } catch { /* storage blocked */ }
  }, [lang, surface])
  // ?sheet=invest|brief opens a sheet directly (shareable deep link)
  const [sheet, setSheet] = useState<'invest' | 'brief' | null>(() => {
    const q = new URLSearchParams(location.search).get('sheet')
    return q === 'invest' || q === 'brief' ? q : null
  })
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

  const simulate = useCallback(async (at?: Draft) => {
    setBusy(true); setError(null); setPlaying(false)
    const d = at ?? draft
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
      try {
        for (const [asset, params] of ops) m = (await api.configureAsset(m.scene_id, asset, params, m.revision)).payload.scene
        accept(await api.runScene(m.scene_id, d.day), d)
      } catch (e) {
        // the server no longer has this scene (restarted, or another demo instance answered): build it again
        if (!(e instanceof ApiError) || e.code !== 'NOT_FOUND') throw e
        accept(await api.createScene(toProfile(d), d.day), d)
      }
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError('UNAVAILABLE', String(e)))
    } finally { setBusy(false) }
  }, [draft, scene, applied, accept])

  const booted = useRef(false)
  useEffect(() => {
    if (booted.current) return // StrictMode mounts twice in development; solve once
    booted.current = true
    const asked = new URLSearchParams(location.search).has('day')
    api.health().then((h) => {
      setDemo(!!h.synthetic_prices)
      const f = h.price_freshness
      if (!f?.first_interval_start_utc) return draft
      setRange({ min: f.first_interval_start_utc.slice(0, 10), max: (f.last_interval_end_utc as string).slice(0, 10) })
      // the archive can lag: open on the last complete day instead of on an error
      return asked ? draft : startDay().then((day) => { const d = { ...draft, day }; setDraft(d); return d })
    }).catch(() => draft).then((d) => simulate(d))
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

  // a phone's navigation scrolls sideways: keep the current page's tab in view
  useEffect(() => { document.querySelector('.masthead nav [aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' }) }, [surface])
  const mode: keyof typeof MODES = surface === 'tomorrow' ? (pastForecast ? 'replayed' : 'forecast') : surface === 'lab' ? 'results' : ['home', 'compare', 'everyday', 'community'].includes(surface) || (surface === 'market' && scenario) ? 'simulation' : 'replay'
  const internalOnly = meta?.sources.some((s) => s.redistribution === 'internal_only')

  // one status, not a switch: what kind of numbers these are. Phones show it on its own line under the navigation.
  const status = (
    <p className="modes">
      {demo && surface !== 'lab' && <span className="demo" title="This server runs on made-up data. Nothing shown is a real price, flow or result.">{t('Demo data')}</span>}
      <span className="on" title={MODES[mode][1]}>{t(MODES[mode][0])}</span>
      <span className="off" title="No live measurements are connected.">{t('Not live')}</span>
    </p>
  )

  return (
    <DemoData value={demo}>
    <Language value={lang}>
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
          {NAV.map(([id, label]) => <a key={id} href={`#${id}`} aria-current={surface === id || (id === 'market' && surface === 'compare') ? 'page' : undefined} onClick={() => setSurface(id)}>{t(label)}</a>)}
          <button className="linklike" onClick={() => setSheet('invest')}>{t('Investment')}</button>
          <a href="#lab" aria-current={surface === 'lab' ? 'page' : undefined} onClick={() => setSurface('lab')}>{t('Research lab')}</a>
        </nav>
        <span className="lang" role="group" aria-label={t('Language')}>
          {(['en', 'fi'] as const).map((l) => <button key={l} lang={l} aria-pressed={lang === l} aria-label={l === 'en' ? 'EN, English' : 'FI, suomi'} onClick={() => setLang(l)}>{l.toUpperCase()}</button>)}
        </span>
        {status}
      </header>
      <div className="mode-strip">{status}</div>
      {lang === 'fi' && !BILINGUAL.includes(surface) && <p className="only-en" lang="fi">{t('This page is only in English for now.')}</p>}

      {surface === 'home' && <div className="view-tools home-tools">
        {!twoD && <button className="tok" onClick={() => setResetKey((k) => k + 1)} aria-label="Reset the camera" title="Reset the camera"><RotateCcw size={15} /></button>}
        <button className="tok wide" onClick={() => setTwoD(!twoD)} disabled={!gl && twoD} aria-pressed={twoD}>
          {twoD ? <><Box size={15} /> Model</> : <><Rows3 size={15} /> Table</>}
        </button>
      </div>}

      {surface === 'overview' && <Overview gl={gl} run={run} demo={demo} reducedMotion={reducedMotion} onSheet={setSheet} />}
      {surface === 'market' && <MarketView reducedMotion={reducedMotion} profile={toProfile(draft)} onScenario={setScenario} onBrief={() => setSheet('brief')} />}
      <Suspense fallback={<div className="boot">…</div>}>
        {surface === 'compare' && <ComparePage profile={toProfile(draft)} />}
        {surface === 'everyday' && <EverydayPage />}
        {surface === 'community' && <CommunityPage />}
        {surface === 'lab' && <LabPage />}
      </Suspense>
      {surface === 'tomorrow' && <TomorrowView reducedMotion={reducedMotion} onPast={setPastForecast} />}

      {surface === 'home' && <Insight question="How can I cut my electricity bill?" insight={homeInsight(run)} />}
      {surface === 'home' && run && <Receipt run={run} index={index} stale={stale} onVerdict={() => setSheet('invest')} />}

      {surface === 'home' && <PartsTray draft={draft} setDraft={setDraft} stale={stale} busy={busy} onRun={() => void simulate()} minDay={range.min} maxDay={range.max} />}

      {surface === 'home' && run && <TimeControl run={run} index={index} onIndex={setIndex} playing={playing} onPlaying={setPlaying} />}

      {surface === 'home' && twoD && run && <TwoD run={run} index={index} onIndex={setIndex} />}

      {error && (
        <div className="alert" role="alert">
          <b>{error.message}</b>
          {error.nextStep && <p>{error.nextStep}</p>}
        </div>
      )}

      {(surface === 'home') && !run && !error && <div className="boot">Solving the first schedule…</div>}

      {['home', 'market', 'tomorrow'].includes(surface) && <footer className="colophon">
        {demo ? 'Synthetic demo data: no prices, flows or forecasts here are market data' : <>Prices: published FI day-ahead{internalOnly ? ', private-use licence' : ''}{meta?.stale ? ', latest day not yet archived' : ''}</>}.{' '}
        3D models: <a href="/models/CREDITS.md" target="_blank" rel="noreferrer">NORDGRID, made in Blender</a>. Terrain: NOAA ETOPO 2022.
      </footer>}

      {sheet === 'invest' && <InvestSheet profile={toProfile(draft)} onClose={() => setSheet(null)} reducedMotion={reducedMotion} />}
      {sheet === 'brief' && <Brief onClose={() => setSheet(null)} />}
    </div>
    </Language>
    </DemoData>
  )
}
