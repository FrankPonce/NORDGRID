// What a share-link recipient sees: a paper postcard on the navy table. Only what the snapshot contains is drawn;
// a redacted share has no consumption, schedule or euro amounts to show, and says so.
import { useEffect, useState } from 'react'
import { api, ApiError, type SharedResult } from '../api'
import { fmtDate } from '../format'
import { priceFill } from '../palette'

const W = 560
const H = 120

function PriceDay({ prices, soc, cap }: { prices: number[]; soc?: number[]; cap?: number }) {
  const max = Math.max(50, ...prices.map((p) => Math.abs(p)))
  const bw = W / prices.length
  const zero = H - 8
  const y = (p: number) => zero - (Math.max(p, 0) / max) * (H - 24)
  const socPts = soc && cap ? soc.map((v, i) => `${(i + 0.5) * bw},${zero - (v / cap) * (H - 24)}`).join(' ') : null
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="shared-chart" role="img"
      aria-label={`Day-ahead price over the day, ${Math.min(...prices).toFixed(0)} to ${Math.max(...prices).toFixed(0)} €/MWh${socPts ? ', with the battery charge level as a line' : ''}`}>
      {prices.map((p, i) => (
        <rect key={i} x={i * bw + 0.5} width={Math.max(1, bw - 1)} y={p >= 0 ? y(p) : zero} height={Math.max(1, Math.abs(zero - y(p)))} fill={priceFill(p)} />
      ))}
      <line x1={0} x2={W} y1={zero} y2={zero} stroke="rgba(150,190,220,0.35)" />
      {socPts && <polyline points={socPts} fill="none" stroke="#22E1CF" strokeWidth={2.2} strokeLinejoin="round" />}
      {['00', '06', '12', '18'].map((h, k) => <text key={h} x={(k * W) / 4 + 2} y={H - 0} className="shared-tick">{h}:00</text>)}
    </svg>
  )
}

export default function SharedView({ token }: { token: string }) {
  const [res, setRes] = useState<SharedResult | null>(null)
  const [err, setErr] = useState<ApiError | null>(null)
  useEffect(() => { api.shared(token).then((r) => setRes(r.payload)).catch((e) => setErr(e)) }, [token])
  const s = res?.shared
  return (
    <main className="shared-table">
      <a className="shared-brand" href="/">NORDGRID</a>
      {err && (
        <article className="postcard" aria-live="polite">
          <h1>This link no longer works</h1>
          <p>{err.code === 'NOT_FOUND' ? 'It may have expired or been revoked by the person who shared it.' : err.message}</p>
          <a className="verdict-btn as-link" href="/">Try NORDGRID on your own house</a>
        </article>
      )}
      {!err && !s && <p className="stage-loading">Opening the shared scenario…</p>}
      {s && res && (
        <article className="postcard" aria-labelledby="sh-h">
          <p className="meta">Shared scenario, {fmtDate(s.day_local)}, simulated</p>
          <h1 id="sh-h">{s.savings_pct_of_baseline == null ? 'A battery schedule' : s.savings_pct_of_baseline >= 0
            ? <>The battery cut this day's electricity cost by <em>{s.savings_pct_of_baseline.toFixed(1)}%</em></>
            : <>The battery cost <em>{Math.abs(s.savings_pct_of_baseline).toFixed(1)}%</em> more than no battery this day</>}</h1>
          <p className="sub">{s.household.charAt(0).toUpperCase() + s.household.slice(1)}, compared with the same house without a battery. Every figure comes from NORDGRID's optimiser, not a measurement.</p>

          <ul className="shared-parts" aria-label="Equipment">
            {s.equipment.battery && <li><b>{s.equipment.battery.capacity_kwh}</b> kWh battery</li>}
            {s.equipment.battery && <li><b>{s.equipment.battery.max_charge_kw}</b> kW charge</li>}
            <li><b>{s.equipment.solar_kwp}</b> kWp solar</li>
          </ul>

          {s.prices_eur_mwh
            ? <PriceDay prices={s.prices_eur_mwh} soc={s.detail?.intervals.map((i) => i.soc_end_kwh)} cap={s.equipment.battery?.capacity_kwh} />
            : <p className="small">The price curve is not shown on shared links: its data source is licensed for internal use only.</p>}

          {s.detail && (
            <dl className="lines">
              <dt>Cost with battery</dt><dd>€{s.detail.cost_eur.toFixed(2)}</dd>
              <dt>Without battery</dt><dd>€{s.detail.baseline_cost_eur.toFixed(2)}</dd>
            </dl>
          )}
          {s.binding_constraints.length > 0 && <p className="small">Limits it ran into: {s.binding_constraints.map((b) => b.replaceAll('_', ' ')).join(', ')}.</p>}
          {s.highlight_note && <aside className="taped-note">{s.highlight_note}</aside>}

          <footer className="fine">
            {res.redacted ? 'Shared without household details (consumption, schedule and costs withheld). ' : ''}
            {s.notices.join(' ')} {s.price_sources.length > 0 && `Prices: ${s.price_sources.map((p) => p.name).join(', ')}.`} Link expires {new Date(res.expires_at).toLocaleString()}.
          </footer>
          <a className="verdict-btn as-link" href="/">Try it on your own house</a>
        </article>
      )}
    </main>
  )
}
