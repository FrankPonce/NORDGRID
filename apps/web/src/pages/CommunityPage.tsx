// Community, the middle scale: a village you build, run alone or together from the solver, and four ways to share the gain.
import { Box, Minus, Plus, RotateCcw, Table2, X } from 'lucide-react'
import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type CommunityResult, type Profile } from '../api'
import { Lines } from '../charts'
import type { Draft } from '../components/Chrome'
import Clock from '../components/Clock'
import { toMarket, useExperiment } from '../experiment'
import { useT } from '../i18n'
import type { Flows, VillageHome } from '../scene/VillageScene'
import Against from '../simulate/Against'
import { toProfile } from '../simulate/Household'
import { Withheld } from '../simulate/ScaleBar'
import DayPicker from './DayPicker'
import './pages.css'

const VillageScene = lazy(() => import('../scene/VillageScene'))

const METHODS = ['equal', 'consumption', 'contribution', 'marginal']
const METHOD_NOTE: Record<string, string> = {
  equal: 'Everyone gets the same amount.', consumption: 'Who uses more gets more.', contribution: 'Who brings solar or a battery gets it all, by size.', marginal: 'Each home gets the average of what it adds, over every order of joining.',
}

/** One home on a plot. Undefined = as the example home comes. */
type Home = { key: number; preset: string; kwh?: number; solar?: number; battery?: number; car?: boolean }
type Preset = { id: string; label: string; profile: Partial<Profile> }
const OWN = 'own' // the house of the household scale: the same house, changed in either place
const HOUSES = [OWN, 'family', 'solar', 'battery', 'car']
const batteryOf = (kwh: number) => (kwh ? { capacity_kwh: kwh, max_charge_kw: Math.min(kwh / 2, 50), max_discharge_kw: Math.min(kwh / 2, 50), reserve_kwh: kwh * 0.05 } : null)
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches

