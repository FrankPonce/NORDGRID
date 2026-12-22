import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { shiftDay } from '../start'

/** One day control for the reading pages. `ahead` allows days whose prices are published but not over yet. */
export default function DayPicker({ day, onDay, label }: { day: string; onDay: (d: string) => void; label: string }) {
  const { t, date } = useT()
  const [max, setMax] = useState<string | null>(null)
  useEffect(() => { void api.lastPriceDay().then(setMax) }, [])
  return (
    <div className="day-picker" role="group" aria-label={label}>
      <button className="tok" onClick={() => onDay(shiftDay(day, -1))} aria-label={t('Previous day')}><ChevronLeft size={16} /></button>
      <output aria-live="polite">{date(day)}</output>
      <button className="tok" onClick={() => onDay(shiftDay(day, 1))} disabled={max != null && day >= max} aria-label={t('Next day')}><ChevronRight size={16} /></button>
    </div>
  )
}
