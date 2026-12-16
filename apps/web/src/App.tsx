import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type OptimiseResult, type Profile, type SceneManifest } from './api'
import { DayResult, Inspector, Invest, Lab, Setup, type Draft } from './components/Panels'
import Timeline from './components/Timeline'
import TwoD from './components/TwoD'
import { helsinkiToday } from './format'
import type { AssetId } from './scene/HouseScene'

const HouseScene = lazy(() => import('./scene/HouseScene'))

const DEFAULT: Draft = { day: '', capacity: 10, power: 5, solar: 6, annual: 6000, heating: 'none', reserve: 1 }

function webglOk(): boolean {
  try {
    const c = document.createElement('canvas')
    return !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch { return false }
}

function toProfile(d: Draft): Partial<Profile> {
  return {
    consumption: { annual_kwh: d.annual, heating: d.heating, source: 'synthetic' },
    solar: { capacity_kwp: d.solar, tilt_deg: 35, azimuth_deg: 180 },
    battery: d.capacity > 0 ? {
      capacity_kwh: d.capacity, max_charge_kw: d.power, max_discharge_kw: d.power, reserve_kwh: Math.min(d.reserve, d.capacity),
      eta_charge: 0.95, eta_discharge: 0.95, wear_eur_per_kwh: 0.03, allow_grid_charging: true, allow_export_from_battery: false,
    } : null,
  }
}

function yesterday(): string {
  const t = new Date(`${helsinkiToday()}T12:00:00Z`)
  t.setUTCDate(t.getUTCDate() - 1)
  return t.toISOString().slice(0, 10)
}

export default function App() {
  const reducedMotion = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches, [])
  const [gl] = useState(webglOk)
  const [twoD, setTwoD] = useState(!gl)
  const [draft, setDraft] = useState<Draft>({ ...DEFAULT, day: yesterday() })
  const [applied, setApplied] = useState<Draft | null>(null)
  const [scene, setScene] = useState<SceneManifest | null>(null)
  const [run, setRun] = useState<OptimiseResult | null>(null)
  const [meta, setMeta] = useState<{ warnings: string[]; sources: { name: string; redistribution: string }[]; stale: boolean } | null>(null)
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [selected, setSelected] = useState<AssetId | null>('battery')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [sheet, setSheet] = useState<'invest' | 'lab' | null>(null)
  const [resetKey, setResetKey] = useState(0)
  const [range, setRange] = useState({ min: '2023-01-01', max: helsinkiToday() })

  const stale = !applied || JSON.stringify(applied) !== JSON.stringify(draft)

  const accept = useCallback((r: { payload: OptimiseResult; warnings: string[]; sources: { name: string; redistribution: string }[]; freshness: Record<string, unknown> }, d: Draft) => {
    setRun(r.payload)
    if (r.payload.scene) setScene(r.payload.scene)
    setMeta({ warnings: r.warnings, sources: r.sources, stale: !!r.freshness?.stale })
    setApplied(d)
    setIndex((i) => Math.min(i, r.payload.intervals.length - 1))
  }, [])

  const simulate = useCallback(async () => {
    setBusy(true); setError(null); setPlaying(false)
    const d = draft
    try {
      let m = scene
      if (!m) {
        accept(await api.createScene(toProfile(d), d.day), d)
        return
      }
      // structured scene operations, exactly as an agent would issue them
      const p = toProfile(d)
      const prev = applied ? toProfile(applied) : null
      const ops: [string, object | null][] = []
      if (!prev || JSON.stringify(prev.consumption) !== JSON.stringify(p.consumption)) ops.push(['house', p.consumption!])
      if (!prev || JSON.stringify(prev.solar) !== JSON.stringify(p.solar)) ops.push(['solar', p.solar!])
      if (!prev || JSON.stringify(prev.battery) !== JSON.stringify(p.battery)) ops.push(['battery', p.battery ?? null])
      for (const [asset, params] of ops) m = (await api.configureAsset(m.scene_id, asset, params, m.revision)).payload.scene
      accept(await api.runScene(m.scene_id, d.day), d)
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError('UNAVAILABLE', String(e)))
    } finally { setBusy(false) }
  }, [draft, scene, applied, accept])

  useEffect(() => {
    api.health().then((h) => {
      const f = h.price_freshness
      if (f?.first_interval_start_utc) setRange({ min: f.first_interval_start_utc.slice(0, 10), max: (f.last_interval_end_utc as string).slice(0, 10) })
    }).catch(() => {})
    simulate()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const onIndex = useCallback((i: number) => {
    if (!run) return
    setIndex((cur) => (i === -1 ? (cur + 1) % run.intervals.length : i))
  }, [run])

  const iv = run?.intervals[index]
  const internalOnly = meta?.sources.some((s) => s.redistribution === 'internal_only')

  return (
    <div className={`app${twoD ? ' mode-2d' : ''}`}>
      {gl && run && iv && (
        // kept mounted (hidden + paused) in 2D mode: unmounting WebGL + HTML labels mid-render throws
        <div className="stage" hidden={twoD} aria-hidden={twoD}>
          <Suspense fallback={<div className="stage-loading">Building the scene…</div>}>
            <HouseScene iv={iv} profile={run.profile} selected={selected} onSelect={setSelected} reducedMotion={reducedMotion}
              resetKey={resetKey} paused={twoD} />
          </Suspense>
        </div>
      )}

      <header className="topbar panel">
        <span className="wordmark" aria-label="NORDGRID">NORDGRID</span>
        <nav aria-label="Surfaces">
          <button className="navbtn" disabled title="Market network: in development (P1)">Market</button>
          <button className="navbtn on" aria-current="page">Home</button>
          <button className="navbtn" disabled title="Community: planned (P3)">Community</button>
          <button className="navbtn" onClick={() => setSheet('lab')}>Lab</button>
        </nav>
        <div className="modes" role="group" aria-label="Data mode">
          <button className="mode" disabled title="No household telemetry is connected. Nothing here is a live measurement.">Live</button>
          <button className="mode" disabled title="Price forecasts are being collected and scored in the Lab. Forecast-driven schedules unlock once they have a track record.">Forecast</button>
          <button className="mode on" aria-pressed="true">Simulate</button>
        </div>
        <div className="tools">
          <button className="btn ghost" onClick={() => setSheet('invest')}>Should I buy a battery?</button>
          {!twoD && <button className="btn ghost" onClick={() => setResetKey((k) => k + 1)}>Reset view</button>}
          <button className="btn ghost" onClick={() => setTwoD(!twoD)} disabled={!gl && twoD} aria-pressed={twoD}>{twoD ? '3D view' : '2D view'}</button>
        </div>
      </header>

      <div className="left">
        <Setup draft={draft} setDraft={setDraft} stale={stale} busy={busy} onRun={simulate} minDay={range.min} maxDay={range.max} />
        <p className="status-strip" role="note">
          <b>Simulated.</b> Real prices, synthetic household.
          {internalOnly && ' Price data licensed for private use only.'}
          {meta?.stale && ' Latest prices not yet archived.'}
        </p>
      </div>

      {error && (
        <div className="panel error" role="alert">
          <b>{error.message}</b>
          {error.nextStep && <p>{error.nextStep}</p>}
        </div>
      )}

      {run && (
        <div className="right">
          <DayResult run={run} stale={stale} />
          {!twoD && <Inspector run={run} index={index} selected={selected} onSelect={setSelected} />}
        </div>
      )}

      {twoD && run && <TwoD run={run} index={index} onIndex={setIndex} />}

      {run && (
        <Timeline intervals={run.intervals} capacity={run.profile.battery?.capacity_kwh ?? 0} index={index} onIndex={onIndex}
          playing={playing} onPlaying={setPlaying} reducedMotion={reducedMotion} />
      )}

      {!run && !error && <div className="boot">Solving the first schedule…</div>}

      {sheet === 'invest' && <Invest profile={toProfile(draft)} onClose={() => setSheet(null)} />}
      {sheet === 'lab' && <Lab onClose={() => setSheet(null)} />}
    </div>
  )
}
