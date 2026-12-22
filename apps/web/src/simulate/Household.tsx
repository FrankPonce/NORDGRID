// The household scale: one house, solved for the shared day under the shared market. It is mounted once and hidden on other
// scales, because removing a WebGL scene that holds HTML labels mid-render throws.
import { Box, RotateCcw, Rows3 } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, type OptimiseResult, type Profile, type SceneManifest } from '../api'
import { HouseClock, PartsTray, Receipt, type Draft } from '../components/Chrome'
import TwoD from '../components/TwoD'
import { toMarket, useExperiment } from '../experiment'
import { homeInsight, Insight } from '../insight'
import type { AssetId } from '../scene/HouseScene'
import { Withheld } from './ScaleBar'

const HouseScene = lazy(() => import('../scene/HouseScene'))

export function toProfile(d: Draft): Partial<Profile> {
  return {
    consumption: { annual_kwh: d.annual, heating: d.heating, source: 'synthetic' },
    solar: { capacity_kwp: d.solar, tilt_deg: 35, azimuth_deg: 180 },
    battery: d.capacity > 0 ? {
      capacity_kwh: d.capacity, max_charge_kw: d.power, max_discharge_kw: d.power, reserve_kwh: Math.min(d.reserve, d.capacity),
      eta_charge: 0.95, eta_discharge: 0.95, wear_eur_per_kwh: 0.03, allow_grid_charging: true, allow_export_from_battery: false,
    } : null,
  }
}

/** What a run answers: which day, under which market, for which house. */
type Asked = { when: string; draft: string }

