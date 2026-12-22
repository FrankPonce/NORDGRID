// Community (#community): the same homes alone and together, and four ways to share what they gain.
import { Minus, Plus, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, ApiError, type CommunityResult } from '../api'
import { Lines } from '../charts'
import { useT } from '../i18n'
import { startDay } from '../start'
import DayPicker from './DayPicker'
import './pages.css'

const METHODS = ['equal', 'consumption', 'contribution', 'marginal']
const METHOD_NOTE: Record<string, string> = {
  equal: 'Everyone gets the same amount.', consumption: 'Who uses more gets more.', contribution: 'Who brings solar or a battery gets it all, by size.', marginal: 'Each home gets the average of what it adds, over every order of joining.',
}

export default function CommunityPage() {
  const { t, eur, num, time } = useT()
  const [day, setDay] = useState<string | null>(null)
  const [types, setTypes] = useState<{ id: string; label: string }[]>([])
  const [homes, setHomes] = useState(['flat', 'student', 'family', 'battery'])
  const [battery, setBattery] = useState(0)
  const [solar, setSolar] = useState(0)
  const [r, setR] = useState<CommunityResult | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const [summer, setSummer] = useState<string | null>(null) // sharing is about solar: offer the latest archived June day
  useEffect(() => { api.health().then((h) => {
    const f = h.price_freshness, last = (f?.last_interval_end_utc as string | undefined)?.slice(0, 10)
    if (!last) return
    const y = Number(last.slice(0, 4)) - (last.slice(5) < '06-13' ? 1 : 0)
    if (f.first_interval_start_utc.slice(0, 10) < `${y}-06-11`) setSummer(`${y}-06-12`)
  }).catch(() => {}) }, [])
  useEffect(() => { void startDay().then(setDay); api.communityPresets().then((p) => setTypes(p.payload.homes)).catch(setErr) }, [])
  const label = (id: string) => t(types.find((x) => x.id === id)?.label ?? id)
  useEffect(() => {
    if (!day) return
    let live = true
    setBusy(true)
    const timer = window.setTimeout(() => {
      api.community({ day, members: homes.map((preset) => ({ preset })), shared_solar_kwp: solar,
        shared_battery: battery ? { capacity_kwh: battery, max_charge_kw: battery / 2, max_discharge_kw: battery / 2, reserve_kwh: battery * 0.05 } : null })
        .then((x) => { if (live) { setR(x.payload); setErr(null) } }).catch((e) => { if (live) { setErr(e); setR(null) } }).finally(() => live && setBusy(false))
    }, 350)
    return () => { live = false; window.clearTimeout(timer) }
  }, [day, homes, battery, solar])
  const same = r && r.homes.length === homes.length
  const parts = (r ? t(r.saving_eur >= 0.005 ? 'Together these {n} homes pay {a} instead of {b}: *{x} less* that day.' : 'Sharing gains these {n} homes nothing on this day.', { n: r.homes.length, a: eur(r.cost_together_eur), b: eur(r.cost_alone_eur), x: eur(r.saving_eur) }) : t('What if homes shared their solar and batteries?')).split('*')
  const step = (name: string, v: number, unit: string, set: (x: number) => void, by: number, max: number) => (
    <div className="mini-step" role="group" aria-label={name}><span>{name}</span><output>{v ? `${num(v)} ${unit}` : t('None')}</output>
      <button onClick={() => set(Math.max(0, v - by))} disabled={v <= 0} aria-label={t('Less: {x}', { x: name })}><Minus size={13} /></button>
      <button onClick={() => set(Math.min(max, v + by))} disabled={v >= max} aria-label={t('More: {x}', { x: name })}><Plus size={13} /></button></div>)
  const hours = r?.intervals ?? []
  return (
    <main className="page" aria-busy={busy}>
      <header className="page-head">
        <p className="question">{t('What if homes shared their solar and batteries?')}</p>
        <h1 aria-live="polite">{parts.map((p, i) => (i % 2 ? <em key={i}>{p}</em> : p))}</h1>
        <p className="page-lede">{t('The homes have the same equipment in both cases, so the difference is what sharing itself is worth.')}</p>
        <div className="day-line">{day && <DayPicker day={day} onDay={setDay} label={t('Day')} />}
          {summer && day !== summer && <button className="chip" onClick={() => setDay(summer)}>{t('Try a day in June')}</button>}</div>
      </header>
      <section className="builder" aria-label={t('Build the community')}>
        <ul>{homes.map((h, i) => <li key={i}><span>{label(h)}</span>{homes.length > 2 && <button className="x" onClick={() => setHomes(homes.filter((_, k) => k !== i))} aria-label={t('Remove {x}', { x: label(h) })}><X size={14} /></button>}</li>)}</ul>
        {homes.length < 6 ? <div className="adders" role="group" aria-label={t('Add a home')}>{types.map((x) => <button key={x.id} className="chip" onClick={() => setHomes([...homes, x.id])}><Plus size={13} aria-hidden="true" />{t(x.label)}</button>)}</div>
          : <p className="small">{t('Six homes is the most this model handles.')}</p>}
        <div className="steps">{step(t('Shared battery'), battery, 'kWh', setBattery, 10, 100)}{step(t('Shared solar'), solar, 'kWp', setSolar, 5, 50)}</div>
      </section>
      {err && <p className="warn" role="alert">{err.message}{err.nextStep ? `. ${err.nextStep}` : ''}</p>}
      {r && same && <>
        <section className="page-section">
          <h2>{t('Who gets the gain?')}</h2>
          <p>{t('The total is the same in every column. Only the split changes, and there is no neutral choice.')}</p>
          <div className="table-scroll" tabIndex={0} role="region" aria-label={t('Ways to split the gain')}><table className="compare split">
            <thead><tr><th scope="col">{t('Home')}</th><th scope="col">{t('Pays alone')}</th>{METHODS.map((m) => <th scope="col" key={m}><b>{t(r.methods[m].label)}</b><small>{t(METHOD_NOTE[m])}</small></th>)}</tr></thead>
            <tbody>
              {r.homes.map((h, i) => <tr key={i}><th scope="row">{label(homes[i])}<small>{num(h.load_kwh, 1)} kWh{h.solar_kwh > 0.05 && `, ${t('solar')} ${num(h.solar_kwh, 1)} kWh`}{h.battery_kwh > 0 && `, ${t('battery')} ${num(h.battery_kwh)} kWh`}</small></th>
                <td>{eur(h.cost_alone_eur)}</td>
                {METHODS.map((m) => { const v = r.methods[m].saving_eur[i]; return <td key={m} className={v < -0.005 ? 'bad' : undefined}>{Math.abs(v) < 0.005 ? eur(0) : `${v > 0 ? '−' : '+'}${eur(Math.abs(v))}`}</td> })}</tr>)}
              <tr className="foot"><th scope="row">{t('Would anyone do better by leaving?')}</th><td />
                {METHODS.map((m) => <td key={m}>{r.methods[m].groups_better_apart.length === 0 ? t('No') : t('Yes: {x}', { x: r.methods[m].groups_better_apart[0].map((k) => label(homes[k])).join(' + ') })}</td>)}</tr>
            </tbody>
          </table></div>
          <p className="fine">{t('Minus means the home pays less than alone.')}</p>
        </section>
        <section className="page-section">
          <h2>{t('The day behind one connection')}</h2>
          <p>{Math.abs(r.peak_import_kw.together - r.peak_import_kw.alone) < 0.05 ? t('The highest draw from the grid stays at {a} kW.', { a: num(r.peak_import_kw.alone, 1) }) : t('The highest draw from the grid goes from {a} to {b} kW.', { a: num(r.peak_import_kw.alone, 1), b: num(r.peak_import_kw.together, 1) })} {r.peak_import_kw.together > r.peak_import_kw.alone + 0.05 && t('It rises because the plan only minimises cost: batteries charge together when power is cheap.')}</p>
          <Lines label={t('Power through the day for the whole group')} unit="kW" digits={1} labels={hours.map((i) => time(i.start_utc))} series={[
            { label: t('Use'), values: hours.map((i) => i.load_kw), color: 'var(--text-2)', dash: true },
            { label: t('From the grid'), values: hours.map((i) => i.import_kw), color: 'var(--import)' },
            ...(hours.some((i) => i.solar_kw > 0.05) ? [{ label: t('Solar'), values: hours.map((i) => i.solar_kw), color: 'var(--solar)' }] : []),
          ]} />
        </section>
      </>}
      <p className="fine">{t('Simulated, with example homes. Energy passed between homes carries no transfer fee or tax here. Whether that is allowed depends on the building, the grid company and the contract, so this is not a bill or a settlement.')}</p>
    </main>
  )
}
