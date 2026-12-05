import { useEffect, useRef } from 'react'
import type { Category, Place } from '../lib/types'
import { TEXT } from '../text'
import { CATEGORY } from './icons'

/** Collapsible key to the marker colours, listing only the kinds of place that exist. */
export function Legend({ places, folded }: { places: Place[]; folded: boolean }) {
  const present = new Set(places.map((p) => p.category))
  const cats = (Object.keys(CATEGORY) as Category[]).filter((k) => present.has(k))
  const ref = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    // Starts closed (click to open); folds away when a route appears so it does not hide it.
    if (folded && ref.current) ref.current.open = false
  }, [folded])
  return (
    <details ref={ref} className="absolute bottom-6 left-2 z-[500] max-w-[60%] rounded-lg border border-gray-200 bg-white/95 px-2.5 py-1.5 text-xs shadow-sm dark:border-gray-700 dark:bg-gray-900/95">
      <summary className="cursor-pointer font-semibold">{TEXT.legend}</summary>
      <ul className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1">
        {cats.map((k) => {
          const c = CATEGORY[k]
          return (
            <li key={k} className="flex items-center gap-1.5">
              <span className="grid size-4 shrink-0 place-items-center rounded-full text-white" style={{ background: c.color }}>
                <c.Icon size={9} strokeWidth={2.5} />
              </span>
              {c.label}
            </li>
          )
        })}
      </ul>
      <ul className="mt-1.5 flex flex-col gap-1 border-t border-gray-200 pt-1.5 dark:border-gray-700">
        <li className="flex items-center gap-1.5">
          <span className="h-1 w-5 bg-blue-600" /> {TEXT.legendRoute}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="h-1 w-5 bg-gray-500 opacity-70" /> {TEXT.legendOther}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="w-5 border-t-2 border-dotted border-blue-600" /> {TEXT.legendGuess}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="w-5 border-t-4 border-dashed border-red-600" /> {TEXT.legendClosed}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="ml-1 size-2.5 rounded-full border-2 border-gray-900 bg-yellow-400 dark:border-white" /> <span className="ml-1">{TEXT.legendDoor}</span>
        </li>
      </ul>
    </details>
  )
}
