// Finnish and English. Keys are the English sentences, so a missing translation shows English, never a blank or a code.
import { createContext, useContext } from 'react'
import { fi } from './fi'

export type Lang = 'en' | 'fi'
export const Language = createContext<Lang>('en')

export function initialLang(): Lang {
  const q = new URLSearchParams(location.search).get('lang')
  if (q === 'fi' || q === 'en') return q
  try { const s = localStorage.getItem('lang'); if (s === 'fi' || s === 'en') return s } catch { /* storage blocked */ }
  return 'en'
}

const LOCALE = { en: 'en-GB', fi: 'fi-FI' }

export function translator(lang: Lang) {
  const loc = LOCALE[lang]
  const num = (x: number, d = 0) => x.toLocaleString(loc, { minimumFractionDigits: d, maximumFractionDigits: d }).replace('-', '−')
  return {
    lang,
    /** t('Save {x}', { x: '1 €' }) */
    t: (s: string, v?: Record<string, string | number>) => ((lang === 'fi' && fi[s]) || s).replace(/\{(\w+)\}/g, (_, k) => String(v?.[k] ?? `{${k}}`)),
    num,
    eur: (x: number, d = 2) => (lang === 'fi' ? `${num(x, d)} €` : `${x < 0 ? '−' : ''}€${num(Math.abs(x), d)}`),
    date: (ymd: string) => new Date(`${ymd}T12:00:00Z`).toLocaleDateString(loc, { weekday: 'short', day: 'numeric', month: lang === 'fi' ? 'numeric' : 'short', year: 'numeric', timeZone: 'UTC' }),
    time: (iso: string) => new Date(iso).toLocaleTimeString(loc, { timeZone: 'Europe/Helsinki', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }),
    month: (ym: string) => new Date(`${ym}-15T12:00:00Z`).toLocaleDateString(loc, { month: 'short', timeZone: 'UTC' }),
  }
}
export const useT = () => translator(useContext(Language))
