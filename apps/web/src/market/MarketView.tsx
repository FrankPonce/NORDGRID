// Market surface: a schematic paper map of Finland and its coupled neighbours on the navy table.
// Zone tint = published day-ahead price, arrows = measured interconnector flows (width ∝ MW, + = import into FI).
// Scenario tokens re-run the Finland dispatch model; results are always labelled "model".
import { Box, ChevronLeft, ChevronRight, Map as MapIcon, Minus, Pause, Play, Plus, RotateCcw } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type MarketScene, type SimResult } from '../api'
import { priceFill } from '../palette'
import { LINKS, VIEW, ZONES, pathOf, project } from './geo'

const Market3D = lazy(() => import('./Market3D'))

const MIX_LABEL: Record<string, string> = {
  nuclear: 'Nuclear', hydro: 'Hydro', wind: 'Wind', chp_district_heat: 'CHP, district heat', chp_industry: 'CHP, industry', reserve_small: 'Small-scale & reserve',
}
const MIX_COLOR: Record<string, string> = {
  nuclear: '#C9D6E8', hydro: '#5B9BD5', wind: '#22E1CF', chp_district_heat: '#F0A43A', chp_industry: '#C98A3A', reserve_small: '#8F9AA8',
}


function yesterday(): string {
  const t = new Date(Date.now() - 86400000)
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Helsinki' }).format(t)
}

function shift(ymd: string, n: number) {
  const t = new Date(`${ymd}T12:00:00Z`)
  t.setUTCDate(t.getUTCDate() + n)
  return t.toISOString().slice(0, 10)
}

function Token({ label, value, unit, onLess, onMore }: { label: string; value: string; unit?: string; onLess: () => void; onMore: () => void }) {
  return (
    <div className="token" role="group" aria-label={label}>
      <span className="token-label">{label}</span>
      <output className="token-value">{value}{unit && <small>{unit}</small>}</output>
      <span className="token-keys">
        <button onClick={onLess} aria-label={`Less ${label.toLowerCase()}`}><Minus size={13} strokeWidth={2.4} /></button>
        <button onClick={onMore} aria-label={`More ${label.toLowerCase()}`}><Plus size={13} strokeWidth={2.4} /></button>
      </span>
    </div>
  )
}

function Lines({ a, b, labels }: { a: number[]; b: number[]; labels: string[] }) {
  const W = 520, H = 150, pad = 26
  const all = [...a, ...b]
  const lo = Math.min(0, ...all), hi = Math.max(...all, 1)
  const x = (i: number) => pad + (i / Math.max(1, a.length - 1)) * (W - pad * 2)
  const y = (v: number) => H - pad - ((v - lo) / (hi - lo)) * (H - pad * 2)
  const d = (s: number[]) => s.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="sim-chart" role="img" aria-label="Hourly Finnish price, base versus scenario (model)">
      <line x1={pad} x2={W - pad} y1={y(0)} y2={y(0)} stroke="rgba(18,32,47,.25)" />
      <path d={d(a)} fill="none" stroke="#4B5868" strokeWidth={2} strokeDasharray="5 4" />
      <path d={d(b)} fill="none" stroke="#0B7D73" strokeWidth={2.5} />
      {[0, Math.floor(labels.length / 2), labels.length - 1].map((i) => (
        <text key={i} x={x(i)} y={H - 6} textAnchor="middle" className="sim-tick">{labels[i]}</text>
      ))}
      <text x={pad} y={14} className="sim-tick">{hi.toFixed(0)} €/MWh</text>
    </svg>
  )
}

