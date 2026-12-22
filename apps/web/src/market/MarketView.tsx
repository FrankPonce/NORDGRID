// Market surface: a flat map of Finland and its coupled neighbours on the navy table.
// Zone tint = published day-ahead price, arrows = measured interconnector flows (width ∝ MW, + = import into FI).
// Scenario tokens re-run the Finland dispatch model; results are always labelled "model".
import { Box, ChevronLeft, ChevronRight, Map as MapIcon, Minus, Pause, Play, Plus, RotateCcw } from 'lucide-react'
import { lazy, Suspense, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useState } from 'react'
import { api, ApiError, type HouseholdImpact, type MarketScene, type Profile, type SimResult } from '../api'
import { DemoData } from '../demo'
import { eur, fmtDate, num } from '../format'
import { C, MIX_COLOR, priceFill } from '../palette'
import { Track, type Mark } from '../components/Chrome'
import { Insight, mean, marketInsight, marketSplit } from '../insight'
import { LINKS, VIEW, ZONES, pathOf, project } from './geo'
import { askedDay, isComplete, startDay } from '../start'
import { EXAGGERATION, OUTLINES } from './terrain'

const Market3D = lazy(() => import('./Market3D'))

const MIX_LABEL: Record<string, string> = {
  nuclear: 'Nuclear', hydro: 'Hydro', wind: 'Wind', chp_district_heat: 'CHP, district heat', chp_industry: 'CHP, industry', reserve_small: 'Small-scale & reserve',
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
  const W = 268, H = 130, pad = 20
  const all = [...a, ...b]
  const lo = Math.min(0, ...all), hi = Math.max(...all, 1)
  const x = (i: number) => pad + (i / Math.max(1, a.length - 1)) * (W - pad * 2)
  const y = (v: number) => H - pad - ((v - lo) / (hi - lo)) * (H - pad * 2)
  const d = (s: number[]) => s.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="sim-chart" role="img" aria-label="Hourly Finnish price, base versus scenario (model)">
      <line x1={pad} x2={W - pad} y1={y(0)} y2={y(0)} stroke="rgba(150,190,220,.28)" />
      <path d={d(a)} fill="none" stroke="#93A5B5" strokeWidth={2} strokeDasharray="5 4" />
      <path d={d(b)} fill="none" stroke="#22E1CF" strokeWidth={2.5} />
      {[0, Math.floor(labels.length / 2), labels.length - 1].map((i) => (
        <text key={i} x={x(i)} y={H - 6} textAnchor="middle" className="sim-tick">{labels[i]}</text>
      ))}
      <text x={pad} y={14} className="sim-tick">{hi.toFixed(0)} €/MWh</text>
    </svg>
  )
}

type Scenario = { wind: number; nuclear: number; demand: number; transfer: number }
const ASIS: Scenario = { wind: 100, nuclear: 0, demand: 100, transfer: 100 }
const PRESETS: [string, Partial<Scenario>][] = [
  ['Calm day', { wind: 25 }], ['Lose 1,600 MW nuclear', { nuclear: 1600 }], ['Cold snap', { demand: 110 }], ['Twice the wind', { wind: 200 }],
]
const same = (a: Scenario, b: Scenario) => a.wind === b.wind && a.nuclear === b.nuclear && a.demand === b.demand && a.transfer === b.transfer
const describe = (s: Scenario) => [
  s.wind !== 100 && `wind at ${s.wind}%`, s.nuclear !== 0 && `${num(s.nuclear)} MW less nuclear`, s.demand !== 100 && `demand at ${s.demand}%`, s.transfer !== 100 && `transfer at ${s.transfer}%`,
].filter(Boolean).join(', ')
const moreOrLess = (v: number) => (Math.abs(v) < 0.005 ? 'costs this house the same' : <>costs this house <em>{eur(Math.abs(v))} {v > 0 ? 'more' : 'less'}</em></>)

