// "Tomorrow": the T18 day-ahead forecasts as a skyline on the table (3D, lazy) or a flat fan chart (2D view).
// The stamp shows the model's locked-test record, so a forecast never appears without its track record.
import { ChevronLeft, ChevronRight, Map as MapIcon, Box } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { api, ApiError, type GridForecast } from '../api'
import { Track } from '../components/Chrome'
import { fmtDate, num } from '../format'
import { forecastDay, helsinkiDay, shiftDay as shift } from '../start'
import { Insight, peakHour, tomorrowInsight } from '../insight'

const Horizon3D = lazy(() => import('./Horizon3D'))
type Task = 'demand' | 'solar'

const fmt = (v: number | null | undefined, task: Task) =>
  v == null ? '–' : task === 'demand' ? num(v) : v.toFixed(2)

function Fan({ f }: { f: GridForecast }) {
  const W = 640, H = 220, pad = 34
  const vals = [...f.p90, ...(f.fingrid_forecast ?? [])].filter((v): v is number => v != null)
  const max = Math.max(1e-6, ...vals) * 1.05
  const n = f.p50.length
  const x = (i: number) => pad + (i / Math.max(1, n - 1)) * (W - pad - 8)
  const y = (v: number) => H - 22 - (Math.max(0, v) / max) * (H - 40)
  const path = (a: (number | null)[]) => a.map((v, i) => (v == null ? '' : `${i && a[i - 1] != null ? 'L' : 'M'}${x(i)},${y(v)}`)).join(' ')
  const band = f.p10.map((v, i) => `${x(i)},${y(v ?? 0)}`).join(' ') + ' ' + [...f.p90].map((v, i) => `${x(i)},${y(v ?? 0)}`).reverse().join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="fan" role="img"
      aria-label={`Hourly forecast for ${fmtDate(f.delivery_day)}: median line, shaded 10 to 90 percent range${f.fingrid_forecast ? ", and Fingrid's forecast" : ''}.`}>
      <line x1={pad} x2={W - 8} y1={H - 22} y2={H - 22} className="fan-axis" />
      <polygon points={band} className="fan-band" />
      {f.fingrid_forecast && <path d={path(f.fingrid_forecast)} className="fan-tso" />}
      <path d={path(f.naive)} className="fan-naive" />
      <path d={path(f.p50)} className="fan-p50" />
      {f.hours_local.map((h, i) => (i % 3 === 0 ? <text key={i} x={x(i)} y={H - 6} className="fan-tick" textAnchor="middle">{h}</text> : null))}
    </svg>
  )
}

