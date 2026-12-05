import { useState, type FormEvent } from 'react'
import { api } from '../api/client'
import type { ModeId, Place } from '../lib/types'
import { TEXT } from '../text'
import { secondaryBtn } from './ui'

interface Props {
  start: Place
  end: Place
  mode: ModeId
  onSaved: () => void
  onError: (e: unknown) => string
}

/** "Save trip" under a route: stores start, destination and mode; the route is recomputed when opened. */
export function SaveTrip({ start, end, mode, onSaved, onError }: Props) {
  const [name, setName] = useState(`${start.name} → ${end.name}`.slice(0, 80))
  const [state, setState] = useState<'idle' | 'busy' | 'saved'>('idle')
  const [error, setError] = useState<string | null>(null)

  const save = async (e: FormEvent) => {
    e.preventDefault()
    setState('busy')
    setError(null)
    try {
      await api('/saved-routes', { method: 'POST', body: { name, source_id: start.id, destination_id: end.id, transport_mode: mode } })
      setState('saved')
      onSaved()
    } catch (err) {
      setError(onError(err))
      setState('idle')
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-1">
      <div className="flex gap-2">
        <input
          aria-label={TEXT.tripName}
          className="h-8 min-w-0 flex-1 rounded-md border border-gray-300 bg-white px-2 text-sm dark:border-gray-700 dark:bg-gray-800"
          value={name}
          maxLength={80}
          required
          onChange={(e) => {
            setName(e.target.value)
            setState('idle')
          }}
        />
        <button type="submit" className={secondaryBtn} disabled={state !== 'idle'}>
          {state === 'saved' ? `✓ ${TEXT.saved}` : TEXT.saveTrip}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-xs text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
    </form>
  )
}
