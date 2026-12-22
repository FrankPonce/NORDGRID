// Which numbers these are and whom they come from: one chip in the header, opened for the sources and the demo switch.
import { useEffect, useRef, useState } from 'react'
import type { DataInfo } from '../api'
import { useT } from '../i18n'

/** The same page on the other data. The day is left out: the two sets do not share their days. */
const other = (demo: boolean) => {
  const q = new URLSearchParams(location.search)
  q.delete('day')
  if (demo) q.set('data', 'demo'); else q.delete('data')
  return `${location.pathname}${q.size ? `?${q}` : ''}${location.hash}`
}

export default function DataNote({ info }: { info: DataInfo }) {
  const { t, date } = useT()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    if (!open) return
    const out = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); box.current?.querySelector('button')?.focus() } }
    document.addEventListener('pointerdown', out); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('pointerdown', out); document.removeEventListener('keydown', esc) }
  }, [open])
  const demo = info.kind === 'demo'
  return (
    <span className="data-note" ref={box}>
      <button className={demo ? 'demo' : 'real'} aria-expanded={open} onClick={() => setOpen(!open)}>{t(demo ? 'Demo data' : 'Real data')}</button>
      {open && <span className="data-panel" role="group" aria-label={t('About the data')}>
        {demo ? <span>{t('Made-up numbers for demonstration and testing. Nothing here is a real price, flow or result.')}</span> : <>
          <span>{t('Published prices, measured demand, generation, flows and carbon intensity.')}{info.last_grid_day && ` ${t('Grid data reaches {d}.', { d: date(info.last_grid_day) })}`} {t('Homes and scenarios are simulated.')}</span>
          <span className="data-sources">
            {info.sources.map((s) => <span key={s.id}>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.name}</a> : s.name}<small>{s.licence}</small></span>)}
          </span>
          {Object.keys(info.withheld_prices).length > 0 && <small>{t('Estonia’s price is used by the model but not shown: its source gives no terms for republishing.')}</small>}
        </>}
        {info.demo_available && <a className="data-switch" href={other(!demo)} onClick={(e) => { e.preventDefault(); location.assign(other(!demo)) }}>{t(demo ? 'Show real data' : 'Switch to demo data')}</a>}
      </span>}
    </span>
  )
}
