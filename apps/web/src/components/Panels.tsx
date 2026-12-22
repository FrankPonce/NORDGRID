import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import { useDialog } from './useDialog'
import { api, type Briefing } from '../api'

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
