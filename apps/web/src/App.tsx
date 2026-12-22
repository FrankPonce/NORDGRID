import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { api } from './api'
import type { Draft } from './components/Chrome'
import { Brief } from './components/Panels'
import { DemoData } from './demo'
import { ASIS, ExperimentProvider, useExperimentState } from './experiment'
import Explore from './explore/Explore'
import { helsinkiToday } from './format'
import { initialLang, Language, translator, type Lang } from './i18n'
import InvestSheet from './invest/InvestSheet'
import MarketView from './market/MarketView'
import { areaOf, go, scaleOf, usePlace, type Place } from './route'
import Household, { toProfile } from './simulate/Household'
import ScaleBar, { ExploreBar } from './simulate/ScaleBar'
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
  replay: ['Replay', 'Historical replay: published prices and measured flows for a past day.'],
  simulation: ['Simulation', 'A model result: what would have happened with this battery or in this scenario.'],
  forecast: ['Forecast', 'A prediction for a day that has not happened yet, shown with the model’s track record.'],
  replayed: ['Forecast replay', 'What the model predicts for a past day from what was known at noon the day before. Computed now, not stored then.'],
  results: ['Results', 'Scores of past forecasts and experiments, on data the models had not seen.'],
} as const

/** Pages that exist in Finnish as well. The others say that they do not. */
const BILINGUAL: Place[] = ['explore', 'simulate/community', 'simulate/household/appliances']
const NAV = [['explore', 'Explore'], ['simulate/market', 'Simulate'], ['research', 'Research']] as const
const DEPTH = { market: 1, community: 2, household: 3 }
const depthOf = (p: Place) => { const s = scaleOf(p); return s ? DEPTH[s] : 0 }

export default function App() {
  const reducedMotion = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches, [])
  const [gl] = useState(webglOk)
  const place = usePlace()
  const x = useExperimentState()
  const [draft, setDraft] = useState<Draft>(DEFAULT) // the house: the same one in the market's figures, the village and the household
  const [demo, setDemo] = useState(false)
  const [late, setLate] = useState(false)
  const [range, setRange] = useState({ min: '2023-01-01', max: helsinkiToday() })
  const [pastForecast, setPastForecast] = useState(false)
  const [brief, setBrief] = useState(() => new URLSearchParams(location.search).get('sheet') === 'brief')
  // moving between scales zooms the scene a little: in towards the home, out towards the market
  const [trail, setTrail] = useState<{ at: Place; move?: 'in' | 'out' }>({ at: place })
  if (trail.at !== place) setTrail({ at: place, move: depthOf(place) === depthOf(trail.at) ? undefined : depthOf(place) > depthOf(trail.at) ? 'in' : 'out' })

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
      const f = h.price_freshness
      setLate(!!f?.stale)
      if (f?.first_interval_start_utc) setRange({ min: f.first_interval_start_utc.slice(0, 10), max: (f.last_interval_end_utc as string).slice(0, 10) })
    }).catch(() => {})
  }, [])

  const area = areaOf(place), house = place === 'simulate/household' || place === 'simulate/household/investment'
  const profile = useMemo(() => toProfile(draft), [draft])
  const reset = () => x.setScenario(ASIS)
  const mode: keyof typeof MODES | null = place === 'explore' ? null : place === 'explore/forecast' ? (pastForecast ? 'replayed' : 'forecast')
    : area === 'research' ? 'results' : place === 'explore/day' || (place === 'simulate/market' && !x.changed) ? 'replay' : 'simulation'
  const bar = area === 'simulate' || place === 'explore/day' || place === 'explore/forecast'

  // one status, not a switch: what kind of numbers these are. The opening page mixes kinds, so there each figure says it.
  const status = (
    <p className="modes">
      {demo && area !== 'research' && <span className="demo" title="This server runs on made-up data. Nothing shown is a real price, flow or result.">{t('Demo data')}</span>}
      {mode && <span className="on" title={MODES[mode][1]}>{t(MODES[mode][0])}</span>}
      <span className="off" title="No live measurements are connected.">{t('Not live')}</span>
    </p>
  )

  return (
    <DemoData value={demo}>
    <Language value={lang}>
    <ExperimentProvider value={x}>
    <div className={`app${bar ? ` has-bar in-${area}` : ''}`} data-move={trail.move}>
      <header className="masthead" lang={lang}>
        <a className="wordmark" href="#explore">NORDGRID</a>
        <nav aria-label={t('Main')}>
          {NAV.map(([to, label]) => <a key={to} href={`#${to}`} aria-current={area === areaOf(to) ? (place === to ? 'page' : 'true') : undefined}>{t(label)}</a>)}
        </nav>
        <span className="lang" role="group" aria-label={t('Language')}>
          {(['en', 'fi'] as const).map((l) => <button key={l} lang={l} aria-pressed={lang === l} aria-label={l === 'en' ? 'EN, English' : 'FI, suomi'} onClick={() => setLang(l)}>{l.toUpperCase()}</button>)}
        </span>
        {status}
      </header>
      {bar && (area === 'simulate' ? <ScaleBar place={place} onReset={reset} /> : <ExploreBar place={place} />)}
      <div className="mode-strip" lang={lang}>{status}</div>
      {lang === 'fi' && !inFinnish && <p className="only-en" lang="fi">{t('This page is only in English for now.')}</p>}

      {/* a page that exists only in English is English throughout, controls included */}
      <Language value={inFinnish ? lang : 'en'}>
      <Household active={house} gl={gl} draft={draft} setDraft={setDraft} reducedMotion={reducedMotion} range={range} onReset={reset} onVerdict={() => go('simulate/household/investment')} />

      {place === 'explore' && <Explore gl={gl} demo={demo} reducedMotion={reducedMotion} profile={profile} onBrief={() => setBrief(true)} />}
      {(place === 'explore/day' || place === 'simulate/market') && <MarketView key={place} reducedMotion={reducedMotion} profile={profile} observe={place === 'explore/day'} onBrief={() => setBrief(true)} />}
      {place === 'explore/forecast' && <TomorrowView reducedMotion={reducedMotion} onPast={setPastForecast} />}
      <Suspense fallback={<div className="boot">…</div>}>
        {place === 'simulate/market/compare' && <ComparePage profile={profile} />}
        {place === 'simulate/community' && <CommunityPage house={draft} setHouse={setDraft} onReset={reset} />}
        {place === 'simulate/household/appliances' && <EverydayPage onReset={reset} />}
        {place === 'research' && <LabPage />}
      </Suspense>

      {(house || place === 'simulate/market' || place === 'explore/day' || place === 'explore/forecast') && <footer className="colophon">
        {demo ? 'Synthetic demo data: no prices, flows or forecasts here are market data' : <>Prices: published FI day-ahead, private-use licence{late ? ', latest day not yet archived' : ''}</>}.{' '}
        3D models: <a href="/models/CREDITS.md" target="_blank" rel="noreferrer">NORDGRID, made in Blender</a>. Terrain: NOAA ETOPO 2022.
      </footer>}

      {place === 'simulate/household/investment' && <InvestSheet profile={profile} scenario={x.changed} onClose={() => go('simulate/household')} reducedMotion={reducedMotion} />}
      {brief && <Brief onClose={() => setBrief(false)} />}
      </Language>
    </div>
    </ExperimentProvider>
    </Language>
    </DemoData>
  )
}