export default function MarketView({ reducedMotion, profile, onScenario, onBrief }: { reducedMotion: boolean; profile: Partial<Profile>; onScenario: (on: boolean) => void; onBrief: () => void }) {
  const demo = useContext(DemoData)
  // ?day=YYYY-MM-DD opens a specific day (shareable; used by the browser tests), as on Home
  const [picked, setDay] = useState<string | null>(askedDay) // null until we know the last complete day
  const day = picked ?? yesterday()
  useEffect(() => { void startDay().then((d) => setDay((cur) => cur ?? d)) }, [])
  const [scene, setScene] = useState<MarketScene | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const [hour, setHour] = useState(17)
  const [playing, setPlaying] = useState(false)
  const [sc, setSc] = useState(ASIS)
  const [ran, setRan] = useState(ASIS)
  const [home, setHome] = useState<HouseholdImpact['household'] | null>(null)
  const [sim, setSim] = useState<SimResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [flat, setFlat] = useState(false)
  const [focus, setFocus] = useState<string | null>(null)
  const [resetKey, setResetKey] = useState(0)

  useEffect(() => {
    setScene(null); setSim(null); setHome(null); setErr(null)
    if (!picked) return
    let live = true
    api.marketScene(picked).then((r) => live && setScene(r.payload)).catch((e) => live && setErr(e))
    return () => { live = false }
  }, [picked])
  useEffect(() => {
    if (!playing || !scene) return
    const t = window.setInterval(() => setHour((h) => (h + 1) % scene.hours_utc.length), reducedMotion ? 1200 : 700)
    return () => window.clearInterval(t)
  }, [playing, scene, reducedMotion])

  // layout effect: the header must never say "Replay" in a frame that already shows simulated numbers
  useLayoutEffect(() => { onScenario(sim != null); return () => onScenario(false) }, [sim, onScenario])
  const profileKey = JSON.stringify(profile)
  const run = useCallback(async (v: Scenario) => {
    setBusy(true); setErr(null); setSc(v)
    try {
      const s = v.transfer / 100
      const body = { day, wind_scale: v.wind / 100, demand_scale: v.demand / 100, nuclear_outage_mw: v.nuclear, capacity_scale: { se1: s, se3: s, ee: s } }
      const [r, h] = await Promise.all([api.simulate(body), api.householdImpact({ ...body, profile: JSON.parse(profileKey) }).catch(() => null)])
      setSim(r.payload); setHome(h?.payload.household ?? null); setRan(v)
      // narrow windows stack the controls under the result: bring the result back into view
      if (window.innerWidth < 961) document.querySelector('.market .insight')?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' })
    } catch (e) { setErr(e as ApiError) } finally { setBusy(false) }
  }, [day, profileKey, reducedMotion])

  const split = useMemo(() => (scene ? marketSplit(scene) : null), [scene])
  const marks: Mark[] = split ? [...split.hours.map((i) => ({ from: i, to: i, kind: 'note' as const })),
    ...(split.widest != null ? [{ from: split.widest, to: split.widest, kind: 'key' as const }] : [])] : []

  const n = scene?.hours_utc.length ?? 24
  const short = (sim?.summary.unserved_mwh_scenario ?? 0) > 0
  const h = Math.min(hour, n - 1)
  const fi = scene?.zones.FI
  const mix = useMemo(() => (fi ? Object.entries(fi.mix_mw).map(([k, v]) => [k, v[h]] as [string, number | null]) : []), [fi, h])
  const mixTotal = mix.reduce((a, [, v]) => a + Math.max(0, v ?? 0), 0)
  const mixKnown = mix.length > 0 && mix.every(([, v]) => v != null)
  const complete = scene != null && isComplete(scene)
  const published = scene ? mean(scene.zones.FI.price) : null
  const changed = !same(sc, sim ? ran : ASIS)

  const ghost = sim ? sim.scenario_result.fi_price[Math.min(h, sim.scenario_result.fi_price.length - 1)] : undefined
  return (
    <div className="market">
      <Insight question="Why is electricity expensive, and what would change that?" insight={sim ? {
        headline: short
          ? <>With {describe(ran)}, <em className="bad">Finland runs short of power</em> in this model.</>
          : <>With {describe(ran)}, the modelled average price goes from {sim.summary.mean_price_base.toFixed(0)} to <em>{sim.summary.mean_price_scenario.toFixed(0)} €/MWh</em>{home ? <>, and the day {moreOrLess(home.change_eur.no_battery)}</> : null}.</>,
        detail: short ? [`${num(sim.summary.unserved_mwh_scenario)} MWh unserved`, 'prices sit at the model ceiling, so they are not a forecast'] : [`net import ${sim.summary.mean_net_import_change_mw >= 0 ? '+' : ''}${num(sim.summary.mean_net_import_change_mw)} MW`, `hours split from SE1: ${sim.summary.hours_decoupled_from_SE1_base} to ${sim.summary.hours_decoupled_from_SE1_scenario}`, ...(published != null ? [`published average that day ${published.toFixed(0)} €/MWh`] : [])],
      } : marketInsight(scene, h)} />
      <div className="view-tools">
        <a className="tok wide" href="#compare" aria-label="Compare scenarios">Compare<span className="long"> scenarios</span></a>
        <button className="tok wide" onClick={onBrief}>Market brief</button>
        {!flat && <button className="tok" onClick={() => { setFocus(null); setResetKey((k) => k + 1) }} aria-label="Reset the camera" title="Reset the camera"><RotateCcw size={15} /></button>}
        <button className="tok wide" onClick={() => setFlat(!flat)} aria-pressed={flat}>{flat ? <><Box size={15} /> Model</> : <><MapIcon size={15} /> Flat map</>}</button>
      </div>
      {!flat && scene && (
        <div className="stage">
          <Suspense fallback={<div className="stage-loading">Setting up the market…</div>}>
            <Market3D scene={scene} hour={h} ghostFi={ghost} baseFi={sim?.base.fi_price[Math.min(h, sim.base.fi_price.length - 1)]} focus={focus} onFocus={setFocus} reducedMotion={reducedMotion} resetKey={resetKey} />
          </Suspense>
        </div>
      )}
      {flat && <svg viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} className="map" role="img"
        aria-label={scene ? `Map, ${scene.hours_local[h]}: Finland ${fi?.price[h] ?? '?'} euros per megawatt-hour` : 'Market map'}>
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse" markerUnits="strokeWidth">
            <path d="M0,0 L10,5 L0,10 z" fill="context-stroke" />
          </marker>
          <filter id="paper" x="-5%" y="-5%" width="110%" height="110%"><feDropShadow dx="0" dy="6" stdDeviation="6" floodOpacity=".45" /></filter>
        </defs>
        {Object.entries(ZONES).map(([id, z]) => {
          const p = z.context ? null : scene?.zones[id]?.price[h]
          const [lx, ly] = project(z.label)
          return (
            <g key={id} filter="url(#paper)">
              <path d={pathOf(OUTLINES[id])} fill={z.context ? '#111922' : priceFill(p)} stroke={z.context ? '#22323F' : '#070B10'} strokeWidth={1.5} />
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
              <line x1={s[0]} y1={s[1]} x2={e[0]} y2={e[1]} stroke={imp ? C.amber : C.lilac} strokeWidth={w} strokeLinecap="round" markerEnd="url(#arrow)"
                className={reducedMotion ? '' : 'flow'} opacity={0.9} />
              <text x={mid[0]} y={mid[1] - w - 6} textAnchor="middle" className="flow-label">{num(Math.abs(f))} MW</text>
            </g>
          )
        })}
        <text x={VIEW.w - 24} y={VIEW.h - 20} textAnchor="end" className="map-note">Coastlines: NOAA ETOPO 2022. Land borders simplified.</text>
      </svg>}

      <aside className="receipt market-card" aria-label="Finland at this hour">
        <header>
          <h2>Finland, {scene ? scene.hours_local[h] : '…'}</h2>
          <p>{fmtDate(day)} · {demo ? 'synthetic prices and flows' : 'published prices, measured flows'}</p>
        </header>
        {err && <p className="warn" role="alert">{err.message}{err.nextStep ? ` ${err.nextStep}` : ''}</p>}
        {sim && (
          <div className="sim-result">
            <h3>Scenario (model)</h3>
            <p className="total"><span>Average Finnish price</span><b>{sim.summary.mean_price_base.toFixed(1)} → {sim.summary.mean_price_scenario.toFixed(1)}</b></p>
            {home && !short && (
              <dl className="lines impact">
                <dt>This house, no battery</dt><dd>{eur(home.base_cost_eur.no_battery)} → {eur(home.scenario_cost_eur.no_battery)}</dd>
                {home.base_cost_eur.optimised != null && <><dt>With its battery</dt><dd>{eur(home.base_cost_eur.optimised)} → {eur(home.scenario_cost_eur.optimised ?? 0)}</dd></>}
              </dl>
            )}
            {home && short && <p className="fine">No household cost is shown: it would only reflect the ceiling price.</p>}
            {home && !short && home.change_eur.no_battery < 0 && sim.summary.mean_price_change > 0 && <p className="fine">Its cost falls although prices rise, because it sells solar power in the dearer hours.</p>}
            {home && !short && home.change_eur.no_battery > 0 && sim.summary.mean_price_change < 0 && <p className="fine">Its cost rises although prices fall, because the solar power it sells earns less.</p>}
            <Lines a={sim.base.fi_price} b={sim.scenario_result.fi_price} labels={scene?.hours_local ?? []} />
            <p className="small">The teal outline on Finland shows the scenario price for this hour. Dashed: the model without the change. Solid: with it.{published != null && ` The published average was ${published.toFixed(1)} €/MWh, so read the change, not the level: the model runs ${Math.abs(sim.summary.mean_price_base - published).toFixed(1)} ${sim.summary.mean_price_base >= published ? 'above' : 'below'} it on this day.`} Hours separated from SE1: {sim.summary.hours_decoupled_from_SE1_base} → {sim.summary.hours_decoupled_from_SE1_scenario}. Net import change {sim.summary.mean_net_import_change_mw >= 0 ? '+' : ''}{sim.summary.mean_net_import_change_mw.toFixed(0)} MW.</p>
            {sim.summary.unserved_mwh_scenario > 0 && <p className="warn">The model runs out of supply ({sim.summary.unserved_mwh_scenario.toFixed(0)} MWh). Reserves are not modelled: read this as "very tight", not as a price.</p>}
            <p className="fine">Neighbour prices are held fixed, so only Finland's response is modelled. The house is the one on the Household screen, paying published prices plus the model's change.</p>
          </div>
        )}
        {fi && (
          <>
            <p className="total"><span>Day-ahead price</span><b>{fi.price[h]?.toFixed(1) ?? '–'} €</b></p>
            <dl className="lines">
              <dt>Model reconstruction</dt><dd>{fi.model_price[h] == null ? 'no data' : `${fi.model_price[h]!.toFixed(1)} €/MWh`}</dd>
              <dt>Demand</dt><dd>{fi.demand_mw[h] == null ? 'no data' : `${num(fi.demand_mw[h]!)} MW`}</dd>
              {Object.entries(scene!.flows_mw).map(([z, v]) => (
                <div key={z}><dt>{v[h] == null ? 'Flow with' : v[h]! >= 0 ? 'Import from' : 'Export to'} {z}</dt><dd>{v[h] == null ? 'no data' : `${num(Math.abs(v[h]!))} MW`}</dd></div>
              ))}
            </dl>
            {mixTotal > 0 && <><div className="mix" role="img" aria-label={`Generation mix: ${mix.map(([k, v]) => `${MIX_LABEL[k]} ${v == null ? 'no data' : `${v.toFixed(0)} MW`}`).join(', ')}`}>
              {mix.map(([k, v]) => (
                <span key={k} style={{ flexGrow: Math.max(0, v ?? 0), background: MIX_COLOR[k] }} title={`${MIX_LABEL[k]} ${v == null ? 'no data' : `${v.toFixed(0)} MW`}`} />
              ))}
            </div>
            <ul className="mix-key">
              {mix.map(([k, v]) => <li key={k}><i style={{ background: MIX_COLOR[k] }} />{MIX_LABEL[k]} <b>{v == null ? 'no data' : num(v)}</b></li>)}
            </ul></>}
            <p className="fine">{mixKnown ? `Generation ${num(mixTotal)} MW.` : 'Generation data for this hour is incomplete.'} Click a zone to fly to it. Model = simplified marginal-cost reconstruction (ADR-0007), not the market algorithm.</p>
          </>
        )}
      </aside>

      <section className="tray" aria-label="Scenario parts">
        <div className="token day wide" role="group" aria-label="Day">
          <span className="token-label">Day</span>
          <output className="token-value">{fmtDate(day)}</output>
          <span className="token-keys">
            <button aria-label="Previous day" onClick={() => setDay(shift(day, -1))}><ChevronLeft size={14} /></button>
            <button aria-label="Next day" onClick={() => setDay(shift(day, 1))} disabled={day >= yesterday()}><ChevronRight size={14} /></button>
          </span>
        </div>
        <Token label="Wind" value={`${sc.wind}`} unit="%" onLess={() => setSc({ ...sc, wind: Math.max(0, sc.wind - 25) })} onMore={() => setSc({ ...sc, wind: Math.min(200, sc.wind + 25) })} />
        <Token label="Nuclear outage" value={`${sc.nuclear}`} unit="MW" onLess={() => setSc({ ...sc, nuclear: Math.max(0, sc.nuclear - 400) })} onMore={() => setSc({ ...sc, nuclear: Math.min(4400, sc.nuclear + 400) })} />
        <Token label="Demand" value={`${sc.demand}`} unit="%" onLess={() => setSc({ ...sc, demand: Math.max(80, sc.demand - 5) })} onMore={() => setSc({ ...sc, demand: Math.min(120, sc.demand + 5) })} />
        <details className="more">
          <summary><ChevronRight size={14} className="chev" aria-hidden="true" />More settings</summary>
        <Token label="Transfer" value={`${sc.transfer}`} unit="%" onLess={() => setSc({ ...sc, transfer: Math.max(0, sc.transfer - 25) })} onMore={() => setSc({ ...sc, transfer: Math.min(150, sc.transfer + 25) })} />
        </details>
        {scene && !complete && <p className="warn wide-note">Grid data for this day is incomplete, so scenarios cannot run. Pick an earlier day.</p>}
        <div className="presets" role="group" aria-label="Try a scenario">
          <span>What if?</span>
          {PRESETS.map(([label, p]) => <button key={label} aria-pressed={sim != null && same(ran, { ...ASIS, ...p })} disabled={busy || !complete} onClick={() => void run({ ...ASIS, ...p })}>{label}</button>)}
          {sim && <button onClick={() => { setSim(null); setHome(null); setSc(ASIS) }}>{demo ? 'Reset' : 'Back to the real day'}</button>}
        </div>
        <button className="solve" onClick={() => void run(sc)} disabled={busy || !changed || !complete}>{busy ? 'Running the model…' : changed ? 'Run this scenario' : 'Change a part to run a scenario'}</button>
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
        <Track n={n} value={h} marks={marks} onPick={setHour} label={split && scene
          ? split.widest != null ? `Day timeline: Finland splits from SE1 in ${split.hours.length} hours, widest at ${scene.hours_local[split.widest]}` : 'Day timeline: no price split with SE1'
          : 'Day timeline'} />
        <p className="dial-key" aria-hidden="true">
          <span><i className="k-note" /> split from SE1</span><span><i className="k-key" /> widest split</span>
          <span className="legend-title">Light = price. Real terrain, heights ×{EXAGGERATION}:</span><span><i style={{ background: priceFill(0) }} /> cheap</span><span><i style={{ background: priceFill(60) }} /> 60 €</span><span><i style={{ background: priceFill(120) }} /> 120 €</span>
          <span><i style={{ background: priceFill(200) }} /> 200 €+</span><span><i style={{ background: priceFill(-1) }} /> negative</span>
        </p>
      </section>
    </div>
  )
}
