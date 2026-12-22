// The way in: what NORDGRID is, then one question per scale of the energy system, each answered with today's finding
// from the same services the screens use. The market map is the backdrop because it is the system being discussed.
import { ArrowRight } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { api, type GridForecast, type MarketScene, type OptimiseResult } from '../api'
import { fmtDate } from '../format'
import { forecastDay, startDay } from '../start'
import { homeInsight, marketInsight, tomorrowInsight } from '../insight'

const Market3D = lazy(() => import('../market/Market3D'))

const HOUR = 17

function Row({ scale, question, answer, href, onClick }: { scale: string; question: string; answer: React.ReactNode; href?: string; onClick?: () => void }) {
  const body = <><span className="scale">{scale}</span><b>{question}</b><span className="answer">{answer}</span>{(href || onClick) && <ArrowRight size={18} aria-hidden="true" />}</>
  return <li>{href ? <a href={href}>{body}</a> : onClick ? <button onClick={onClick}>{body}</button> : <div>{body}</div>}</li>
}

export default function Overview({ gl, run, demo, reducedMotion, onSheet }: { gl: boolean; run: OptimiseResult | null; demo: boolean; reducedMotion: boolean; onSheet: (s: 'invest' | 'lab' | 'brief') => void }) {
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
  return (
    <main className="overview">
      {gl && scene && (
        <div className="stage" aria-hidden="true">
          <Suspense fallback={null}><Market3D scene={scene} hour={HOUR} focus={null} onFocus={() => {}} reducedMotion={reducedMotion} bare /></Suspense>
          <p className="stage-note">Brighter = dearer electricity, at {scene.hours_local[HOUR]} on {fmtDate(scene.day)}</p>
        </div>
      )}
      <div className="overview-text">
        <h1>Understand energy. Simulate decisions.</h1>
        <p className="lede">An interactive laboratory for the Nordic power system: change the market, a house or a battery, and see what the models say it would do.</p>
        <ul className="scales">
          <Row scale="Market" question="Why is electricity expensive, and what would change that?" href="#market"
            answer={marketInsight(scene, HOUR)?.headline ?? 'Explore prices, flows and scenarios on the Nordic map.'} />
          <Row scale="Household" question="How can I cut my electricity bill?" href="#home"
            answer={homeInsight(run)?.headline ?? 'Solving the example house…'} />
          <Row scale="Investment" question="Is a battery worth buying?" onClick={() => onSheet('invest')}
            answer="Compare three batteries against a year of prices, including the cases that never pay back." />
          <Row scale="Forecast" question="What will the grid need, hour by hour?" href="#tomorrow"
            answer={tomorrowInsight(f)?.headline ?? 'Day-ahead demand and solar forecasts, with their track record.'} />
          <Row scale="Research" question="How well can we predict the energy system?" onClick={() => onSheet('lab')}
            answer={err != null && rec?.mae.fingrid_tso != null
              ? <>On locked test data, the demand model misses by <em>{Math.round(err)} MW</em> on average; Fingrid's own forecast by {Math.round(rec.mae.fingrid_tso)} MW{ci && ci[0] < 0 && ci[1] > 0 ? ', too close to call a winner' : ''}.</>
              : 'Live forecasts are stored before the outcome is known, then scored.'} />
          <Row scale="Community" question="What if households shared their batteries?" answer="Planned. There is no model behind this yet." />
        </ul>
        <p className="overview-foot">
          {scene && <>{demo ? 'Synthetic demo data' : 'Historical replay'} for {fmtDate(scene.day)}. </>}
          <button className="linklike" onClick={() => onSheet('brief')}>Read the market brief</button>.{' '}
          Software and AI agents get the same numbers through the <a href="/docs">REST API</a> and an MCP server.{' '}
          Terrain: NOAA ETOPO 2022.
        </p>
      </div>
    </main>
  )
}
