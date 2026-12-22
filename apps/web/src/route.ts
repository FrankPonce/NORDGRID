// Where in the app we are. Three places, three scales; every address NORDGRID ever had still opens the right one.
import { useEffect, useRef, useState } from 'react'
import { leave } from './scene/leaving'

export type Place =
  | 'explore' | 'explore/day' | 'explore/forecast'
  | 'simulate/market' | 'simulate/market/compare' | 'simulate/community'
  | 'simulate/household' | 'simulate/household/appliances' | 'simulate/household/investment'
  | 'research'
export type Scale = 'market' | 'community' | 'household'

const PLACES: Place[] = ['explore', 'explore/day', 'explore/forecast', 'simulate/market', 'simulate/market/compare', 'simulate/community',
  'simulate/household', 'simulate/household/appliances', 'simulate/household/investment', 'research']
/** Addresses from before the consolidation. Keep them: people and documents link to them. */
export const OLD: Record<string, Place> = {
  overview: 'explore', market: 'simulate/market', compare: 'simulate/market/compare', home: 'simulate/household', everyday: 'simulate/household/appliances',
  community: 'simulate/community', tomorrow: 'explore/forecast', lab: 'research', simulate: 'simulate/market',
}

export function placeOf(hash = location.hash, search = location.search): Place {
  const h = hash.slice(1), q = new URLSearchParams(search), sheet = q.get('sheet')
  if ((PLACES as string[]).includes(h)) return h as Place
  if (h in OLD) return h === 'home' && sheet === 'invest' ? 'simulate/household/investment' : OLD[h]
  if (sheet === 'lab') return 'research'
  if (sheet === 'invest') return 'simulate/household/investment'
  if (sheet === 'brief') return 'explore/day'
  return q.has('day') ? 'simulate/household' : 'explore'
}

export const scaleOf = (p: Place): Scale | null => (p.startsWith('simulate/') ? (p.split('/')[1] as Scale) : null)
export const areaOf = (p: Place) => p.split('/')[0] as 'explore' | 'simulate' | 'research'
export const go = (p: Place) => { location.hash = p }

export function usePlace(): Place {
  const [place, set] = useState<Place>(placeOf)
  const shown = useRef(place)
  useEffect(() => {
    // the address bar always shows the current name of the place, so what people copy is the new address
    const settle = () => {
      const p = placeOf()
      const q = new URLSearchParams(location.search)
      if (location.hash.slice(1) !== p || q.has('sheet')) {
        q.delete('sheet')
        history.replaceState(null, '', `${location.pathname}${q.size ? `?${q}` : ''}#${p}`)
      }
      if (shown.current !== p) leave.now(shown.current, p) // while the old scene is still on screen
      shown.current = p
      set(p)
    }
    settle()
    window.addEventListener('hashchange', settle)
    return () => window.removeEventListener('hashchange', settle)
  }, [])
  return place
}
