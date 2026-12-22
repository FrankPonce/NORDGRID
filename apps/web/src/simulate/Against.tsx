// Scenario against baseline, in the same words and order on every scale. Baseline = the same day with nothing changed.
import { useT } from '../i18n'

export type Row = { label: string; was: number; now: number }

export default function Against({ rows, format, note }: { rows: Row[]; format: (x: number) => string; note?: string }) {
  const { t } = useT()
  return (
    <table className="against">
      <thead><tr><td /><th scope="col">{t('As it was')}</th><th scope="col">{t('Scenario')}</th><th scope="col">{t('Change')}</th></tr></thead>
      <tbody>{rows.map((r) => {
        const d = Math.round((r.now - r.was) * 100) / 100
        return <tr key={r.label}><th scope="row">{r.label}</th><td>{format(r.was)}</td><td><b>{format(r.now)}</b></td><td>{d === 0 ? '0' : `${d > 0 ? '+' : '−'}${format(Math.abs(d))}`}</td></tr>
      })}</tbody>
      {note && <caption>{note}</caption>}
    </table>
  )
}
