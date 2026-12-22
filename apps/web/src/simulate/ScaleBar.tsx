// The scale is the navigation: market, community, household. The bar also holds the experiment itself (what was changed, on
// which day, under which id), so it is visibly the same experiment on every scale.
import { ArrowRight, House, RotateCcw, UtilityPole, Warehouse } from 'lucide-react'
import { useContext } from 'react'
import { DemoData } from '../demo'
import { nameOf, useExperiment, type Scenario } from '../experiment'
import { useT } from '../i18n'
import { scaleOf, type Place, type Scale } from '../route'

const SCALES: [Scale, string, typeof House][] = [['market', 'Market', UtilityPole], ['community', 'Community', Warehouse], ['household', 'Household', House]]
const INSIDE: Record<Scale, [Place, string][]> = {
  market: [['simulate/market', 'One scenario'], ['simulate/market/compare', 'Compare']],
  community: [],
  household: [['simulate/household', 'The house'], ['simulate/household/appliances', 'Appliances'], ['simulate/household/investment', 'Investment']],
}

export function Parts({ s }: { s: Scenario }) {
  const { t, num } = useT()
  const parts = [
    s.wind !== 100 && t('wind {x}%', { x: s.wind }), s.nuclear !== 0 && t('nuclear −{x} MW', { x: num(s.nuclear) }),
    s.demand !== 100 && t('demand {x}%', { x: s.demand }), s.transfer !== 100 && t('borders {x}%', { x: s.transfer }),
  ].filter(Boolean)
  return <>{parts.join(', ')}</>
}

export default function ScaleBar({ place, onReset }: { place: Place; onReset: () => void }) {
  const { t, date, lang } = useT()
  const demo = useContext(DemoData)
  const x = useExperiment()
  const scale = scaleOf(place)
  if (!scale) return null
  const next = scale === 'market' ? (['simulate/community', 'Follow it to the community'] as const) : scale === 'community' ? (['simulate/household', 'Follow it home'] as const) : null
  const b = x.sim?.scenario_basis
  return (
    <div className="scalebar" lang={lang}>
      <nav aria-label={t('Scale')}>
        <ol>{SCALES.map(([id, label, Icon]) => {
          const here = id === scale
          return (
            <li key={id} className={here ? 'is-here' : undefined}>
              <a href={`#simulate/${id}`} aria-current={here ? (INSIDE[id].length && place !== `simulate/${id}` ? 'true' : 'page') : undefined}><Icon size={15} strokeWidth={1.8} aria-hidden="true" />{t(label)}</a>
              {here && INSIDE[id].length > 0 && <span className="inside">{INSIDE[id].map(([p, l]) => <a key={p} href={`#${p}`} aria-current={place === p ? 'page' : undefined}>{t(l)}</a>)}</span>}
            </li>
          )
        })}</ol>
      </nav>
      <div className={`experiment-bar${x.changed ? ' is-changed' : ''}`} role="group" aria-label={t('The experiment')}>
        {x.changed ? <>
          <p><b>{t(nameOf(x.scenario))}</b> <span className="set"><Parts s={x.scenario} /></span>{x.day && <span className="on-day">{date(x.day)}</span>}</p>
          {x.sim && b && <details className="basis"><summary>{t('ID')} {x.sim.scenario_id.slice(4, 10)}</summary>
            <div>
              <p>{t(demo ? 'A simulated change to a made-up day.' : 'A simulated change to a day that has happened.')} {t('Repeating the same calculation gives the same ID.')}</p>
              <dl className="lines">
                <dt>{t('Market scenario')}</dt><dd>{x.sim.scenario_id}</dd>
                <dt>{t('Compared with')}</dt><dd>{x.sim.baseline_id}</dd>
                <dt>{t('Data version')}</dt><dd>{b.dataset}</dd>
                <dt>{t('Model')}</dt><dd>{b.model}</dd>
                <dt>{t('Settings')}</dt><dd>{b.model_settings}</dd>
              </dl>
              <p className="fine">{b.solver}. {t('Homes get the published price plus this model’s hourly change. That is an approximation, and homes do not change the market back.')} <a href="#research" onClick={() => sessionStorage.setItem('to', 'connected')}>{t('What is connected')}</a></p>
            </div></details>}
          <button className="linklike reset" onClick={onReset}><RotateCcw size={13} aria-hidden="true" />{t('The day as it was')}</button>
        </> : <p>{t(demo ? 'A made-up day, nothing changed' : 'The day as it was, nothing changed')}{x.day && <span className="on-day">{date(x.day)}</span>}</p>}
        {next && <a className={`follow${x.changed ? ' is-on' : ''}`} href={`#${next[0]}`}>{t(next[1])}<ArrowRight size={14} aria-hidden="true" /></a>}
      </div>
    </div>
  )
}

/** Shown instead of a result when the market model ran short of power. */
export function Withheld({ onReset }: { onReset: () => void }) {
  const { t } = useT()
  return (
    <section className="withheld" role="status">
      <h1>{t('No result here: in this scenario Finland runs short of power.')}</h1>
      <p>{t('The market model’s price is then only a ceiling. Any bill calculated from it would be made up, so none is shown.')}</p>
      <p><a className="tok wide" href="#simulate/market">{t('Change the scenario')}</a> <button className="tok wide" onClick={onReset}>{t('The day as it was')}</button></p>
    </section>
  )
}

/** Explore has one timeline: days that have happened, then the forecast. */
export function ExploreBar({ place }: { place: Place }) {
  const { t, lang } = useT()
  return (
    <div className="scalebar" lang={lang}>
      <nav aria-label={t('Explore')}><ol>
        {([['explore', 'Experiments'], ['explore/day', 'A day as it was'], ['explore/forecast', 'Forecast']] as const).map(([p, l]) =>
          <li key={p} className={p === place ? 'is-here' : undefined}><a href={`#${p}`} aria-current={p === place ? 'page' : undefined}>{t(l)}</a></li>)}
      </ol></nav>
    </div>
  )
}