export default function CommunityPage({ house, setHouse, onReset }: { house: Draft; setHouse: (d: Draft) => void; onReset: () => void }) {
  const { t, eur, num, time } = useT()
  const x = useExperiment()
  const { day, setDay, at, setAt, short } = x
  const [types, setTypes] = useState<Preset[]>([])
  const [car, setCar] = useState<object | null>(null)
  const [homes, setHomes] = useState<Home[]>(['flat', 'student', 'family', OWN].map((preset, key) => ({ key, preset })))
  const [battery, setBattery] = useState(0)
  const [solar, setSolar] = useState(0)
  const [chargers, setChargers] = useState(0)
  const [r, setR] = useState<{ p: CommunityResult; keys: string } | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const [together, setTogether] = useState(true)
  const [picked, setPicked] = useState<number | null>(null)
  const [table, setTable] = useState(() => !('WebGLRenderingContext' in window))
  const [resetKey, setResetKey] = useState(0)
  const [summer, setSummer] = useState<string | null>(null) // sharing is about solar: offer the latest archived June day
  useEffect(() => { api.health().then((h) => {
    const f = h.price_freshness, last = (f?.last_interval_end_utc as string | undefined)?.slice(0, 10)
    if (!last) return
    const y = Number(last.slice(0, 4)) - (last.slice(5) < '06-13' ? 1 : 0)
    if ((f.first_interval_start_utc ?? last).slice(0, 10) < `${y}-06-11`) setSummer(`${y}-06-12`)
  }).catch(() => {}) }, [])
  useEffect(() => { api.communityPresets().then((x) => { setTypes(x.payload.homes); setCar(x.payload.car) }).catch(setErr) }, [])
  const label = (id: string) => id === OWN ? t('Your house') : t(types.find((x) => x.id === id)?.label ?? '…')
  /** The home as set up: the example's own numbers unless the user changed them. */
  const spec = (h: Home) => {
    if (h.preset === OWN) return { kwh: house.annual, solar: house.solar, battery: house.capacity, car: false }
    const p = types.find((x) => x.id === h.preset)?.profile
    return { kwh: h.kwh ?? p?.consumption?.annual_kwh ?? 0, solar: h.solar ?? p?.solar?.capacity_kwp ?? 0, battery: h.battery ?? p?.battery?.capacity_kwh ?? 0, car: h.car ?? h.preset === 'car' }
  }
  const own = JSON.stringify(toProfile(house))
  const keys = homes.map((h) => h.key).join()
  useEffect(() => {
    if (!day || !types.length || short) return
    let live = true
    setBusy(true)
    const timer = window.setTimeout(() => {
      const members = homes.map((h) => {
        if (h.preset === OWN) return { label: 'Your house', profile: JSON.parse(own) }
        const p = types.find((x) => x.id === h.preset)?.profile
        const profile = {
          ...(h.kwh != null && { consumption: { ...p?.consumption, annual_kwh: h.kwh } }), ...(h.solar != null && { solar: { capacity_kwp: h.solar } }),
          ...(h.battery != null && { battery: batteryOf(h.battery) }), ...(h.car != null && { flexible_loads: h.car ? [car] : [] }),
        }
        return Object.keys(profile).length ? { preset: h.preset, profile } : { preset: h.preset }
      })
      api.community({ day, members, shared_solar_kwp: solar, shared_battery: batteryOf(battery), shared_chargers: chargers, series: true, market_scenario: x.changed ? toMarket(x.scenario) : null })
        .then((x) => { if (live) { setR({ p: x.payload, keys }); setErr(null) } }).catch((e) => { if (live) { setErr(e); setR(null) } }).finally(() => live && setBusy(false))
    }, 350)
    return () => { live = false; window.clearTimeout(timer) }
  }, [day, homes, battery, solar, chargers, types, car, keys, own, x.changed, x.scenario, short])
  // never draw one village with another village's numbers, nor one market with another's
  const res = r && !short && r.keys === keys && !!r.p.market_scenario === x.changed && r.p.day === day ? r.p : null
  const m = res?.market_scenario
  const hours = res?.intervals ?? []
  const n = hours.length || 96, i = Math.min(at, n - 1)

  const c = res?.series?.[together ? 'together' : 'alone']
  const now = useMemo(() => {
    if (!c) return null
    const imp = c.import_kw[i], exp = c.export_kw[i], passed = c.passed_on_kw[i]
    const flow = (u: typeof c.common, net: number): Flows => ({ load: u.load_kw[i], car: u.car_kw[i], solar: u.solar_kw[i], battery: u.battery_kw[i], soc: u.soc_kwh[i], net,
      // what a home takes is part neighbours, part grid; what it gives is part neighbours, part sold
      local: passed < 0.005 ? 0 : net >= 0 ? passed / (passed + imp) : passed / (passed + exp) })
    return {
      imp, exp, passed, use: c.homes.reduce((a, h) => a + h.load_kw[i], 0) + c.common.load_kw[i],
      homes: c.homes.map((h) => flow(h, h.import_kw && h.export_kw ? h.import_kw[i] - h.export_kw[i] : h.net_kw[i])),
      common: flow(c.common, together ? c.common.net_kw[i] : 0), // alone, each home's own cable carries its share of the common equipment
    }
  }, [c, i, together])
  const kw = (x: number) => `${num(x, 1)} kW`
  const village: VillageHome[] = homes.map((h) => { const s = spec(h); return { key: h.key, own: h.preset === OWN, kind: h.preset === 'block' ? 'block' : HOUSES.includes(h.preset) ? 'house' : 'flat', label: label(h.preset), solarKwp: s.solar, batteryKwh: s.battery, car: s.car } })
  const change = (key: number, v: Partial<Home>) => homes.find((h) => h.key === key)?.preset === OWN
    ? setHouse({ ...house, annual: v.kwh ?? house.annual, solar: v.solar ?? house.solar, capacity: v.battery ?? house.capacity })
    : setHomes((hs) => hs.map((h) => (h.key === key ? { ...h, ...v } : h)))
  const add = (preset: string) => { const key = Math.max(...homes.map((h) => h.key)) + 1; setHomes([...homes, { key, preset }]) }
  const parts = (res ? t(res.saving_eur >= 0.005 ? 'Together these {n} homes pay {a} instead of {b}: *{x} less* that day.' : 'Sharing gains these {n} homes nothing on this day.', { n: res.homes.length, a: eur(res.cost_together_eur), b: eur(res.cost_alone_eur), x: eur(res.saving_eur) }) : t('What if homes shared their solar and batteries?')).split('*')
  const step = (name: string, v: number, unit: string, set: (x: number) => void, by: number, max: number, min = 0) => (
    <div className="mini-step" role="group" aria-label={name}><span>{name}</span><output>{v ? `${num(v, v % 1 ? 1 : 0)} ${unit}` : t('None')}</output>
      <button onClick={() => set(Math.max(min, v - by))} disabled={v <= min} aria-label={t('Less: {x}', { x: name })}><Minus size={13} /></button>
      <button onClick={() => set(Math.min(max, v + by))} disabled={v >= max} aria-label={t('More: {x}', { x: name })}><Plus size={13} /></button></div>)
  const sel = homes.find((h) => h.key === picked) ?? null, selAt = homes.findIndex((h) => h.key === picked), s = sel && spec(sel), sf = now?.homes[selAt]
  const big = sel?.preset === 'block'
  const from = (f: Flows) => (Math.abs(f.net) < 0.05 ? t('nothing in or out') : f.net > 0
    ? (f.local > 0.02 ? t('takes {a}, of which {b} from the village', { a: kw(f.net), b: kw(f.net * f.local) }) : t('takes {a} from the grid', { a: kw(f.net) }))
    : (f.local > 0.02 ? t('gives {a}, of which {b} to the village', { a: kw(-f.net), b: kw(-f.net * f.local) }) : t('sells {a} to the grid', { a: kw(-f.net) })))
  if (short) return <main className="page"><Withheld onReset={onReset} /></main>
  return (
    <main className="page community" aria-busy={busy}>
      <section className="village" aria-label={t('The village')}>
        {table ? (
          <div className="village-table table-scroll" tabIndex={0} role="region" aria-label={t('Power in each home at this time')}><table>
            <thead><tr><th scope="col">{t('Home')}</th><th scope="col">{t('Uses')}</th><th scope="col">{t('Solar')}</th><th scope="col">{t('Battery')}</th><th scope="col">{t('In and out')}</th></tr></thead>
            <tbody>{now && [...now.homes.map((f, k) => [label(homes[k].preset), f, spec(homes[k])] as const), ...(battery || solar || chargers ? [[t('Shared equipment'), now.common, { solar, battery }] as const] : [])].map(([name, f, x], k) => (
              <tr key={k}><th scope="row">{name}</th><td>{kw(f.load)}</td><td>{x.solar ? kw(f.solar) : '–'}</td>
                <td>{x.battery ? `${Math.abs(f.battery) < 0.05 ? t('idle') : f.battery > 0 ? t('gives {x}', { x: kw(f.battery) }) : t('takes {x}', { x: kw(-f.battery) })}, ${num(f.soc, 1)} / ${num(x.battery)} kWh` : '–'}</td>
                <td>{f === now.common && !together ? t('split between the homes') : from(f)}</td></tr>))}</tbody>
          </table></div>
        ) : (
          <div className="stage"><Suspense fallback={<div className="stage-loading">{t('Building the village…')}</div>}>
            <VillageScene homes={village} flows={now?.homes ?? null} common={{ batteryKwh: battery, solarKwp: solar, chargers, flow: now?.common ?? null }} grid={{ imp: now?.imp ?? 0, exp: now?.exp ?? 0 }}
              startUtc={hours[i]?.start_utc ?? null} selected={picked} onSelect={setPicked} reducedMotion={calm} resetKey={resetKey}
              text={{ kw, grid: t(now && now.exp > 0.02 ? 'Sold to the grid' : 'From the grid'), common: t('Shared equipment'), loading: t('Building the village…'), hint: t('3D model of the village. Every home and number in it is also in the panel and in the table view.') }} />
          </Suspense></div>
        )}
        <header className="insight">
          <p className="question">{t('What if homes shared their solar and batteries?')}</p>
          <h1 aria-live="polite">{parts.map((p, k) => (k % 2 ? <em key={k}>{p}</em> : p))}</h1>
          <div className="seg" role="group" aria-label={t('How the homes run')}>
            <button aria-pressed={!together} onClick={() => setTogether(false)}>{t('Each alone')}</button><button aria-pressed={together} onClick={() => setTogether(true)}>{t('Together')}</button>
          </div>
          {now && <p className="detail is-prose">{together
            ? t(now.passed > 0.05 ? 'At {h} the village uses {a}. {b} of it is passed on inside the village.' : 'At {h} the village uses {a}. Nobody has anything to pass on.', { h: time(hours[i].start_utc), a: kw(now.use), b: kw(now.passed) })
            : t('At {h} the homes use {a}, and each deals with the grid by itself.', { h: time(hours[i].start_utc), a: kw(now.use) })}</p>}
        </header>
        <div className="view-tools">
          {!table && <button className="tok" onClick={() => setResetKey((k) => k + 1)} aria-label={t('Reset the camera')} title={t('Reset the camera')}><RotateCcw size={15} /></button>}
          <button className="tok wide" onClick={() => setTable(!table)} aria-pressed={table}>{table ? <><Box size={15} /> {t('Village')}</> : <><Table2 size={15} /> {t('Table')}</>}</button>
        </div>

        <aside className="receipt builder" aria-label={t('Build the community')}>
          {res && m && <Against format={(v) => eur(v)} rows={[
            { label: t('Each alone'), was: m.baseline.cost_alone_eur, now: res.cost_alone_eur }, { label: t('Together'), was: m.baseline.cost_together_eur, now: res.cost_together_eur },
            { label: t('Sharing saves'), was: m.baseline.saving_eur, now: res.saving_eur },
          ]} />}
          <ul>{homes.map((h) => <li key={h.key} className={h.key === picked ? 'is-on' : undefined}>
            <button className="pick" aria-expanded={h.key === picked} onClick={() => setPicked(h.key === picked ? null : h.key)}>{label(h.preset)}</button>
            {homes.length > 2 && <button className="x" onClick={() => { setHomes(homes.filter((x) => x !== h)); if (picked === h.key) setPicked(null) }} aria-label={t('Remove {x}', { x: label(h.preset) })}><X size={14} /></button>}
            {sel && s && h.key === picked && <div className="home-edit">
              {step(t('Use in a year'), s.kwh, 'kWh', (v) => change(sel.key, { kwh: v }), big ? 4000 : 500, big ? 80000 : 30000, big ? 4000 : 500)}
              {village[selAt].kind !== 'flat' && <>
                {step(t('Solar panels'), s.solar, 'kWp', (v) => change(sel.key, { solar: v }), big ? 5 : 1, big ? 60 : 15)}
                {step(t('Own battery'), s.battery, 'kWh', (v) => change(sel.key, { battery: v }), big ? 10 : 2.5, big ? 100 : 20)}</>}
              {village[selAt].kind === 'house' && sel.preset !== OWN && <label className="check"><input type="checkbox" checked={s.car} onChange={(e) => change(sel.key, { car: e.target.checked })} />{t('Electric car')}</label>}
              {sel.preset === OWN && <p className="small">{t('The same house as on the household scale.')} <a href="#simulate/household">{t('Open it')}</a></p>}
              {sf && <p className="small">{hours[i] && time(hours[i].start_utc)}: {t('uses {x}', { x: kw(sf.load) })}, {from(sf)}.</p>}
            </div>}
          </li>)}</ul>
          {homes.length < 6 ? <details className="add"><summary><Plus size={14} aria-hidden="true" />{t('Add a home')}</summary>
            <div className="adders" role="group" aria-label={t('Add a home')}>{!homes.some((h) => h.preset === OWN) && <button className="chip" onClick={() => add(OWN)}>{t('Your house')}</button>}{types.map((x) => <button key={x.id} className="chip" onClick={() => add(x.id)}>{t(x.label)}</button>)}</div></details>
            : <p className="small">{t('Six homes is the most this model handles.')}</p>}
          <h2>{t('On the square, for everyone')}</h2>
          {step(t('Shared battery'), battery, 'kWh', setBattery, 10, 100)}{step(t('Shared solar'), solar, 'kWp', setSolar, 5, 50)}{step(t('Car chargers'), chargers, '', setChargers, 1, 6)}
        </aside>

        <Clock unit="quarter" n={n} value={i} onPick={setAt} speed={calm ? 900 : 260} big={4} time={hours[i] ? time(hours[i].start_utc) : '––:––'}
          price={res ? hours.map((k) => k.price_eur_mwh) : null} before={m?.baseline.price_eur_mwh}
          marks={c ? c.passed_on_kw.flatMap((v, k) => (v > 0.05 ? [{ from: k, to: k, kind: 'local' as const }] : [])) : []} trackLabel={t('Day timeline: marked when power is passed on inside the village')}>
          <span><i className="k-local" /> {t('from the village')}</span><span><i className="k-import" /> {t('from the grid')}</span><span><i className="k-export" /> {t('sold')}</span>
        </Clock>
      </section>

      <div className="inner">
        <div className="day-line">{day && <DayPicker day={day} onDay={setDay} label={t('Day')} />}
          {summer && day !== summer && <button className="chip" onClick={() => setDay(summer)}>{t('Try a day in June')}</button>}</div>
        <p className="page-lede">{t('The homes have the same equipment in both cases, so the difference is what sharing itself is worth.')}</p>
      {err && <p className="warn" role="alert">{err.message}{err.nextStep ? `. ${err.nextStep}` : ''}</p>}
      {res && <>
        <section className="page-section">
          <h2>{t('Who gets the gain?')}</h2>
          <p>{t('The total is the same in every column. Only the split changes, and there is no neutral choice.')}</p>
          <div className="table-scroll" tabIndex={0} role="region" aria-label={t('Ways to split the gain')}><table className="compare split">
            <thead><tr><th scope="col">{t('Home')}</th><th scope="col">{t('Pays alone')}</th>{METHODS.map((m) => <th scope="col" key={m}><b>{t(res.methods[m].label)}</b><small>{t(METHOD_NOTE[m])}</small></th>)}</tr></thead>
            <tbody>
              {res.homes.map((h, i) => <tr key={i}><th scope="row">{label(homes[i].preset)}<small>{num(h.load_kwh, 1)} kWh{h.solar_kwh > 0.05 && `, ${t('solar')} ${num(h.solar_kwh, 1)} kWh`}{h.battery_kwh > 0 && `, ${t('battery')} ${num(h.battery_kwh)} kWh`}</small></th>
                <td>{eur(h.cost_alone_eur)}</td>
                {METHODS.map((m) => { const v = res.methods[m].saving_eur[i]; return <td key={m} className={v < -0.005 ? 'bad' : undefined}>{Math.abs(v) < 0.005 ? eur(0) : `${v > 0 ? '−' : '+'}${eur(Math.abs(v))}`}</td> })}</tr>)}
              <tr className="foot"><th scope="row">{t('Would anyone do better by leaving?')}</th><td />
                {METHODS.map((m) => <td key={m}>{res.methods[m].groups_better_apart.length === 0 ? t('No') : t('Yes: {x}', { x: res.methods[m].groups_better_apart[0].map((k) => label(homes[k].preset)).join(' + ') })}</td>)}</tr>
            </tbody>
          </table></div>
          <p className="fine">{t('Minus means the home pays less than alone.')}</p>
        </section>
        <section className="page-section">
          <h2>{t('The day behind one connection')}</h2>
          <p>{Math.abs(res.peak_import_kw.together - res.peak_import_kw.alone) < 0.05 ? t('The highest draw from the grid stays at {a} kW.', { a: num(res.peak_import_kw.alone, 1) }) : t('The highest draw from the grid goes from {a} to {b} kW.', { a: num(res.peak_import_kw.alone, 1), b: num(res.peak_import_kw.together, 1) })} {res.peak_import_kw.together > res.peak_import_kw.alone + 0.05 && t('It rises because the plan only minimises cost: batteries charge together when power is cheap.')}</p>
          <Lines label={t('Power through the day for the whole group')} unit="kW" digits={1} labels={hours.map((i) => time(i.start_utc))} series={[
            { label: t('Use'), values: hours.map((i) => i.load_kw), color: 'var(--text-2)', dash: true },
            { label: t('From the grid'), values: hours.map((i) => i.import_kw), color: 'var(--import)' },
            ...(hours.some((i) => i.solar_kw > 0.05) ? [{ label: t('Solar'), values: hours.map((i) => i.solar_kw), color: 'var(--solar)' }] : []),
          ]} />
        </section>
      </>}
      <p className="fine">{t('Simulated, with example homes. Energy passed between homes carries no transfer fee or tax here. Whether that is allowed depends on the building, the grid company and the contract, so this is not a bill or a settlement.')}</p>
      </div>
    </main>
  )
}
