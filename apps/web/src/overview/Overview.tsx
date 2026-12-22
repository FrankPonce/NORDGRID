// The way in: what NORDGRID is, then one question per scale of the energy system, each answered with today's finding
// from the same services the screens use. The market map is the backdrop because it is the system being discussed.
import { ArrowRight } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { api, type GridForecast, type MarketScene, type OptimiseResult } from '../api'
import { fmtDate } from '../format'
import { forecastDay, startDay } from '../start'
import { useT } from '../i18n'
import { homeInsight, marketInsight, mean, tomorrowInsight } from '../insight'

const Market3D = lazy(() => import('../market/Market3D'))

const HOUR = 17

function Row({ scale, question, answer, href, onClick }: { scale: string; question: string; answer: React.ReactNode; href?: string; onClick?: () => void }) {
  const body = <><span className="scale">{scale}</span><b>{question}</b><span className="answer">{answer}</span>{(href || onClick) && <ArrowRight size={18} aria-hidden="true" />}</>
  return <li>{href ? <a href={href}>{body}</a> : onClick ? <button onClick={onClick}>{body}</button> : <div>{body}</div>}</li>
}

export default function Overview({ gl, run, demo, reducedMotion, onSheet }: { gl: boolean; run: OptimiseResult | null; demo: boolean; reducedMotion: boolean; onSheet: (s: 'invest' | 'brief') => void }) {
  const { t, lang, num, eur, date, time } = useT()
  const [scene, setScene] = useState<MarketScene | null>(null)
  const [f, setF] = useState<GridForecast | null>(null)
  useEffect(() => { // the same days the Market and Forecast screens open on, so each row's promise is kept behind it
    let live = true
    startDay().then(api.marketScene).then((r) => live && setScene(r.payload)).catch(() => {})
    forecastDay().then((d) => api.gridForecast('demand', d)).then((r) => live && setF(r.payload)).catch(() => {})
    return () => { live = false }
  }, [])
  const rec = f?.test_record
  const err = rec?.deployed ? rec.mae[rec.deployed] : null
  const ci = rec?.mae_vs_reference_ci95
  // the English findings are composed sentences; Finnish gets its own short ones from the same numbers
  const fin = lang === 'fi'
  const wait = t('Loading…')
  const fiAvg = scene ? mean(scene.zones.FI.price) : null, seAvg = scene?.zones.SE1 ? mean(scene.zones.SE1.price) : null
  const peak = f ? f.p50.reduce<number>((b, v, i) => ((v ?? -1) > (f.p50[b] ?? -1) ? i : b), 0) : 0
  return (
    <main className="overview">
      {gl && scene && (
        <div className="stage" aria-hidden="true">
          <Suspense fallback={null}><Market3D scene={scene} hour={HOUR} focus={null} onFocus={() => {}} reducedMotion={reducedMotion} bare /></Suspense>
          <p className="stage-note">{t('Brighter = dearer electricity, at {t} on {d}', { t: scene.hours_local[HOUR], d: fin ? date(scene.day) : fmtDate(scene.day) })}</p>
        </div>
      )}
      <div className="overview-text">
        <h1>{t('Understand energy. Simulate decisions.')}</h1>
        <p className="lede">{t('An interactive laboratory for the Nordic power system: change the market, a house or a battery, and see what the models say it would do.')}</p>
        <ul className="scales">
          <Row scale={t('Market')} question={t('Why is electricity expensive, and what would change that?')} href="#market"
            answer={fin ? (fiAvg != null && seAvg != null ? t('Finland averaged {x} €/MWh, northern Sweden {y}.', { x: num(fiAvg), y: num(seAvg) }) : wait) : marketInsight(scene, HOUR)?.headline ?? 'Explore prices, flows and scenarios on the Nordic map.'} />
          <Row scale={t('Household')} question={t('How can I cut my electricity bill?')} href="#home"
            answer={fin ? (run ? t('On {d} a planned battery would have saved the example house {x}.', { d: date(run.day_local), x: eur(run.savings_eur) }) : wait) : homeInsight(run)?.headline ?? 'Solving the example house…'} />
          <Row scale={t('Everyday')} question={t('When should I run the washing machine?')} href="#everyday"
            answer={t('For homes without solar or a battery: cheap hours, spot or fixed price, and alerts.')} />
          <Row scale={t('Community')} question={t('What if homes shared their solar and batteries?')} href="#community"
            answer={t('Build a small community and see what sharing is worth, and who gets the gain.')} />
          <Row scale={t('Investment')} question={t('Is a battery worth buying?')} onClick={() => onSheet('invest')}
            answer={t('Compare three batteries against a year of prices, including the cases that never pay back.')} />
          <Row scale={t('Forecast')} question={t('What will the grid need, hour by hour?')} href="#tomorrow"
            answer={fin ? (f && f.p50[peak] != null ? t('Demand is highest at {t}, about {x} MW.', { t: time(f.hours_utc[peak]), x: num(f.p50[peak]!) }) : wait) : tomorrowInsight(f)?.headline ?? 'Day-ahead demand and solar forecasts, with their track record.'} />
          <Row scale={t('Research')} question={t('How well can we predict the energy system?')} href="#lab"
            answer={fin ? (err != null && rec?.mae.fingrid_tso != null ? t('The demand model misses by {x} MW on average, Fingrid by {y} MW.', { x: num(err), y: num(rec.mae.fingrid_tso) }) : wait) : err != null && rec?.mae.fingrid_tso != null
              ? <>On locked test data, the demand model misses by <em>{Math.round(err)} MW</em> on average; Fingrid's own forecast by {Math.round(rec.mae.fingrid_tso)} MW{ci && ci[0] < 0 && ci[1] > 0 ? ', too close to call a winner' : ''}.</>
              : 'Live forecasts are stored before the outcome is known, then scored.'} />
        </ul>
        <p className="overview-foot">
          {scene && <>{t(demo ? 'Synthetic demo data' : 'Historical replay')}{fin ? ', ' : ' for '}{fin ? date(scene.day) : fmtDate(scene.day)}. </>}
          <button className="linklike" onClick={() => onSheet('brief')}>{t('Read the market brief')}</button>.{' '}
          {fin ? <a href="/docs">{t('Software and AI agents get the same numbers through the REST API and an MCP server.')}</a> : <>Software and AI agents get the same numbers through the <a href="/docs">REST API</a> and an MCP server.</>}{' '}
          Terrain: NOAA ETOPO 2022.
        </p>
      </div>
    </main>
  )
}
