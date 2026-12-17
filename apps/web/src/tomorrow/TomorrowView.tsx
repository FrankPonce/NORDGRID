// "Tomorrow": the T18 day-ahead forecasts as a skyline on the table (3D, lazy) or a flat fan chart (2D view).
// The stamp shows the model's locked-test record, so a forecast never appears without its track record.
import { ChevronLeft, ChevronRight, Map as MapIcon, Box } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { api, ApiError, type GridForecast } from '../api'

const Horizon3D = lazy(() => import('./Horizon3D'))
type Task = 'demand' | 'solar'

const helsinkiTomorrow = () => {
  const t = new Date(Date.now() + 86400000)
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Helsinki' }).format(t)
}
const shift = (d: string, k: number) => {
  const t = new Date(`${d}T12:00:00Z`)
  t.setUTCDate(t.getUTCDate() + k)
  return t.toISOString().slice(0, 10)
}
const fmt = (v: number | null | undefined, task: Task) =>
  v == null ? '–' : task === 'demand' ? Math.round(v).toLocaleString('fi-FI') : v.toFixed(2)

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
      aria-label={`Hourly forecast for ${f.delivery_day}: median line, shaded 10 to 90 percent range${f.fingrid_forecast ? ", and Fingrid's forecast" : ''}.`}>
      <line x1={pad} x2={W - 8} y1={H - 22} y2={H - 22} className="fan-axis" />
      <polygon points={band} className="fan-band" />
      {f.fingrid_forecast && <path d={path(f.fingrid_forecast)} className="fan-tso" />}
      <path d={path(f.naive)} className="fan-naive" />
      <path d={path(f.p50)} className="fan-p50" />
      {f.hours_local.map((h, i) => (i % 3 === 0 ? <text key={i} x={x(i)} y={H - 6} className="fan-tick" textAnchor="middle">{h}</text> : null))}
    </svg>
  )
}

