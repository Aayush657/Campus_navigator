import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Page, Report } from '../api/types'
import type { Network } from '../lib/types'
import { TEXT } from '../text'
import { StatusBadge } from './AccountPanel'
import { card, secondaryBtn } from './ui'

const CLOSES_PATH = new Set(['blocked_path', 'construction', 'inaccessible_path'])

/** Administrator queue: pending reports to approve or reject, approved ones to mark fixed. */
export function AdminReviews({ net, onError }: { net: Network; onError: (e: unknown) => void }) {
  const [pending, setPending] = useState<Report[]>([])
  const [approved, setApproved] = useState<Report[]>([])
  const [notes, setNotes] = useState<Record<number, string>>({})
  const [until, setUntil] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState<number | null>(null)

  const load = useCallback(async () => {
    try {
      const [p, a] = await Promise.all([api<Page<Report>>('/admin/reports?status=pending'), api<Page<Report>>('/admin/reports?status=approved')])
      setPending(p.items)
      setApproved(a.items)
    } catch (e) {
      onError(e)
    }
  }, [onError])

  useEffect(() => {
    void load()
  }, [load])

  const act = async (r: Report, action: 'approve' | 'reject' | 'resolve') => {
    setBusy(r.id)
    try {
      const body: Record<string, string> = {}
      if (notes[r.id]) body.note = notes[r.id]
      // <input type="datetime-local"> has no timezone; new Date() reads it as local time.
      if (action === 'approve' && until[r.id]) body.ends_at = new Date(until[r.id]).toISOString()
      await api(`/admin/reports/${r.id}/${action}`, { method: 'POST', body })
      await load()
    } catch (e) {
      onError(e)
    } finally {
      setBusy(null)
    }
  }

  const target = (r: Report) => (r.location_id ? (net.placeById.get(r.location_id)?.name ?? r.location_id) : `Path ${r.segment_id}`)
  const field = 'mt-1 w-full rounded-md border border-gray-300 bg-white px-2 py-1 text-sm dark:border-gray-700 dark:bg-gray-800'

  return (
    <section className={card}>
      <h2 className="mb-2 font-semibold">{TEXT.review}</h2>
      {pending.length === 0 && <p className="text-sm text-gray-500 dark:text-gray-400">{TEXT.noPending}</p>}
      <ul className="flex flex-col gap-3">
        {pending.map((r) => (
          <li key={r.id} className="rounded-md border border-gray-200 p-2 text-sm dark:border-gray-700">
            <p className="flex items-center gap-2">
              <StatusBadge status={r.status} />
              <span className="font-medium">{TEXT.reportCategories[r.category]}</span>
            </p>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              {target(r)} · {new Date(r.created_at).toLocaleString()}
            </p>
            <p className="my-1">{r.description}</p>
            <label className="block text-xs">
              {TEXT.reviewNote}
              <input className={field} value={notes[r.id] ?? ''} maxLength={500} onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })} />
            </label>
            {CLOSES_PATH.has(r.category) && r.segment_id && (
              <label className="mt-1 block text-xs">
                {TEXT.closureUntil}
                <input type="datetime-local" className={field} value={until[r.id] ?? ''} onChange={(e) => setUntil({ ...until, [r.id]: e.target.value })} />
              </label>
            )}
            <div className="mt-2 flex gap-2">
              <button type="button" className={`${secondaryBtn} flex-1`} disabled={busy === r.id} onClick={() => act(r, 'approve')}>
                {TEXT.approve}
              </button>
              <button type="button" className={`${secondaryBtn} flex-1`} disabled={busy === r.id} onClick={() => act(r, 'reject')}>
                {TEXT.reject}
              </button>
            </div>
          </li>
        ))}
      </ul>

      {approved.length > 0 && (
        <>
          <h3 className="mb-1 mt-4 text-sm font-semibold">{TEXT.approvedReports}</h3>
          <ul className="flex flex-col gap-2">
            {approved.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-2 text-sm">
                <span className="min-w-0 truncate">
                  {TEXT.reportCategories[r.category]} · {target(r)}
                </span>
                <button type="button" className={secondaryBtn} disabled={busy === r.id} onClick={() => act(r, 'resolve')}>
                  {TEXT.resolve}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
