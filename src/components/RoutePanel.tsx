import { ArrowLeft, ArrowRight, ArrowUpLeft, ArrowUpRight, CircleDot, Eye, Flag } from 'lucide-react'
import { formatDistance, type Step } from '../lib/instructions'
import { MODES } from '../lib/modes'
import type { Route } from '../lib/router'
import { TEXT } from '../text'
import { secondaryBtn } from './ui'

export function formatDuration(seconds: number): string {
  const min = Math.max(1, Math.round(seconds / 60))
  return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${min % 60} min`
}

function StepIcon({ step }: { step: Step }) {
  if (step.kind === 'start') return <CircleDot size={22} className="shrink-0 text-emerald-600" />
  if (step.kind === 'arrive') return <Flag size={22} className="shrink-0 text-rose-600" />
  if (step.kind === 'pass') return <Eye size={22} className="shrink-0 text-gray-500" />
  const t = step.turn ?? ''
  const Icon = t.startsWith('slight') ? (t.endsWith('left') ? ArrowUpLeft : ArrowUpRight) : t.endsWith('left') ? ArrowLeft : ArrowRight
  return <Icon size={22} className="shrink-0 text-blue-600" />
}

interface Props {
  route: Route
  /** The route not currently shown (the alternative, or the shortest when the alternative is shown). */
  other: Route | null
  showingAlternative: boolean
  onToggleAlternative: () => void
  steps: Step[]
  step: number
  onStep: (i: number) => void
  onClear: () => void
}


export function RoutePanel({ route, other, showingAlternative, onToggleAlternative, steps, step, onStep, onClear }: Props) {
  const mode = MODES[route.mode]
  const s = steps[step]
  const next = steps[step + 1]

  return (
    <section aria-label="Route" className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-xs text-gray-500 dark:text-gray-400">{showingAlternative ? TEXT.alternativeRoute : TEXT.shortestRoute}</p>
          <h2 className="font-bold">
            {route.start.name} &rarr; {route.end.name}
          </h2>
        </div>
        <button type="button" onClick={onClear} className={secondaryBtn}>
          {TEXT.clearRoute}
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2">
        {[
          [TEXT.distance, formatDistance(route.distance)],
          [TEXT.time, formatDuration(route.seconds)],
        ].map(([label, value]) => (
          <div key={label} className="rounded-md bg-gray-100 px-3 py-2 dark:bg-gray-800">
            <div className="text-xs text-gray-500 dark:text-gray-400">{label}</div>
            <div className="text-lg font-bold">{value}</div>
          </div>
        ))}
      </div>
      <p className="-mt-1 text-xs text-gray-500 dark:text-gray-400">
        {TEXT.timeNote(mode.speedKmh)} {route.estimatedDistance > 0 && TEXT.estimatedNote(formatDistance(route.estimatedDistance))}
      </p>

      {other && (
        <button type="button" onClick={onToggleAlternative} className="text-left text-sm text-blue-700 underline dark:text-blue-400">
          {showingAlternative ? TEXT.showShortest(formatDistance(other.distance), formatDuration(other.seconds)) : TEXT.showAlternative(formatDistance(other.distance), formatDuration(other.seconds))}
        </button>
      )}

      {/* One step at a time: press Next when you reach it. */}
      {s && (
        <div className="rounded-lg border border-gray-200 p-3 dark:border-gray-700" aria-live="polite">
          <div className="mb-2 flex items-center justify-between text-xs text-gray-500 dark:text-gray-400">
            <span>{TEXT.stepOf(step + 1, steps.length)}</span>
            {step > 0 && (
              <button type="button" className="underline" onClick={() => onStep(0)}>
                {TEXT.backToStart}
              </button>
            )}
          </div>
          <div className="h-1.5 rounded bg-gray-200 dark:bg-gray-700">
            <div className="h-full rounded bg-brand dark:bg-sky-500" style={{ width: `${(100 * step) / Math.max(1, steps.length - 1)}%` }} />
          </div>

          <div className="my-3 flex min-h-14 items-start gap-2">
            <StepIcon step={s} />
            <p>
              {s.text}
              {s.estimated && <span className="ml-1 text-xs text-amber-600">({TEXT.approx})</span>}
            </p>
          </div>

          <div className="grid grid-cols-3 divide-x divide-gray-200 rounded-md border border-gray-200 text-center dark:divide-gray-700 dark:border-gray-700">
            {[
              [TEXT.done, formatDistance(s.distance)],
              [TEXT.toNext, next ? formatDistance(next.distance - s.distance) : '-'],
              [TEXT.left, formatDistance(route.distance - s.distance)],
            ].map(([label, value]) => (
              <div key={label} className="px-1 py-1.5">
                <div className="text-[11px] text-gray-500 dark:text-gray-400">{label}</div>
                <div className="font-bold">{value}</div>
              </div>
            ))}
          </div>

          <div className="mt-3 flex gap-2">
            <button type="button" className={`${secondaryBtn} flex-1`} disabled={step === 0} onClick={() => onStep(step - 1)}>
              &larr; {TEXT.previous}
            </button>
            <button
              type="button"
              className={`${secondaryBtn} flex-1 border-brand bg-brand font-semibold text-white hover:bg-brand-light dark:border-brand dark:bg-brand dark:hover:bg-brand-light`}
              disabled={!next}
              onClick={() => onStep(step + 1)}
            >
              {TEXT.next} &rarr;
            </button>
          </div>
        </div>
      )}

      <p className="text-xs text-gray-500 dark:text-gray-400">{TEXT.pathsNote}</p>
    </section>
  )
}
