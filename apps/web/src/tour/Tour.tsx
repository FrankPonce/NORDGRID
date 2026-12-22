// A guided trip through the real pages: it changes the shared experiment and the address, and the pages answer with their own
// numbers. Nothing in it is recorded. It can be paused, stepped by hand and left at any point; what it set up stays.
import { ArrowLeft, ArrowRight, Pause, Play, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, type InvestResult, type Profile } from '../api'
import { ASIS, useExperiment } from '../experiment'
import { useT } from '../i18n'
import { DEFAULT_OPTS, payloadOf, verdictOf } from '../invest/options'
import { go, type Place } from '../route'

const STOPS: { place: Place; /** quarter-hour to open on */ at: number; /** the day runs while this stop is shown */ runs?: boolean; ms: number }[] = [
  { place: 'simulate/market', at: 88, ms: 13000 },
  { place: 'simulate/market', at: 72, ms: 15000 },
  { place: 'simulate/community', at: 28, runs: true, ms: 19000 },
  { place: 'simulate/household', at: 28, runs: true, ms: 19000 },
  { place: 'simulate/household', at: 76, ms: 0 }, // the last stop waits for the reader
]
export const LAST_STOP = STOPS.length - 1

export default function Tour({ stop, setStop, demo, profile, place, reducedMotion, onEnd }: {
  stop: number; setStop: (n: number) => void; demo: boolean; profile: Partial<Profile>; place: Place; reducedMotion: boolean; onEnd: () => void
}) {
  const { t, num, eur, date } = useT()
  const x = useExperiment()
  const [playing, setPlaying] = useState(!reducedMotion)
  const [year, setYear] = useState<InvestResult | 'failed' | null>(null)
  const box = useRef<HTMLElement>(null)
  const s = STOPS[stop]
  const { setAt, setScenario, scenario, short } = x

  useEffect(() => { // set the stage for this stop
    setAt(s.at)
    if (stop === 0) setScenario(ASIS)
    else if (stop === 1) setScenario({ ...ASIS, wind: 25 })
    go(s.place)
    box.current?.focus({ preventScroll: true })
  }, [stop, s, setAt, setScenario])
  // on a very tight day a quarter of the wind leaves Finland short of power, and then no bill can be shown: calm it less
  useEffect(() => { if (stop > 0 && short && scenario.wind < 100) setScenario({ ...ASIS, wind: scenario.wind + 25 }) }, [stop, short, scenario, setScenario])

  // the year of prices takes the server a while, so it is asked for early and read at the last stop
  const house = JSON.stringify({ ...profile, battery: null }), asked = useRef('')
  useEffect(() => {
    if (stop < 1 || asked.current === house) return
    asked.current = house
    setYear(null)
    api.investments(JSON.parse(house), payloadOf(DEFAULT_OPTS)).then((r) => asked.current === house && setYear(r.payload)).catch(() => asked.current === house && setYear('failed'))
  }, [stop, house])

  const ready = !x.busy
  useEffect(() => {
    if (!playing || !s.ms || !ready) return
    const id = window.setTimeout(() => setStop(stop + 1), s.ms)
    return () => window.clearTimeout(id)
  }, [playing, s, stop, setStop, ready])
  useEffect(() => { // the day goes by in the village and in the house
    if (!playing || !s.runs) return
    const id = window.setInterval(() => setAt((q) => Math.min(94, q + 1)), 270)
    return () => window.clearInterval(id)
  }, [playing, s, setAt])
  useEffect(() => { // somebody followed a link away: the tour is over
    if (place !== s.place) { const id = window.setTimeout(onEnd, 400); return () => window.clearTimeout(id) }
  }, [place, s, onEnd])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onEnd() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onEnd])

  const m = x.sim?.summary, moved = m && !short ? { a: num(m.mean_price_base), b: num(m.mean_price_scenario) } : null
  const day = x.day ? date(x.day) : '…'
  const says = [
    { h: t('The Nordic power system at night'), p: t(demo ? 'The lights show where people live. The moving lines are power crossing borders on a made-up day.' : 'The lights show where people live. The moving lines are power crossing borders, as measured on {d}.', { d: day }) },
    { h: t('The wind drops to {w}% of what it was', { w: scenario.wind === 100 ? 25 : scenario.wind }), p: x.simError ? t('No result for this day: its grid data is incomplete.') : moved ? t('Dearer plants have to fill the gap, and net imports change by {m} MW. This is a model’s estimate, not a forecast.', { ...moved, m: `${m!.mean_net_import_change_mw >= 0 ? '+' : ''}${num(m!.mean_net_import_change_mw)}` }) : t('Running the model…') },
    { h: t('A small community pays the new prices'), p: t('Homes that share solar power and batteries pass electricity to each other before they buy it. The result at the top is for the whole day.') },
    { h: t('One of its houses has a battery'), p: t('It charges while power is cheap and runs the house while power is dear. This plan was calculated for the prices you just changed.') },
    { h: t('Is that battery worth its price?'), p: `${year && year !== 'failed' && year.method.days < 350 ? t('The same house over {n} days of prices, scaled up to a year.', { n: year.method.days }) : t('The same house over the last year of prices.')} ${t('The battery only knows what a real one would, never the future.')}` },
  ][stop]
  return (
    <section className={`tour is-stop-${stop}`} ref={box} tabIndex={-1} aria-label={t('Guided tour')}>
      <ol className="tour-steps" aria-hidden="true">{STOPS.map((_, k) => <li key={k} className={k < stop ? 'is-done' : k === stop ? 'is-now' : undefined}><i key={`${stop}${playing}${ready}`} style={{ animationDuration: `${s.ms}ms`, animationPlayState: playing && ready ? 'running' : 'paused' }} /></li>)}</ol>
      <div aria-live="polite">
        <h2><span className="sr-only">{t('Stop {a} of {b}', { a: stop + 1, b: STOPS.length })}: </span>{says.h}</h2>
        <p>{says.p}</p>
        {stop === LAST_STOP && (year === 'failed' ? <p>{t('The comparison did not come back. You can run it on the Investment page.')}</p> : !year ? <p className="tour-wait">{t('Replaying the prices day by day…')}</p> : (
          <table><thead><tr><th scope="col">{t('Battery')}</th><th scope="col">{t('Price')}</th><th scope="col">{t('Saves a year')}</th><th scope="col">{t('Pays for itself in')}</th></tr></thead>
            <tbody>{year.options.map((o) => { const f = verdictOf(o); return <tr key={o.label}><th scope="row">{o.label}</th><td>{eur(o.capex_eur, 0)}</td><td>{eur(f.annual_savings_eur, 0)}</td><td>{f.simple_payback_years ? t('{x} years', { x: num(f.simple_payback_years, 1) }) : t('more than {x} years', { x: year.finance.lifetime_years })}</td></tr> })}</tbody></table>))}
        {stop === LAST_STOP && year && year !== 'failed' && <p>{t('This is one example house at assumed prices. The saving includes income from balancing the grid at last year’s prices, a market that has fallen steeply. A house with a heat pump and solar saves more.')}</p>}
        {stop === LAST_STOP && <p className="tour-more"><a href="#simulate/household/investment">{t('Try the prices you were quoted')}</a> <a href="#research">{t('How far can you trust this?')}</a></p>}
      </div>
      <div className="tour-keys">
        {!!s.ms && <button className="tok" onClick={() => setPlaying(!playing)} aria-label={t(playing ? 'Pause the tour' : 'Play the tour')}>{playing ? <Pause size={16} /> : <Play size={16} />}</button>}
        <button className="tok" disabled={stop === 0} onClick={() => setStop(stop - 1)} aria-label={t('Previous stop')}><ArrowLeft size={16} /></button>
        {stop < LAST_STOP ? <button className="tok wide" onClick={() => setStop(stop + 1)}>{t('Next')} <ArrowRight size={15} aria-hidden="true" /></button>
          : <button className="tok wide" onClick={onEnd}>{t('Look around')}</button>}
        <button className="tok" onClick={onEnd} aria-label={t('End the tour')}><X size={16} /></button>
      </div>
    </section>
  )
}
