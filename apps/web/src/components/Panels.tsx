import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import { useDialog } from './useDialog'
import { fmtDate } from '../format'
import { api, type BenchResult, type Briefing } from '../api'

// ---------------------------------------------------------------- lab (continuous evaluation)
export function Lab({ onClose }: { onClose: () => void }) {
  const box = useDialog<HTMLDivElement>(onClose)
  const [b, setB] = useState<BenchResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { api.benchmarks().then((r) => setB(r.payload)).catch((e) => setErr(e.message)) }, [])
  return (
    <div className="sheet" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="lab-h">
      <div className="sheet-body">
        <header className="sheet-head">
          <h2 id="lab-h">How well can we predict the energy system?</h2>
          <button className="tok" onClick={onClose} aria-label="Close"><X size={16} /></button>
        </header>
        <p className="small">Live forecasts are stored permanently before the outcome is known, then scored when it is published. Replays of past data use only what was known at the time and are scored separately.</p>
        {err && <p className="warn" role="alert">{err}</p>}
        {!b && !err && <p className="small" role="status">Checking every stored forecast against its tamper seal. This takes a few seconds…</p>}
        {b && ([['B01', 'Day-ahead electricity price', '€/MWh', 2], ['B03', 'Finnish electricity demand', 'MW', 0]] as const).map(([id, title, unit, dp]) => {
          const board = b[id]
          return board && (
            <section key={id}>
              <h3>{title}</h3>
              {(['prospective', 'backtest'] as const).map((t) => (board[t].models.length === 0 ? (
                <p key={t} className="small">{t === 'prospective' ? `Live forecasts: none scored yet, ${board[t].pending_predictions} waiting for the outcome.` : 'Replay of past data: none stored.'}</p>
              ) : (
                <table key={t} className="board">
                  <caption>{t === 'prospective' ? 'Live forecasts' : 'Replay of past data'}</caption>
                  <thead><tr><th scope="col">Model</th><th scope="col">Average error {unit}</th><th scope="col">RMSE</th><th scope="col">Bias</th><th scope="col">Days</th><th scope="col">Period</th></tr></thead>
                  <tbody>{board[t].models.map((m) => (
                    <tr key={m.model}><th scope="row">{m.model}</th><td>{m.mae.toFixed(dp)}</td><td>{m.rmse.toFixed(dp)}</td><td>{m.bias.toFixed(dp)}</td><td>{m.origins}</td>
                      <td>{fmtDate(m.first_target.slice(0, 10))} to {fmtDate(m.last_target.slice(0, 10))}</td></tr>
                  ))}</tbody>
                </table>
              )))}
            </section>
          )
        })}
        {b && <p className="fine">Hash chain over {b.chain.checked.toLocaleString('en-GB')} stored forecasts: {b.chain.ok ? 'intact' : 'BROKEN'}.</p>}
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
  const box = useDialog<HTMLDivElement>(onClose)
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
    <div className="sheet" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="brief-h">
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