export default function MarketView({ reducedMotion }: { reducedMotion: boolean }) {
  // ?day=YYYY-MM-DD opens a specific day (shareable; used by the browser tests), as on Home
  const [day, setDay] = useState(() => {
    const q = new URLSearchParams(location.search).get('day')
    return q && /^\d{4}-\d{2}-\d{2}$/.test(q) ? q : yesterday()
  })
  const [scene, setScene] = useState<MarketScene | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const [hour, setHour] = useState(17)
  const [playing, setPlaying] = useState(false)
  const [sc, setSc] = useState({ wind: 100, nuclear: 0, demand: 100, transfer: 100 })
  const [sim, setSim] = useState<SimResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [flat, setFlat] = useState(false)
  const [focus, setFocus] = useState<string | null>(null)
  const [resetKey, setResetKey] = useState(0)

  useEffect(() => {
    setScene(null); setSim(null); setErr(null)
    api.marketScene(day).then((r) => setScene(r.payload)).catch((e) => setErr(e))
  }, [day])
  useEffect(() => {
    if (!playing || !scene) return
    const t = window.setInterval(() => setHour((h) => (h + 1) % scene.hours_utc.length), reducedMotion ? 1200 : 700)
    return () => window.clearInterval(t)
  }, [playing, scene, reducedMotion])

  const run = useCallback(async () => {
    setBusy(true); setErr(null)
    try {
      const s = sc.transfer / 100
      const r = await api.simulate({ day, wind_scale: sc.wind / 100, demand_scale: sc.demand / 100, nuclear_outage_mw: sc.nuclear,
        capacity_scale: { se1: s, se3: s, ee: s } })
      setSim(r.payload)
    } catch (e) { setErr(e as ApiError) } finally { setBusy(false) }
  }, [day, sc])

  const n = scene?.hours_utc.length ?? 24
  const h = Math.min(hour, n - 1)
  const fi = scene?.zones.FI
  const mix = useMemo(() => (fi ? Object.entries(fi.mix_mw).map(([k, v]) => [k, v[h] ?? 0] as [string, number]) : []), [fi, h])
  const mixTotal = mix.reduce((a, [, v]) => a + Math.max(0, v), 0)
  const changed = sc.wind !== 100 || sc.nuclear !== 0 || sc.demand !== 100 || sc.transfer !== 100

  const ghost = sim ? sim.scenario_result.fi_price[Math.min(h, sim.scenario_result.fi_price.length - 1)] : undefined
  return (
    <div className="market">
      <div className="view-tools">
        {!flat && <button className="tok" onClick={() => { setFocus(null); setResetKey((k) => k + 1) }} aria-label="Reset the camera" title="Reset the camera"><RotateCcw size={15} /></button>}
        <button className="tok wide" onClick={() => setFlat(!flat)} aria-pressed={flat}>{flat ? <><Box size={15} /> Maquette</> : <><MapIcon size={15} /> Flat map</>}</button>
      </div>
      {!flat && scene && (
        <div className="stage">
          <Suspense fallback={<div className="stage-loading">Setting up the market…</div>}>
            <Market3D scene={scene} hour={h} ghostFi={ghost} focus={focus} onFocus={setFocus} reducedMotion={reducedMotion} resetKey={resetKey} />
          </Suspense>
        </div>
      )}
      {flat && <svg viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} className="map" role="img"
        aria-label={scene ? `Schematic map, ${scene.hours_local[h]}: Finland ${fi?.price[h] ?? '?'} euros per megawatt-hour` : 'Schematic market map'}>
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" fill="#22E1CF" />
          </marker>
          <filter id="paper" x="-5%" y="-5%" width="110%" height="110%"><feDropShadow dx="0" dy="6" stdDeviation="6" floodOpacity=".45" /></filter>
        </defs>
        {Object.entries(ZONES).map(([id, z]) => {
          const p = z.context ? null : scene?.zones[id]?.price[h]
          const [lx, ly] = project(z.label)
          return (
            <g key={id} filter="url(#paper)">
              <path d={pathOf(z.ring)} fill={z.context ? '#1C2E42' : priceFill(p)} stroke={z.context ? '#2E4258' : '#12202F'} strokeWidth={1.5} />
              <text x={lx} y={ly} textAnchor="middle" className={`zone-label${z.context ? ' ctx' : ''}`}>{z.name}</text>
              {!z.context && <text x={lx} y={ly + 30} textAnchor="middle" className="zone-price">{p == null ? '–' : `${p.toFixed(1)} €`}</text>}
            </g>
          )
        })}
        {scene && Object.entries(LINKS).map(([z, l]) => {
          const f = scene.flows_mw[z]?.[h]
          if (f == null) return null
          const [a, b] = [project(l.from), project(l.to)]
          const imp = f >= 0
          const [s, e] = imp ? [b, a] : [a, b]
          const w = 2 + Math.min(14, Math.abs(f) / 150)
          const mid = [(s[0] + e[0]) / 2, (s[1] + e[1]) / 2]
          return (
            <g key={z}>
              <line x1={s[0]} y1={s[1]} x2={e[0]} y2={e[1]} stroke="#22E1CF" strokeWidth={w} strokeLinecap="round" markerEnd="url(#arrow)"
                className={reducedMotion ? '' : 'flow'} opacity={0.9} />
              <text x={mid[0]} y={mid[1] - w - 6} textAnchor="middle" className="flow-label">{Math.abs(f).toFixed(0)} MW</text>
            </g>
          )
        })}
        <text x={VIEW.w - 24} y={VIEW.h - 20} textAnchor="end" className="map-note">Schematic, not to scale. Flows measured by Fingrid.</text>
      </svg>}

      <aside className="receipt market-card" aria-label="Finland at this hour">
        <header>
          <h2>Finland, {scene ? scene.hours_local[h] : '…'}</h2>
          <p>{day} · published prices, measured flows</p>
        </header>
        {err && <p className="warn" role="alert">{err.message}{err.nextStep ? ` ${err.nextStep}` : ''}</p>}
        {fi && (
          <>
            <p className="total"><span>Day-ahead price</span><b>{fi.price[h]?.toFixed(1) ?? '–'} €</b></p>
            <dl className="lines">
              <dt>Model reconstruction</dt><dd>{fi.model_price[h]?.toFixed(1) ?? '–'} €/MWh</dd>
              <dt>Demand</dt><dd>{fi.demand_mw[h]?.toFixed(0) ?? '–'} MW</dd>
              {flat && Object.entries(scene!.flows_mw).map(([z, v]) => (
                <div key={z}><dt>{(v[h] ?? 0) >= 0 ? 'Import from' : 'Export to'} {z}</dt><dd>{Math.abs(v[h] ?? 0).toFixed(0)} MW</dd></div>
              ))}
            </dl>
            {flat && <><div className="mix" role="img" aria-label={`Generation mix: ${mix.map(([k, v]) => `${MIX_LABEL[k]} ${v.toFixed(0)} MW`).join(', ')}`}>
              {mix.map(([k, v]) => (
                <span key={k} style={{ flexGrow: Math.max(0, v), background: MIX_COLOR[k] }} title={`${MIX_LABEL[k]} ${v.toFixed(0)} MW`} />
              ))}
            </div>
            <ul className="mix-key">
              {mix.map(([k, v]) => <li key={k}><i style={{ background: MIX_COLOR[k] }} />{MIX_LABEL[k]} <b>{v.toFixed(0)}</b></li>)}
            </ul></>}
            <p className="fine">Generation {mixTotal.toFixed(0)} MW. Click a zone to fly to it. Model = simplified marginal-cost reconstruction (ADR-0007), not the market algorithm.</p>
          </>
        )}
        {sim && (
          <div className="sim-result">
            <h3>Scenario (model)</h3>
            <p className="total"><span>Average Finnish price</span><b>{sim.summary.mean_price_base.toFixed(1)} → {sim.summary.mean_price_scenario.toFixed(1)}</b></p>
            <Lines a={sim.base.fi_price} b={sim.scenario_result.fi_price} labels={scene?.hours_local ?? []} />
            <p className="small">The teal outline on Finland shows the scenario price for this hour. Dashed: model base. Solid: scenario. Hours separated from SE1: {sim.summary.hours_decoupled_from_SE1_base} → {sim.summary.hours_decoupled_from_SE1_scenario}. Net import change {sim.summary.mean_net_import_change_mw >= 0 ? '+' : ''}{sim.summary.mean_net_import_change_mw.toFixed(0)} MW.</p>
            {sim.summary.unserved_mwh_scenario > 0 && <p className="warn">The model runs out of supply ({sim.summary.unserved_mwh_scenario.toFixed(0)} MWh). Reserves are not modelled: read this as "very tight", not as a price.</p>}
            <p className="fine">Neighbour prices are held fixed, so only Finland's response is modelled.</p>
          </div>
        )}
      </aside>

      <section className="tray" aria-label="Scenario parts">
        <div className="token day wide" role="group" aria-label="Day">
          <span className="token-label">Day</span>
          <output className="token-value">{day}</output>
          <span className="token-keys">
            <button aria-label="Previous day" onClick={() => setDay(shift(day, -1))}><ChevronLeft size={14} /></button>
            <button aria-label="Next day" onClick={() => setDay(shift(day, 1))} disabled={day >= yesterday()}><ChevronRight size={14} /></button>
          </span>
        </div>
        <Token label="Wind" value={`${sc.wind}`} unit="%" onLess={() => setSc({ ...sc, wind: Math.max(0, sc.wind - 25) })} onMore={() => setSc({ ...sc, wind: Math.min(200, sc.wind + 25) })} />
        <Token label="Nuclear outage" value={`${sc.nuclear}`} unit="MW" onLess={() => setSc({ ...sc, nuclear: Math.max(0, sc.nuclear - 400) })} onMore={() => setSc({ ...sc, nuclear: Math.min(4400, sc.nuclear + 400) })} />
        <Token label="Demand" value={`${sc.demand}`} unit="%" onLess={() => setSc({ ...sc, demand: Math.max(80, sc.demand - 5) })} onMore={() => setSc({ ...sc, demand: Math.min(120, sc.demand + 5) })} />
        <Token label="Transfer" value={`${sc.transfer}`} unit="%" onLess={() => setSc({ ...sc, transfer: Math.max(0, sc.transfer - 25) })} onMore={() => setSc({ ...sc, transfer: Math.min(150, sc.transfer + 25) })} />
        <button className="solve" onClick={run} disabled={busy || !changed || !scene}>{busy ? 'Running the model…' : changed ? 'Run this scenario' : 'Change a part to run a scenario'}</button>
      </section>

      <section className="clock" aria-label="Hour of the day">
        <button className="tok big" onClick={() => setPlaying(!playing)} aria-label={playing ? 'Pause the day' : 'Play the day'}>{playing ? <Pause size={17} /> : <Play size={17} />}</button>
        <button className="tok" onClick={() => setHour((h - 1 + n) % n)} aria-label="Previous hour"><ChevronLeft size={16} /></button>
        <div className="clock-face" role="slider" tabIndex={0} aria-label="Hour of the day" aria-valuemin={0} aria-valuemax={n - 1} aria-valuenow={h}
          aria-valuetext={scene ? `${scene.hours_local[h]}, Finland ${fi?.price[h] ?? '?'} euros per megawatt-hour` : ''}
          onKeyDown={(e) => { const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (k) { e.preventDefault(); setHour((h + k + n) % n) } }}>
          <span className="clock-time">{scene ? scene.hours_local[h] : '--:--'}</span>
          <span className="clock-sub">Helsinki time</span>
        </div>
        <button className="tok" onClick={() => setHour((h + 1) % n)} aria-label="Next hour"><ChevronRight size={16} /></button>
        <p className="dial-key" aria-hidden="true">
          <span className="legend-title">Wall colour &amp; height = price</span><span><i style={{ background: priceFill(0) }} /> cheap</span><span><i style={{ background: priceFill(60) }} /> 60 €</span><span><i style={{ background: priceFill(120) }} /> 120 €</span>
          <span><i style={{ background: priceFill(200) }} /> 200 €+</span><span><i style={{ background: '#B39DF5' }} /> negative</span>
        </p>
      </section>
    </div>
  )
}