export default function Household({ active, gl, draft, setDraft, reducedMotion, range, onReset, onVerdict }: {
  active: boolean; gl: boolean; draft: Draft; setDraft: (d: Draft) => void; reducedMotion: boolean; range: { min: string; max: string }; onReset: () => void; onVerdict: () => void
}) {
  const x = useExperiment()
  const [twoD, setTwoD] = useState(!gl)
  const [scene, setScene] = useState<SceneManifest | null>(null)
  const [run, setRun] = useState<OptimiseResult | null>(null)
  const [solved, setSolved] = useState<Asked | null>(null)
  const [tried, setTried] = useState('') // the last question put to the solver, so that a refusal is not asked again in a loop
  const [selected, setSelected] = useState<AssetId | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [resetKey, setResetKey] = useState(0)

  const when = JSON.stringify([x.day, x.changed ? x.scenario : null])
  const parts = JSON.stringify(draft)
  const stale = !solved || solved.draft !== parts
  const current = solved?.when === when // false while another day or scenario is being solved: the old numbers are not its answer
  const n = run?.intervals.length ?? 96
  const index = Math.min(x.at, n - 1)

  const last = useRef(0)
  const solve = useCallback(async () => {
    if (!x.day) return
    const mine = ++last.current // only the newest question may answer
    const d = draft, day = x.day, ms = x.changed ? toMarket(x.scenario) : null, asked = { when, draft: JSON.stringify(d) }
    const accept = (p: OptimiseResult) => {
      if (mine !== last.current) return
      setRun(p); setSolved(asked)
      if (p.scene) setScene(p.scene)
    }
    setTried(asked.when + asked.draft); setBusy(true); setError(null)
    try {
      let m = scene
      if (!m) { accept((await api.createScene(toProfile(d), day, ms)).payload); return }
      // structured scene operations, exactly as an agent would issue them
      const p = toProfile(d), prev = solved ? toProfile(JSON.parse(solved.draft)) : null
      const ops: [string, object | null][] = []
      if (JSON.stringify(prev?.consumption) !== JSON.stringify(p.consumption)) ops.push(['house', p.consumption!])
      if (JSON.stringify(prev?.solar) !== JSON.stringify(p.solar)) ops.push(['solar', p.solar!])
      if (JSON.stringify(prev?.battery) !== JSON.stringify(p.battery)) ops.push(['battery', p.battery ?? null])
      try {
        for (const [asset, params] of ops) m = (await api.configureAsset(m.scene_id, asset, params, m.revision)).payload.scene
        accept((await api.runScene(m.scene_id, day, ms)).payload)
      } catch (e) {
        // the server no longer has this scene (restarted, or another demo instance answered), or a dropped request changed it: build it again
        if (!(e instanceof ApiError) || !['NOT_FOUND', 'CONFLICT'].includes(e.code)) throw e
        accept((await api.createScene(toProfile(d), day, ms)).payload)
      }
    } catch (e) {
      if (mine === last.current) setError(e instanceof ApiError ? e : new ApiError('UNAVAILABLE', String(e)))
    } finally { if (mine === last.current) setBusy(false) }
  }, [draft, scene, solved, when, x.day, x.changed, x.scenario])

  // A new day or scenario is solved at once; changed parts wait for the button, because people change several. Nothing is
  // solved before this scale is opened, nor before the market says whether the scenario leaves enough power.
  const ready = active && !!x.day && !x.busy && !x.short && !x.simError
  useEffect(() => {
    if (ready && !current && !(tried === when + parts)) void solve()
  }, [ready, current, tried, when, parts, solve])
  // parts changed on another scale (the same house stands in the village): solved on arrival
  const arrived = useRef(false)
  useEffect(() => {
    if (!active) { arrived.current = false; return }
    if (!ready || arrived.current) return
    arrived.current = true
    if (current && stale) void solve()
  }, [active, ready, current, stale, solve])

  const setAt = x.setAt
  useEffect(() => { // arrow keys scrub when focus is not in a form control
    if (!active || !run) return
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes(el?.tagName) || document.querySelector('[role=dialog]')) return
      if (e.key === 'ArrowRight') setAt((index + 1) % n)
      else if (e.key === 'ArrowLeft') setAt((index - 1 + n) % n)
      else if (e.key === 'Escape') setSelected(null)
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [active, run, index, n, setAt])

  const err = error ?? x.simError
  const show = active && !x.short
  const off = twoD || !show
  return (
    <>
      {gl && run && (
        <div className="stage" hidden={off} aria-hidden={off}>
          <Suspense fallback={<div className="stage-loading">Setting up the model…</div>}>
            <HouseScene intervals={run.intervals} index={index} onIndex={setAt} profile={run.profile} selected={selected}
              onSelect={setSelected} reducedMotion={reducedMotion} resetKey={resetKey} paused={off} tiltShift={!new URLSearchParams(location.search).has('notilt')} />
          </Suspense>
        </div>
      )}
      {active && x.short && <Withheld onReset={onReset} />}
      {show && <>
        <div className="view-tools home-tools">
          {!twoD && <button className="tok" onClick={() => setResetKey((k) => k + 1)} aria-label="Reset the camera" title="Reset the camera"><RotateCcw size={15} /></button>}
          <button className="tok wide" onClick={() => setTwoD(!twoD)} disabled={!gl && twoD} aria-pressed={twoD}>
            {twoD ? <><Box size={15} /> Model</> : <><Rows3 size={15} /> Table</>}
          </button>
        </div>
        <Insight question="How can I cut my electricity bill?" insight={current ? homeInsight(run) : null} />
        {run && <Receipt run={run} index={index} stale={stale || !current} onVerdict={onVerdict} />}
        <PartsTray draft={draft} setDraft={setDraft} day={x.day} setDay={x.setDay} stale={stale} busy={busy || x.busy} onRun={() => void solve()} minDay={range.min} maxDay={range.max} />
        {run && <HouseClock run={run} index={index} onIndex={setAt} reducedMotion={reducedMotion} />}
        {twoD && run && <TwoD run={run} index={index} onIndex={setAt} />}
        {err && <div className="alert" role="alert"><b>{err.message}</b>{err.nextStep && <p>{err.nextStep}</p>}</div>}
        {!run && !err && <div className="boot">Solving the first schedule…</div>}
      </>}
    </>
  )
}
