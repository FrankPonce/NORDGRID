import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import { api, type BenchResult, type Briefing } from '../api'

// ---------------------------------------------------------------- lab (continuous evaluation)
export function Lab({ onClose }: { onClose: () => void }) {
  const [b, setB] = useState<BenchResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { api.benchmarks().then((r) => setB(r.payload)).catch((e) => setErr(e.message)) }, [])
  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="lab-h">
      <div className="sheet-body">
        <header className="sheet-head">
          <h2 id="lab-h">Forecast benchmark</h2>
          <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
        </header>
        <p className="small">Every forecast is stored permanently before the auction result is known, then scored when the price is published. Replays of past data and live forecasts are scored separately.</p>
        {err && <p className="warn" role="alert">{err}</p>}
        {b && (['prospective', 'backtest'] as const).map((t) => (
          <section key={t}>
            <h3>{t === 'prospective' ? 'Live forecasts' : 'Replay of past data'} — Finnish day-ahead price</h3>
            {b.B01[t].models.length === 0 ? (
              <p className="small">No scored forecasts yet. {b.B01[t].pending_predictions} waiting for the published price.</p>
            ) : (
              <table className="board">
                <thead><tr><th scope="col">Model</th><th scope="col">Average error €/MWh</th><th scope="col">RMSE</th><th scope="col">Bias</th><th scope="col">Days</th><th scope="col">Period</th></tr></thead>
                <tbody>{b.B01[t].models.map((m) => (
                  <tr key={m.model}><th scope="row">{m.model}</th><td>{m.mae.toFixed(2)}</td><td>{m.rmse.toFixed(2)}</td><td>{m.bias.toFixed(2)}</td><td>{m.origins}</td>
                    <td>{m.first_target.slice(0, 10)} – {m.last_target.slice(0, 10)}</td></tr>
                ))}</tbody>
              </table>
            )}
          </section>
        ))}
        {b && <p className="fine">Hash chain over {b.chain.checked.toLocaleString()} stored forecasts: {b.chain.ok ? 'intact' : 'BROKEN'}. Demand, wind and imbalance benchmarks start once a Fingrid key is configured.</p>}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- market brief (fact-checked)
function Markdown({ text }: { text: string }) {
  // tiny renderer for the briefing's own markdown subset: headings, bullet lists, bold, italics
  const inline = (t: string) => t.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((p, i) =>
    p.startsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : p.startsWith('_') && p.endsWith('_') ? <em key={i}>{p.slice(1, -1)}</em> : p)
  const blocks: React.ReactNode[] = []
  let list: string[] = []
  const flush = () => { if (list.length) { blocks.push(<ul key={blocks.length}>{list.map((l, i) => <li key={i}>{inline(l)}</li>)}</ul>); list = [] } }
  for (const line of text.split('\n')) {
    if (line.startsWith('- ')) { list.push(line.slice(2)); continue }
    flush()
    if (line.startsWith('# ')) continue // the sheet header shows the title
    else if (line.startsWith('## ')) blocks.push(<h3 key={blocks.length}>{line.slice(3)}</h3>)
    else if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line)}</p>)
  }
  flush()
  return <>{blocks}</>
}

export function Brief({ onClose }: { onClose: () => void }) {
  const [b, setB] = useState<Briefing | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [day, setDay] = useState<string | undefined>(undefined)
  useEffect(() => { setB(null); api.briefing(day).then((r) => setB(r.payload)).catch((e) => setErr(e.message)) }, [day])
  const shift = (n: number) => {
    const base = new Date(`${b?.delivery_day ?? new Date().toISOString().slice(0, 10)}T12:00:00Z`)
    base.setUTCDate(base.getUTCDate() + n)
    setDay(base.toISOString().slice(0, 10))
  }
  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="brief-h">
      <div className="sheet-body brief">
        <header className="sheet-head">
          <h2 id="brief-h">Market brief{b ? `, ${b.delivery_day}` : ''}</h2>
          <span className="brief-nav">
            <button className="tok" onClick={() => shift(-1)} aria-label="Previous day"><ChevronLeft size={16} /></button>
            <button className="tok" onClick={() => shift(1)} aria-label="Next day"><ChevronRight size={16} /></button>
            <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
          </span>
        </header>
        {err && <p className="warn" role="alert">{err}</p>}
        {!b && !err && <p className="small">Gathering the facts…</p>}
        {b && <Markdown text={b.text_markdown} />}
        {b && (
          <details className="facts">
            <summary>{b.facts.length} structured facts behind this text</summary>
            <table>
              <thead><tr><th scope="col">Fact</th><th scope="col">Value</th><th scope="col">Status</th><th scope="col">Source</th></tr></thead>
              <tbody>{b.facts.map((f) => (
                <tr key={f.id}><th scope="row">{f.label}</th><td>{String(f.value)} {f.unit !== 'count' ? f.unit : ''}</td><td>{f.status}</td><td>{f.source}</td></tr>
              ))}</tbody>
            </table>
          </details>
        )}
      </div>
    </div>
  )
}
