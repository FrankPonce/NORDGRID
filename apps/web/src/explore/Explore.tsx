// The way in: three questions to experiment with, over the power system they are about. Every finding is computed for the
// day on the map by the same services the experiments use, and every number says what kind of number it is.
import { ArrowRight, Pause, Play } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { api, type GridForecast, type HouseholdImpact, type MarketScene, type Profile } from '../api'
import { ASIS, toMarket, useExperiment, type Scenario } from '../experiment'
import { useT } from '../i18n'
import { mean, peakHour } from '../insight'
import { go, type Place } from '../route'
import { forecastDay } from '../start'

const Market3D = lazy(() => import('../market/Market3D'))

type Id = 'wind' | 'nuclear' | 'battery'
const EXPERIMENTS: { id: Id; question: string; promise: string; to: Place; scenario?: Partial<Scenario> }[] = [
  { id: 'wind', question: 'What if the wind stopped blowing?', promise: 'Follow the consequences from the grid to your home.', to: 'simulate/market', scenario: { wind: 25 } },
  { id: 'nuclear', question: 'What if a nuclear reactor went offline?', promise: 'Investigate electricity prices and import dependency.', to: 'simulate/market', scenario: { nuclear: 900 } },
  { id: 'battery', question: 'Is a home battery actually worth buying?', promise: 'Investigate the economics before investing.', to: 'simulate/household/investment' },
]

/** What kind of number this is: observed, predicted, modelled or made up. */
export function Kind({ of }: { of: 'Published' | 'Forecast' | 'Simulated' | 'Synthetic' }) {
  const { t } = useT()
  return <span className={`kind is-${of.toLowerCase()}`}>{t(of)}</span>
}

