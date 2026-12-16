// Accessible 2D equivalent of the scene: same run, same interval values, keyboard and screen-reader friendly.
import type { OptimiseResult } from '../api'
import { fmtTime } from '../format'

export default function TwoD({ run, index, onIndex }: { run: OptimiseResult; index: number; onIndex: (i: number) => void }) {
  const iv = run.intervals[index]
  const cap = run.profile.battery?.capacity_kwh ?? 0
  const rows: [string, number, string][] = [
    ['Grid import', iv.import_kw, 'kW'], ['Grid export', iv.export_kw, 'kW'], ['Solar used', iv.pv_used_kw, 'kW'],
    ['Home consumption', iv.load_kw, 'kW'], ['Battery charge', iv.charge_kw, 'kW'], ['Battery discharge', iv.discharge_kw, 'kW'],
  ]
  return (
    <main className="twod" aria-label="2D view">
      <section className="panel flows2d">
        <h2>{fmtTime(iv.start_utc)}–{fmtTime(iv.end_utc)}</h2>
        <ul>
          {rows.map(([label, v, u]) => (
            <li key={label}><span>{label}</span><meter min={0} max={8} value={v} aria-label={label} /><b>{v.toFixed(2)} {u}</b></li>
          ))}
          {cap > 0 && <li><span>Battery stored</span><meter min={0} max={cap} value={iv.soc_end_kwh} aria-label="Battery stored" /><b>{iv.soc_end_kwh.toFixed(2)} of {cap} kWh</b></li>}
        </ul>
      </section>
      <section className="panel table2d">
        <table>
          <caption>Optimised schedule, every interval. Select a row to move the timeline.</caption>
          <thead><tr>{['Time', 'Spot €/MWh', 'Buy c/kWh', 'Use kW', 'Solar kW', 'Import kW', 'Export kW', 'Charge kW', 'Discharge kW', 'Stored kWh', 'Cost €'].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>
            {run.intervals.map((x) => (
              <tr key={x.index} aria-selected={x.index === index} className={x.index === index ? 'on' : ''}>
                <th scope="row"><button className="linkish" onClick={() => onIndex(x.index)}>{fmtTime(x.start_utc)}</button></th>
                <td>{x.price_eur_mwh.toFixed(2)}</td><td>{(x.buy_eur_kwh * 100).toFixed(2)}</td><td>{x.load_kw.toFixed(2)}</td>
                <td>{x.pv_used_kw.toFixed(2)}</td><td>{x.import_kw.toFixed(2)}</td><td>{x.export_kw.toFixed(2)}</td>
                <td>{x.charge_kw.toFixed(2)}</td><td>{x.discharge_kw.toFixed(2)}</td><td>{x.soc_end_kwh.toFixed(2)}</td><td>{x.cost_eur.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  )
}