export default function TomorrowView({ reducedMotion }: { reducedMotion: boolean }) {
  const [task, setTask] = useState<Task>('demand')
  const [day, setDay] = useState(() => {
    const q = new URLSearchParams(location.search).get('day')
    return q && /^\d{4}-\d{2}-\d{2}$/.test(q) ? q : helsinkiTomorrow()
  })
  const [f, setF] = useState<GridForecast | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const [hour, setHour] = useState(0)
  const [flat, setFlat] = useState(() => !('WebGLRenderingContext' in window))
  useEffect(() => {
    setErr(null)
    api.gridForecast(task, day).then((r) => {
      setF(r.payload)
      const p = r.payload.p50
      setHour(p.reduce<number>((b, v, j) => ((v ?? -1) > (p[b] ?? -1) ? j : b), 0)) // open on the peak hour
    }).catch((e) => { setErr(e); setF(null) })
  }, [task, day])
  const i = hour
  const rec = f?.test_record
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
      <header className="tomorrow-head">
        <h2>{task === 'demand' ? "Tomorrow's electricity demand in Finland" : "Tomorrow's rooftop solar surplus"}</h2>
        <p>{task === 'demand'
          ? 'Forecast at noon the day before, from weather forecasts and recent demand. Fingrid’s own forecast runs alongside.'
          : 'Energy that small-scale solar sites feed to the grid, per site. Forecast at noon the day before.'}</p>
      </header>
      <div className="showroom-tools">
        <button className="tok" onClick={() => setFlat(!flat)} aria-pressed={flat} aria-label={flat ? '3D view' : 'Flat view'}>{flat ? <Box size={16} /> : <MapIcon size={16} />}</button>
      </div>

      <aside className="receipt tomorrow-card" aria-label="Forecast for the selected hour">
        {err && <p className="warn" role="alert">{err.code === 'UNAVAILABLE' ? 'No trained model on this server yet.' : err.message}</p>}
        {f && (
          <>
            <h3>{f.delivery_day}, {f.hours_local[i]}</h3>
            <p className="total"><span>Most likely</span><b>{fmt(f.p50[i], task)} <small>{unit}</small></b></p>
            <dl className="lines">
              <dt>80 % range</dt><dd>{fmt(f.p10[i], task)}–{fmt(f.p90[i], task)}</dd>
              {f.fingrid_forecast && <><dt>Fingrid's forecast</dt><dd>{fmt(f.fingrid_forecast[i], task)}</dd></>}
              <dt>Same hour last week</dt><dd>{fmt(f.naive[i], task)}</dd>
              {f.drivers?.temp_c[i] != null && <><dt>Weather forecast</dt><dd>{f.drivers.temp_c[i]!.toFixed(0)} °C{task === 'solar' && f.drivers.ghi_wm2[i] != null ? ` · ${Math.round(f.drivers.ghi_wm2[i]!)} W/m²` : ''}</dd></>}
            </dl>
            {f.early && <p className="small">Issued before noon: inputs are as of now.</p>}
            {f.inputs_missing.length > 0 && <p className="small">Missing inputs: {f.inputs_missing.join(', ')}.</p>}
            {rec && lgbm && (
              <p className="stamp">Locked test {rec.test_period[0]} – {rec.test_period[1]}: average error {fmt(lgbm[1], task)} {unit}
                {rec.mae.fingrid_tso != null ? ` (Fingrid ${fmt(rec.mae.fingrid_tso, task)})` : rec.mae.naive != null ? ` (last-week baseline ${fmt(rec.mae.naive, task)})` : ''}
                {rec.coverage_80[lgbm[0]] != null ? `; the 80 % range held ${Math.round((rec.coverage_80[lgbm[0]] ?? 0) * 100)} % of the time` : ''}.</p>
            )}
            {!rec && <p className="small">This model has not been scored on the locked test yet.</p>}
          </>
        )}
      </aside>

      {flat && f && <section className="tomorrow-flat" aria-label="Forecast chart"><Fan f={f} />
        <table className="board"><thead><tr><th scope="col">Hour</th><th scope="col">Most likely</th><th scope="col">80 % range</th>{f.fingrid_forecast && <th scope="col">Fingrid</th>}</tr></thead>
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
          <output className="token-value">{day}</output>
          <span className="token-keys">
            <button aria-label="Previous day" onClick={() => setDay(shift(day, -1))}><ChevronLeft size={14} /></button>
            <button aria-label="Next day" onClick={() => setDay(shift(day, 1))} disabled={day >= helsinkiTomorrow()}><ChevronRight size={14} /></button>
          </span>
        </div>
        {f && (
          <div className="token wide hour-token" role="slider" tabIndex={0} aria-label="Hour of the day" aria-valuemin={0}
            aria-valuemax={f.hours_local.length - 1} aria-valuenow={hour} aria-valuetext={f.hours_local[hour]}
            onKeyDown={(e) => {
              if (e.key === 'ArrowRight' || e.key === 'ArrowUp') { e.preventDefault(); setHour(Math.min(f.hours_local.length - 1, hour + 1)) }
              if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') { e.preventDefault(); setHour(Math.max(0, hour - 1)) }
            }}>
            <span className="token-label">Hour</span>
            <output className="token-value">{f.hours_local[hour]}</output>
            <span className="token-keys">
              <button aria-label="Earlier hour" tabIndex={-1} onClick={() => setHour(Math.max(0, hour - 1))}><ChevronLeft size={14} /></button>
              <button aria-label="Later hour" tabIndex={-1} onClick={() => setHour(Math.min(f.hours_local.length - 1, hour + 1))}><ChevronRight size={14} /></button>
            </span>
          </div>
        )}
        <p className="legend-note">{flat ? 'Line: most likely. Band: 80 % range. Teal dashes: Fingrid. Grey dots: last week.' : 'Ridge: most likely. Mist: 80 % range. Power line: Fingrid. Heights start at zero. Move across the scene to change the hour.'}</p>
      </section>
    </div>
  )
}