export default function Explore({ gl, demo, reducedMotion, profile, onBrief }: { gl: boolean; demo: boolean; reducedMotion: boolean; profile: Partial<Profile>; onBrief: () => void }) {
  const { t, num, eur, date, time } = useT()
  const x = useExperiment()
  const [scene, setScene] = useState<MarketScene | null>(null)
  const [found, setFound] = useState<Partial<Record<Id, HouseholdImpact | null>>>({})
  const [f, setF] = useState<GridForecast | null>(null)
  const [near, setNear] = useState<Id | null>(null)
  const [playing, setPlaying] = useState(!reducedMotion)
  const { day, setAt } = x
  const house = JSON.stringify(profile)
  useEffect(() => {
    if (!day) return
    let live = true
    setScene(null); setFound({})
    api.marketScene(day).then((r) => live && setScene(r.payload)).catch(() => {})
    for (const e of EXPERIMENTS) if (e.scenario) {
      api.householdImpact({ day, ...toMarket({ ...ASIS, ...e.scenario }), profile: JSON.parse(house) })
        .then((r) => live && setFound((v) => ({ ...v, [e.id]: r.payload }))).catch(() => live && setFound((v) => ({ ...v, [e.id]: null })))
    }
    return () => { live = false }
  }, [day, house])
  useEffect(() => {
    let live = true
    forecastDay().then((d) => api.gridForecast('demand', d)).then((r) => live && setF(r.payload)).catch(() => {})
    return () => { live = false }
  }, [])
  const n = scene?.hours_utc.length ?? 24
  useEffect(() => { // the day goes by slowly behind the text; WCAG 2.2.2: it can be paused
    if (!playing || !scene) return
    const id = window.setInterval(() => setAt((q) => ((Math.floor(q / 4) + 1) % n) * 4), 1600)
    return () => window.clearInterval(id)
  }, [playing, scene, n, setAt])
  const h = Math.min(Math.floor(x.at / 4), n - 1)

  const finding = (id: Id) => {
    const r = found[id === 'battery' ? 'wind' : id]
    if (r === undefined) return t('Running the model…')
    if (r === null) return t('No result for this day: its grid data is incomplete.')
    const s = r.summary, c = r.household
    if (id === 'battery') {
      const saved = c.base_cost_eur.optimised == null ? null : c.base_cost_eur.no_battery - c.base_cost_eur.optimised
      return saved == null ? t('Compare three batteries over a year of prices.')
        : t('That day a battery would have saved the example house {x}. One day proves little, so compare a whole year.', { x: eur(Math.max(0, saved)) })
    }
    if (s.unserved_mwh_scenario > 0) return t('In the model Finland would then run short of power.')
    const v = { a: num(s.mean_price_base), b: num(s.mean_price_scenario) }
    if (id === 'nuclear') return t('900 MW less: the average price goes from {a} to {b} €/MWh, and net imports change by {m} MW.', { ...v, m: `${s.mean_net_import_change_mw >= 0 ? '+' : ''}${num(s.mean_net_import_change_mw)}` })
    const more = c.change_eur.no_battery
    return t(more >= 0 ? 'With a quarter of the wind the average price goes from {a} to {b} €/MWh, and the example house pays {x} more that day.' : 'With a quarter of the wind the average price goes from {a} to {b} €/MWh, and the example house pays {x} less that day.', { ...v, x: eur(Math.abs(more)) })
  }
  const start = (e: (typeof EXPERIMENTS)[number]) => (ev: React.MouseEvent) => {
    if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button) return // open in a new tab: the address carries the scenario
    ev.preventDefault()
    x.setScenario({ ...ASIS, ...e.scenario })
    go(e.to)
  }
  const href = (e: (typeof EXPERIMENTS)[number]) => `/${e.scenario ? `?${new URLSearchParams(Object.entries(e.scenario).map(([k, v]) => [k, String(v)]))}` : ''}#${e.to}`

  // the experiment under the pointer shows on the map: its price as an outline on Finland
  const sim = near && near !== 'battery' ? found[near] : null
  const shown = sim && !(sim.summary.unserved_mwh_scenario > 0) ? sim : null
  const avg = scene ? mean(scene.zones.FI.price) : null
  const peak = f ? peakHour(f) : null
  return (
    <main className="explore">
      {gl && scene && (
        <div className="stage" aria-hidden="true">
          <Suspense fallback={null}><Market3D scene={scene} hour={h} ghostFi={shown?.summary.mean_price_scenario} baseFi={shown?.summary.mean_price_base} focus={null} onFocus={() => {}} reducedMotion={reducedMotion} bare /></Suspense>
        </div>
      )}
      <div className="explore-text">
        <p className="eyebrow">{t('The Nordic energy system')}</p>
        <h1>{t('Understand energy. Simulate decisions.')}</h1>
        <h2>{t('Explore a scenario')}</h2>
        <ul className="experiments">
          {EXPERIMENTS.map((e) => (
            <li key={e.id}><a href={href(e)} onClick={start(e)} onPointerEnter={() => setNear(e.id)} onPointerLeave={() => setNear(null)} onFocus={() => setNear(e.id)} onBlur={() => setNear(null)}>
              <b>{t(e.question)}</b><span className="promise">{t(e.promise)}</span>
              <span className="found"><Kind of="Simulated" /> {finding(e.id)}</span>
              <ArrowRight size={20} aria-hidden="true" />
            </a></li>
          ))}
        </ul>
        <p className="one-way">{t('A market scenario reaches homes and communities as a change in price. They do not change the market back.')} <a href="#research" onClick={() => sessionStorage.setItem('to', 'connected')}>{t('What is connected')}</a></p>
        <h2>{t('Or look first')}</h2>
        <ul className="looks">
          <li><a href="#explore/day">{t('A day as it was')}</a> <Kind of={demo ? 'Synthetic' : 'Published'} />
            <span>{scene && avg != null ? t('On {d} Finland averaged {x} €/MWh.', { d: date(scene.day), x: num(avg) }) : t('Prices, flows and generation, hour by hour.')}</span></li>
          <li><a href="#explore/forecast">{t('The forecast')}</a> <Kind of="Forecast" />
            <span>{f && peak != null ? t('Demand peaks at {t} on {d}, about {x} MW.', { t: time(f.hours_utc[peak]), d: date(f.delivery_day), x: num(f.p50[peak]!) }) : t('Demand and solar for tomorrow, with the model’s track record.')}</span></li>
          <li><button className="linklike" onClick={onBrief}>{t('The market brief')}</button> <Kind of={demo ? 'Synthetic' : 'Published'} /><span>{t('The day in words, each number checked.')}</span></li>
          <li><a href="#research">{t('How far can you trust this?')}</a><span>{t('Every model tested against the simplest alternative, including the failures.')}</span></li>
        </ul>
      </div>
      {scene && <p className="stage-note">
        {gl && <button className="tok" onClick={() => setPlaying(!playing)} aria-label={t(playing ? 'Pause the day' : 'Play the day')}>{playing ? <Pause size={14} /> : <Play size={14} />}</button>}
        <span><Kind of={demo ? 'Synthetic' : 'Published'} /> {date(scene.day)}, {scene.hours_local[h]}. {shown ? t('Outline on Finland: the scenario’s average price.') : t('Brighter land = dearer electricity.')} <small>{t('Terrain: NOAA ETOPO 2022.')} {t('Town lights and floodlights: an illustration, not data.')}</small></span>
      </p>}
    </main>
  )
}