export default function TomorrowView({ reducedMotion, onPast }: { reducedMotion: boolean; onPast: (past: boolean) => void }) {
  const [task, setTask] = useState<Task>('demand')
  const [picked, setDay] = useState<string | null>(null) // null until we know which day has a forecast
  const day = picked ?? helsinkiDay(1)
  useEffect(() => { void forecastDay().then((d) => setDay((cur) => cur ?? d)) }, [])
  useEffect(() => { onPast(day <= helsinkiDay()) }, [day, onPast])
  const [f, setF] = useState<GridForecast | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const [hour, setHour] = useState(0)
  const [flat, setFlat] = useState(() => !('WebGLRenderingContext' in window))
  useEffect(() => {
    if (!picked) return
    setErr(null)
    api.gridForecast(task, picked).then((r) => {
      setF(r.payload)
      const p = r.payload.p50
      setHour(p.reduce<number>((b, v, j) => ((v ?? -1) > (p[b] ?? -1) ? j : b), 0)) // open on the peak hour
    }).catch((e) => { setErr(e); setF(null) })
  }, [task, picked])
  const i = hour
  const peak = f ? peakHour(f) : null
  const rec = f?.test_record
  const ci = rec?.mae_vs_reference_ci95
  const unit = task === 'demand' ? 'MW' : 'kWh per site'
  const lgbm = rec?.deployed && rec.mae[rec.deployed] != null ? [rec.deployed, rec.mae[rec.deployed]] as [string, number] : undefined
  return (
    <div className={`tomorrow${reducedMotion ? ' still' : ''}`}>
      {/* kept mounted while the flat view is shown: unmounting a Canvas that holds drei <Html> portals races
          with React's removal of those nodes ("removeChild" errors); hiding it avoids the teardown entirely */}
      {f && (
        <div className="tomorrow-stage" hidden={flat} aria-hidden={flat}>
          <Suspense fallback={<p className="stage-loading">Setting up tomorrow…</p>}>
            <Horizon3D f={f} hour={hour} onHour={setHour} reducedMotion={reducedMotion} />
          </Suspense>
        </div>
      )}
      <Insight question="What will the grid need, hour by hour?" insight={tomorrowInsight(f)} />
      <div className="showroom-tools">
        <button className="tok" onClick={() => setFlat(!flat)} aria-pressed={flat} aria-label={flat ? '3D view' : 'Flat view'}>{flat ? <Box size={16} /> : <MapIcon size={16} />}</button>
      </div>

      <aside className="receipt tomorrow-card" aria-label="Forecast for the selected hour">
        {err && <p className="warn" role="alert">{err.code === 'UNAVAILABLE' ? 'No trained model on this server yet.' : err.message}</p>}
        {f && (
          <>
            <h3>{fmtDate(f.delivery_day)}, {f.hours_local[i]}</h3>
            <p className="total"><span>Most likely</span><b>{fmt(f.p50[i], task)} <small>{unit}</small></b></p>
            <dl className="lines">
              <dt>80% range</dt><dd>{fmt(f.p10[i], task)}–{fmt(f.p90[i], task)}</dd>
              {f.fingrid_forecast && <><dt>Fingrid's forecast</dt><dd>{fmt(f.fingrid_forecast[i], task)}</dd></>}
              <dt>Same hour last week</dt><dd>{fmt(f.naive[i], task)}</dd>
              {f.drivers?.temp_c[i] != null && <><dt>Weather forecast</dt><dd>{f.drivers.temp_c[i]!.toFixed(0)} °C{task === 'solar' && f.drivers.ghi_wm2[i] != null ? ` · ${Math.round(f.drivers.ghi_wm2[i]!)} W/m²` : ''}</dd></>}
            </dl>
            {f.delivery_day <= helsinkiDay() && <p className="small">Replayed for a past day from what was known at noon the day before.</p>}
            {f.early && <p className="small">Issued before noon: inputs are as of now.</p>}
            {f.inputs_missing.length > 0 && <p className="small">Missing inputs: {f.inputs_missing.join(', ')}.</p>}
            {rec && lgbm && (
              <p className="stamp">Locked test {fmtDate(rec.test_period[0])} to {fmtDate(rec.test_period[1])}: average error {fmt(lgbm[1], task)} {unit}
                {rec.mae.fingrid_tso != null ? ` (Fingrid ${fmt(rec.mae.fingrid_tso, task)})` : rec.mae.naive != null ? ` (last-week baseline ${fmt(rec.mae.naive, task)})` : ''}
                {rec.coverage_80[lgbm[0]] != null ? `; the 80% range held ${Math.round((rec.coverage_80[lgbm[0]] ?? 0) * 100)}% of the time` : ''}.
                {task === 'demand' && ci && ci[0] < 0 && ci[1] > 0 && <> That lead over Fingrid is not statistically clear (95% interval {ci[0].toFixed(1).replace('-', '−')} to +{ci[1].toFixed(1)} MW), and the model uses Fingrid's forecast as an input.</>}</p>
            )}
            {!rec && <p className="small">This model has not been scored on the locked test yet.</p>}
          </>
        )}
      </aside>

      {flat && f && <section className="tomorrow-flat" aria-label="Forecast chart"><Fan f={f} />
        <table className="board"><thead><tr><th scope="col">Hour</th><th scope="col">Most likely</th><th scope="col">80% range</th>{f.fingrid_forecast && <th scope="col">Fingrid</th>}</tr></thead>
          <tbody>{f.hours_local.map((h, k) => (
            <tr key={k}><th scope="row">{h}</th><td>{fmt(f.p50[k], task)}</td><td>{fmt(f.p10[k], task)}–{fmt(f.p90[k], task)}</td>{f.fingrid_forecast && <td>{fmt(f.fingrid_forecast[k], task)}</td>}</tr>
          ))}</tbody></table></section>}

      <section className="tray tomorrow-tray" aria-label="What to forecast">
        <div className="token wide" role="group" aria-label="Forecast">
          <span className="token-label">Forecast</span>
          <span className="token-keys seg">
            <button aria-pressed={task === 'demand'} onClick={() => setTask('demand')}>Demand</button>
            <button aria-pressed={task === 'solar'} onClick={() => setTask('solar')}>Solar</button>
          </span>
        </div>
        <div className="token wide" role="group" aria-label="Day">
          <span className="token-label">Day</span>
          <output className="token-value">{fmtDate(day)}</output>
          <span className="token-keys">
            <button aria-label="Previous day" onClick={() => setDay(shift(day, -1))}><ChevronLeft size={14} /></button>
            <button aria-label="Next day" onClick={() => setDay(shift(day, 1))} disabled={day >= helsinkiDay(1)}><ChevronRight size={14} /></button>
          </span>
        </div>
        <p className="legend-note">{flat ? 'Line: most likely. Band: 80% range. Dashes: Fingrid. Dots: last week.' : 'Solid line: most likely. Haze: 80% range. Dashed: Fingrid. The axis starts at its lowest label.'}</p>
      </section>

      {f && (
        <section className="clock no-play" aria-label="Hour of the day">
          <button className="tok" aria-label="Earlier hour" onClick={() => setHour(Math.max(0, hour - 1))}><ChevronLeft size={16} /></button>
          <div className="clock-face" role="slider" tabIndex={0} aria-label="Hour of the day" aria-valuemin={0}
            aria-valuemax={f.hours_local.length - 1} aria-valuenow={hour} aria-valuetext={f.hours_local[hour]}
            onKeyDown={(e) => {
              const k = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]
              if (k) { e.preventDefault(); setHour(Math.min(f.hours_local.length - 1, Math.max(0, hour + k))) }
            }}>
            <span className="clock-time">{f.hours_local[hour]}</span>
            <span className="clock-sub">Helsinki time</span>
          </div>
          <button className="tok" aria-label="Later hour" onClick={() => setHour(Math.min(f.hours_local.length - 1, hour + 1))}><ChevronRight size={16} /></button>
          <Track n={f.hours_local.length} value={hour} onPick={setHour} marks={peak == null ? [] : [{ from: peak, to: peak, kind: 'key' }]}
            label={peak == null ? 'Day timeline' : `Day timeline: highest hour ${f.hours_local[peak]}`} />
          <p className="dial-key" aria-hidden="true"><span><i className="k-key" /> highest hour</span></p>
        </section>
      )}
    </div>
  )
}
