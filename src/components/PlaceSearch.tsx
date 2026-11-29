import { useId, useMemo, useRef, useState, type ReactNode } from 'react'
import { searchPlaces } from '../lib/search'
import type { Place } from '../lib/types'
import { TEXT } from '../text'
import { CATEGORY } from './icons'

interface Props {
  places: Place[]
  value: Place | null
  onSelect: (place: Place | null) => void
  placeholder: string
  label: string
  icon?: ReactNode
  className?: string
}

/** Accessible combobox: type to filter, arrow keys to move, Enter to pick, Escape to close. */
export function PlaceSearch({ places, value, onSelect, placeholder, label, icon, className = '' }: Props) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const listId = useId()

  const results = useMemo(() => (query ? searchPlaces(places, query, 12) : places), [places, query])

  const pick = (p: Place) => {
    onSelect(p)
    setQuery('')
    setOpen(false)
    inputRef.current?.blur()
  }

  return (
    <div className={`relative ${className}`}>
      <div className="flex items-center gap-2 rounded-md border border-gray-300 bg-white px-2.5 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/20 dark:border-gray-700 dark:bg-gray-800 dark:focus-within:border-sky-500 dark:focus-within:ring-sky-500/20">
        {icon && (
          <span className="shrink-0" aria-hidden>
            {icon}
          </span>
        )}
        <input
          ref={inputRef}
          role="combobox"
          aria-label={label}
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && results[active] ? `${listId}-${active}` : undefined}
          className="h-10 w-full min-w-0 bg-transparent outline-none placeholder:text-gray-400"
          placeholder={placeholder}
          value={open ? query : (value?.name ?? '')}
          onFocus={() => {
            setOpen(true)
            setActive(0)
          }}
          onBlur={() => setTimeout(() => setOpen(false), 120)}
          onChange={(e) => {
            setQuery(e.target.value)
            setActive(0)
            setOpen(true)
          }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
              e.preventDefault()
              setActive((i) => Math.min(i + 1, results.length - 1))
            } else if (e.key === 'ArrowUp') {
              e.preventDefault()
              setActive((i) => Math.max(i - 1, 0))
            } else if (e.key === 'Enter' && results[active]) {
              e.preventDefault()
              pick(results[active])
            } else if (e.key === 'Escape') {
              setOpen(false)
              inputRef.current?.blur()
            }
          }}
        />
        {value && !open && (
          <button
            type="button"
            className="shrink-0 px-1 text-lg leading-none text-gray-500 hover:text-red-600"
            aria-label={`Clear ${label.toLowerCase()}`}
            onClick={() => onSelect(null)}
          >
            &times;
          </button>
        )}
      </div>
      {open && (
        <ul
          id={listId}
          role="listbox"
          className="absolute inset-x-0 top-full z-[1000] mt-1 max-h-64 overflow-y-auto rounded-md border border-gray-200 bg-white py-1 shadow-lg dark:border-gray-700 dark:bg-gray-800"
        >
          {results.length === 0 && <li className="px-2 py-2 text-sm text-gray-500">{TEXT.noMatch(query)}</li>}
          {results.map((p, i) => {
            const c = CATEGORY[p.category]
            return (
              <li
                key={p.id}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                className={`flex cursor-pointer items-center gap-2 px-2 py-1.5 text-sm ${i === active ? 'bg-gray-100 dark:bg-gray-700' : ''}`}
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActive(i)}
                onClick={() => pick(p)}
              >
                <span className="grid size-6 shrink-0 place-items-center rounded-full text-white" style={{ background: c.color }}>
                  <c.Icon size={13} />
                </span>
                <span className="min-w-0">
                  <span className="block truncate">{p.name}</span>
                  <span className="block text-xs text-gray-500 dark:text-gray-400">{c.label}</span>
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
