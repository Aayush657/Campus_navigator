import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Session } from '../api/session'
import type { Page, Report, SavedRoute } from '../api/types'
import { formatDistance } from '../lib/instructions'
import type { Network } from '../lib/types'
import { TEXT } from '../text'
import { AdminReviews } from './AdminReviews'
import { AuthForm } from './AuthForm'
import { card, secondaryBtn } from './ui'

interface Props {
  session: Session
  net: Network
  onOpenTrip: (trip: SavedRoute) => void
  /** Changes whenever a trip is saved elsewhere, so the list reloads. */
  refreshKey: number
}

export function StatusBadge({ status }: { status: Report['status'] }) {
  const colour = {
    pending: 'bg-amber-100 text-amber-900 dark:bg-amber-900 dark:text-amber-100',
    approved: 'bg-emerald-100 text-emerald-900 dark:bg-emerald-900 dark:text-emerald-100',
    rejected: 'bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-200',
    resolved: 'bg-sky-100 text-sky-900 dark:bg-sky-900 dark:text-sky-100',
  }[status]
  return <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${colour}`}>{TEXT.statuses[status]}</span>
}

export function AccountPanel({ session, net, onOpenTrip, refreshKey }: Props) {
  const [trips, setTrips] = useState<SavedRoute[] | null>(null)
  const [reports, setReports] = useState<Report[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const user = session.user
  const { handleError } = session
  const reportError = useCallback((e: unknown) => setError(handleError(e)), [handleError])

  const load = useCallback(async () => {
    try {
      const [t, r] = await Promise.all([api<Page<SavedRoute>>('/saved-routes?limit=50'), api<Page<Report>>('/reports?limit=20')])
      setTrips(t.items)
      setReports(r.items)
      setError(null)
    } catch (e) {
      reportError(e)
    }
  }, [reportError])

  useEffect(() => {
    if (user) void load()
  }, [user, load, refreshKey])

  if (!user)
    return (
      <section className={card}>
        <AuthForm session={session} />
      </section>
    )

  const remove = async (id: number) => {
    try {
      await api(`/saved-routes/${id}`, { method: 'DELETE' })
      setTrips((ts) => ts?.filter((t) => t.id !== id) ?? null)
    } catch (e) {
      reportError(e)
    }
  }
  const placeName = (id: string | null) => (id ? (net.placeById.get(id)?.name ?? id) : '')

  return (
    <>
      <section className={`${card} flex items-center justify-between gap-2`}>
        <p className="text-sm">{TEXT.signedInAs(user.display_name)}</p>
        <button type="button" className={secondaryBtn} onClick={session.logout}>
          {TEXT.signOut}
        </button>
      </section>
      {error && (
        <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200">
          {error}
        </p>
      )}

      <section className={card}>
        <h2 className="mb-2 font-semibold">{TEXT.savedTrips}</h2>
        {trips === null ? (
          <p className="text-sm text-gray-500">...</p>
        ) : trips.length === 0 ? (
          <p className="text-sm text-gray-500 dark:text-gray-400">{TEXT.noSavedTrips}</p>
        ) : (
          <ul className="flex flex-col divide-y divide-gray-200 dark:divide-gray-800">
            {trips.map((t) => (
              <li key={t.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                <span className="min-w-0">
                  <span className="block truncate font-medium">{t.name}</span>
                  <span className="block truncate text-xs text-gray-500 dark:text-gray-400">
                    {placeName(t.source_id)} → {placeName(t.destination_id)} · {TEXT.modes[t.transport_mode]} · {formatDistance(t.distance_m)}
                  </span>
                </span>
                <span className="flex shrink-0 gap-1">
                  <button type="button" className={secondaryBtn} onClick={() => onOpenTrip(t)}>
                    {TEXT.open}
                  </button>
                  <button type="button" className={secondaryBtn} onClick={() => remove(t.id)} aria-label={`${TEXT.delete} ${t.name}`}>
                    {TEXT.delete}
                  </button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className={card}>
        <h2 className="mb-2 font-semibold">{TEXT.myReports}</h2>
        {reports === null ? null : reports.length === 0 ? (
          <p className="text-sm text-gray-500 dark:text-gray-400">{TEXT.noReports}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {reports.map((r) => (
              <li key={r.id} className="text-sm">
                <span className="flex items-center gap-2">
                  <StatusBadge status={r.status} />
                  <span className="font-medium">{TEXT.reportCategories[r.category]}</span>
                </span>
                <span className="block text-xs text-gray-500 dark:text-gray-400">
                  {r.location_id ? placeName(r.location_id) : `Path ${r.segment_id}`} · {r.description}
                </span>
                {r.review_note && <span className="block text-xs italic text-gray-500">“{r.review_note}”</span>}
              </li>
            ))}
          </ul>
        )}
      </section>

      {user.role === 'admin' && <AdminReviews net={net} onError={reportError} />}
    </>
  )
}
