import { Maximize2, Minimize2 } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { api, type DataInfo } from './api'
import type { Draft } from './components/Chrome'
import DataNote from './components/DataNote'
import { Brief } from './components/Panels'
import { DemoData } from './demo'
import { ASIS, ExperimentProvider, useExperimentState } from './experiment'
import Explore from './explore/Explore'
import { helsinkiToday } from './format'
import { initialLang, Language, translator, type Lang } from './i18n'
import InvestSheet from './invest/InvestSheet'
import MarketView from './market/MarketView'
import { areaOf, go, usePlace, type Place } from './route'
import Household, { toProfile } from './simulate/Household'
import ScaleBar, { ExploreBar } from './simulate/ScaleBar'
import { Alone } from './scene/alone'
import Tour from './tour/Tour'
import TomorrowView from './tomorrow/TomorrowView'
import './pages/pages.css'

const LabPage = lazy(() => import('./pages/LabPage'))
const ComparePage = lazy(() => import('./pages/ComparePage'))
const EverydayPage = lazy(() => import('./pages/EverydayPage'))
const CommunityPage = lazy(() => import('./pages/CommunityPage'))

const DEFAULT: Draft = { capacity: 10, power: 5, solar: 6, annual: 6000, heating: 'none', reserve: 1 }

function webglOk(): boolean {
  try {
    const c = document.createElement('canvas')
    return !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch { return false }
}

const MODES = {
  published: ['Published', 'Prices the auction has set for today or tomorrow. Flows and generation follow as they are measured.'],
  replay: ['Replay', 'Historical replay: published prices and measured flows for a past day.'],
  simulation: ['Simulation', 'A model result: what would have happened with this battery or in this scenario.'],
  forecast: ['Forecast', 'A prediction for a day that has not happened yet, shown with the model’s track record.'],
  replayed: ['Forecast replay', 'What the model predicts for a past day from what was known at noon the day before. Computed now, not stored then.'],
  results: ['Results', 'Scores of past forecasts and experiments, on data the models had not seen.'],
} as const

/** The credit each price service asks for, with its link, and Fingrid's. An archive for private use says so instead. */
function Credits({ info }: { info: DataInfo | null }) {
  const shown = info?.sources.filter((s) => s.redistribution === 'display') ?? []
  const prices = shown.length ? <>Prices: {shown.map((s, i) => <span key={s.id}>{i > 0 && ', '}<a href={s.url ?? undefined} target="_blank" rel="noreferrer">{s.name}</a></span>)}</> : <>Prices: published day-ahead, private-use licence</>
  return <>{prices}. Grid data: <a href="https://data.fingrid.fi/en/" target="_blank" rel="noreferrer">Fingrid</a>, CC BY 4.0. Weather: <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a></>
}

/** Pages that exist in Finnish as well. The others say that they do not. */
const BILINGUAL: Place[] = ['explore', 'simulate/community', 'simulate/household/appliances']
/** Places whose 3D scene can have the window to itself. */
const SCENIC: Place[] = ['explore/day', 'simulate/market', 'simulate/community', 'simulate/household']
const NAV = [['explore', 'Explore'], ['simulate/market', 'Simulate'], ['research', 'Research']] as const

export default function App() {
  const reducedMotion = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches, [])
  const [gl] = useState(webglOk)
  const place = usePlace()
  const x = useExperimentState()
  const [draft, setDraft] = useState<Draft>(DEFAULT) // the house: the same one in the market's figures, the village and the household
  const [demo, setDemo] = useState(false)
  const [info, setInfo] = useState<DataInfo | null>(null)
  const [range, setRange] = useState({ min: '2023-01-01', max: helsinkiToday() })
  const [pastForecast, setPastForecast] = useState(false)
  const [brief, setBrief] = useState(() => new URLSearchParams(location.search).get('sheet') === 'brief')

  const [stop, setStop] = useState<number | null>(() => (new URLSearchParams(location.search).has('tour') ? 0 : null)) // where the guided tour is; null = no tour
  const [alone, setAlone] = useState(false) // the scene without its panels
  const touring = stop != null, scenic = gl && SCENIC.includes(place), quiet = touring || (alone && scenic)
  const endTour = useCallback(() => setStop(null), [])
  useEffect(() => { // "?tour" starts it; it is not part of the address of what is on screen
    const q = new URLSearchParams(location.search)
    if (q.has('tour')) { q.delete('tour'); history.replaceState(null, '', `${location.pathname}${q.size ? `?${q}` : ''}${location.hash}`) }
  }, [])
  useEffect(() => {
    if (!alone || touring) return
    if (!scenic) { setAlone(false); return }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setAlone(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [alone, scenic, touring])

  const [lang, setLang] = useState<Lang>(initialLang)
  const { t } = translator(lang)
  const inFinnish = BILINGUAL.includes(place)
  useEffect(() => {
    document.documentElement.lang = inFinnish ? lang : 'en'
    try { localStorage.setItem('lang', lang) } catch { /* storage blocked */ }
  }, [lang, inFinnish])
  useEffect(() => {
    api.health().then((h) => {
      setDemo(!!h.synthetic_prices)
      setInfo(h.data)
      const f = h.price_freshness
      if (f?.first_interval_start_utc) setRange({ min: f.first_interval_start_utc.slice(0, 10), max: (f.last_interval_end_utc ?? f.first_interval_start_utc).slice(0, 10) })
    }).catch(() => {})
  }, [])

  useEffect(() => { // the neighbouring scales load while this one is being read, so that moving on does not wait
    if (areaOf(place) !== 'simulate' || !gl) return
    const id = window.setTimeout(() => { void import('./scene/VillageScene'); void import('./scene/HouseScene') }, 2500)
    return () => window.clearTimeout(id)
  }, [place, gl])

  const area = areaOf(place), house = place === 'simulate/household' || place === 'simulate/household/investment'
  const profile = useMemo(() => toProfile(draft), [draft])
  const reset = () => x.setScenario(ASIS)
  const mode: keyof typeof MODES | null = place === 'explore' ? null : place === 'explore/forecast' ? (pastForecast ? 'replayed' : 'forecast')
    : area === 'research' ? 'results' : place === 'explore/day' && (x.day ?? '') >= helsinkiToday() ? 'published' : place === 'explore/day' || (place === 'simulate/market' && !x.changed) ? 'replay' : 'simulation'
  const bar = area === 'simulate' || place === 'explore/day' || place === 'explore/forecast'

  // one status, not a switch: what kind of numbers these are. The opening page mixes kinds, so there each figure says it.
  const status = (
    <div className="modes">
      {info && area !== 'research' && <DataNote info={info} />}
      {mode && <span className="on" title={MODES[mode][1]}>{t(MODES[mode][0])}</span>}
    </div>
  )

  return (
    <DemoData value={demo}>
    <Language value={lang}>
    <ExperimentProvider value={x}>
    <Alone value={quiet}>
    <div className={`app${quiet ? ` is-quiet${touring ? ' is-tour' : ''}` : bar ? ` has-bar in-${area}` : ''}`}>
      <header className="masthead" lang={lang}>
        <a className="wordmark" href="#explore">NORDGRID</a>
        <nav aria-label={t('Main')}>
          {NAV.map(([to, label]) => <a key={to} href={`#${to}`} aria-current={area === areaOf(to) ? (place === to ? 'page' : 'true') : undefined}>{t(label)}</a>)}
        </nav>
        <span className="lang" role="group" aria-label={t('Language')}>
          {(['en', 'fi'] as const).map((l) => <button key={l} lang={l} aria-pressed={lang === l} aria-label={l === 'en' ? 'EN, English' : 'FI, suomi'} onClick={() => setLang(l)}>{l.toUpperCase()}</button>)}
        </span>
        {status}
        {scenic && !touring && <button className="tok quiet-key" aria-pressed={alone} onClick={() => setAlone(!alone)} title={t(alone ? 'Show the panels' : 'Only the scene')} aria-label={t(alone ? 'Show the panels' : 'Only the scene')}>{alone ? <Minimize2 size={15} /> : <Maximize2 size={15} />}</button>}
      </header>
      {bar && (area === 'simulate' ? <ScaleBar place={place} onReset={reset} /> : <ExploreBar place={place} />)}
      <div className="mode-strip" lang={lang}>{status}</div>
      {lang === 'fi' && !inFinnish && <p className="only-en" lang="fi">{t('This page is only in English for now.')}</p>}

      {/* a page that exists only in English is English throughout, controls included */}
      <Language value={inFinnish ? lang : 'en'}>
      <Household active={house} gl={gl} draft={draft} setDraft={setDraft} reducedMotion={reducedMotion} range={range} onReset={reset} onVerdict={() => go('simulate/household/investment')} />

      {place === 'explore' && <Explore gl={gl} demo={demo} info={info} reducedMotion={reducedMotion} profile={profile} onBrief={() => setBrief(true)} onTour={() => setStop(0)} />}
      {(place === 'explore/day' || place === 'simulate/market') && <MarketView key={place} reducedMotion={reducedMotion} profile={profile} observe={place === 'explore/day'} fly={stop} onBrief={() => setBrief(true)} />}
      {place === 'explore/forecast' && <TomorrowView reducedMotion={reducedMotion} onPast={setPastForecast} />}
      <Suspense fallback={<div className="boot">…</div>}>
        {place === 'simulate/market/compare' && <ComparePage profile={profile} />}
        {place === 'simulate/community' && <CommunityPage house={draft} setHouse={setDraft} onReset={reset} />}
        {place === 'simulate/household/appliances' && <EverydayPage onReset={reset} />}
        {place === 'research' && <LabPage />}
      </Suspense>

      {(house || place === 'simulate/market' || place === 'explore/day' || place === 'explore/forecast') && <footer className="colophon">
        {demo ? 'Synthetic demo data: no prices, flows or forecasts here are market data' : <Credits info={info} />}.{' '}
        3D models: <a href="/models/CREDITS.md" target="_blank" rel="noreferrer">NORDGRID, made in Blender</a>. Terrain: NOAA ETOPO 2022.{(place === 'simulate/market' || place === 'explore/day') && ' Town lights and floodlights: an illustration, not data.'}
      </footer>}

      {place === 'simulate/household/investment' && <InvestSheet profile={profile} scenario={x.changed} onClose={() => go('simulate/household')} reducedMotion={reducedMotion} />}
      {touring && <Language value={lang}><Tour stop={stop} setStop={setStop} demo={demo} profile={profile} place={place} reducedMotion={reducedMotion} onEnd={endTour} /></Language>}
      {brief && <Brief onClose={() => setBrief(false)} />}
      </Language>
    </div>
    </Alone>
    </ExperimentProvider>
    </Language>
    </DemoData>
  )
}
