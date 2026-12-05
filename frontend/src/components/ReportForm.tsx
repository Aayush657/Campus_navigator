import { useState, type FormEvent } from 'react'
import { api } from '../api/client'
import type { ReportCategory } from '../api/types'
import type { Place } from '../lib/types'
import { TEXT } from '../text'
import { PlaceSearch } from './PlaceSearch'
import { card, primaryBtn, secondaryBtn } from './ui'

const PATH_CATEGORIES: ReportCategory[] = ['blocked_path', 'construction', 'inaccessible_path', 'incorrect_connection']

interface Props {
  places: Place[]
  /** The path segment picked on the map, if any. */
  segment: string | null
  picking: boolean
  onPick: () => void
  onClose: () => void
  onError: (e: unknown) => string
}

export function ReportForm({ places, segment, picking, onPick, onClose, onError }: Props) {
  const [category, setCategory] = useState<ReportCategory>('blocked_path')
  const [description, setDescription] = useState('')
  const [place, setPlace] = useState<Place | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const aboutPath = PATH_CATEGORIES.includes(category)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api('/reports', {
        method: 'POST',
        body: { category, description, ...(aboutPath ? { segment_id: segment } : { location_id: place?.id }) },
      })
      setSent(true)
    } catch (err) {
      setError(onError(err))
    } finally {
      setBusy(false)
    }
  }

  if (sent)
    return (
      <section className={`${card} flex flex-col gap-3`} role="status">
        <p className="text-sm">{TEXT.reportSent}</p>
        <button type="button" className={secondaryBtn} onClick={onClose}>
          {TEXT.backToMap}
        </button>
      </section>
    )

  const field = 'mt-1 w-full rounded-md border border-gray-300 bg-white px-2.5 py-2 font-normal dark:border-gray-700 dark:bg-gray-800'
  return (
    <form onSubmit={submit} className={`${card} flex flex-col gap-3`}>
      <h2 className="text-lg font-bold">{TEXT.reportTitle}</h2>
      <label className="text-sm font-medium">
        {TEXT.reportCategory}
        <select className={field} value={category} onChange={(e) => setCategory(e.target.value as ReportCategory)}>
          {(Object.keys(TEXT.reportCategories) as ReportCategory[]).map((c) => (
            <option key={c} value={c}>
              {TEXT.reportCategories[c]}
            </option>
          ))}
        </select>
      </label>

      {aboutPath ? (
        <div className="text-sm font-medium">
          {TEXT.reportPath}
          <div className="mt-1 flex items-center gap-2">
            <button type="button" className={secondaryBtn} onClick={onPick} aria-pressed={picking}>
              {TEXT.pickPath}
            </button>
            <span className="text-xs font-normal text-gray-600 dark:text-gray-400" aria-live="polite">
              {picking ? TEXT.pickingPath : segment ? TEXT.pathPicked(segment) : ''}
            </span>
          </div>
        </div>
      ) : (
        <label className="text-sm font-medium">
          {TEXT.reportPlace}
          <PlaceSearch places={places} value={place} onSelect={setPlace} label={TEXT.reportPlace} placeholder={TEXT.fromPlaceholder} className="mt-1 font-normal" />
        </label>
      )}

      <label className="text-sm font-medium">
        {TEXT.reportDescription}
        <textarea className={field} rows={3} value={description} onChange={(e) => setDescription(e.target.value)} required minLength={5} maxLength={1000} />
      </label>

      {error && (
        <p role="alert" className="rounded-md bg-red-50 p-2 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button type="button" className={`${secondaryBtn} flex-1`} onClick={onClose}>
          {TEXT.cancel}
        </button>
        <button type="submit" className={`${primaryBtn} flex-1`} disabled={busy || (aboutPath ? !segment : !place)}>
          {TEXT.submitReport}
        </button>
      </div>
    </form>
  )
}
