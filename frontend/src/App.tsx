import { useEffect, useMemo, useState } from 'react'
import type L from 'leaflet'
import { ArrowUpDown, Map as MapIcon, Maximize, Moon, Sun, UserRound } from 'lucide-react'
import campus from './data/campus.json'
import edits from './data/edits.json'
import { manualNodes, manualPlaces, manualWays } from './data/manual'
import { buildNetwork } from './lib/network'
import { api } from './api/client'
import { planRoute, type Planned } from './api/routing'
import { useSession } from './api/session'
import type { ActiveClosure, SavedRoute } from './api/types'
import { AccountPanel } from './components/AccountPanel'
import { ReportForm } from './components/ReportForm'
import { SaveTrip } from './components/SaveTrip'
import type { CampusData, Edits, ModeId, Place } from './lib/types'
import { TEXT } from './text'
import { Legend } from './components/Legend'
import { MapView, showWholeCampus, type Focus } from './components/MapView'
import { ModeSelector } from './components/ModeSelector'
import { PlaceSearch } from './components/PlaceSearch'
import { formatDuration, RoutePanel } from './components/RoutePanel'
import { formatDistance } from './lib/instructions'
import { card, primaryBtn, secondaryBtn } from './components/ui'
import { CATEGORY } from './components/icons'

const manual = { nodes: manualNodes, ways: manualWays, places: manualPlaces }
const headerBtn = 'flex items-center gap-1.5 rounded-md border border-white/30 px-2.5 py-1 text-sm hover:bg-white/10'
const dot = (color: string) => <span className={`block size-2.5 rounded-full ${color}`} />

export default function App() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'))
  const net = useMemo(() => buildNetwork(campus as unknown as CampusData, manual, edits as unknown as Edits), [])

  const [map, setMap] = useState<L.Map | null>(null)
  const [mode, setMode] = useState<ModeId>('walk')
  const [start, setStart] = useState<Place | null>(null)
  const [end, setEnd] = useState<Place | null>(null)
  // Once a route has been requested, it follows changes to mode, start and destination.
  const [requested, setRequested] = useState(false)
  const [showAlt, setShowAlt] = useState(false)
  const [focus, setFocus] = useState<Focus | null>(null)
  const [step, setStep] = useState(0)

  const session = useSession()
  const online = session.status === 'online'
  const [view, setView] = useState<'plan' | 'account' | 'report'>('plan')
  const [picking, setPicking] = useState(false)
  const [pickedSegment, setPickedSegment] = useState<string | null>(null)
  const [closures, setClosures] = useState<ActiveClosure[]>([])
  const [tripsChanged, setTripsChanged] = useState(0)
  // Bumped when coming back to the map, so the route is planned again with the closures in force now.
  const [replan, setReplan] = useState(0)

  // Routes come from the backend when it is reachable, otherwise from the engine in the browser.
  const [outcome, setOutcome] = useState<Planned | null>(null)
  const [walkOutcome, setWalkOutcome] = useState<Planned | null>(null)
  const [loading, setLoading] = useState(false)
  const [routeError, setRouteError] = useState<string | null>(null)
  useEffect(() => {
    setOutcome(null)
    setWalkOutcome(null)
    setRouteError(null)
    if (!requested || !start || !end || session.status === 'checking') return
    const abort = new AbortController()
    setLoading(true)
    Promise.all([
      planRoute(net, start.id, end.id, mode, online, abort.signal),
      // When cycling or skateboarding, also plan the walk, to suggest it when it is quicker.
      mode !== 'walk' ? planRoute(net, start.id, end.id, 'walk', online, abort.signal) : null,
    ])
      .then(([main, walking]) => {
        setOutcome(main)
        setWalkOutcome(walking)
      })
      .catch((e: unknown) => {
        if (!abort.signal.aborted) setRouteError(e instanceof Error ? e.message : String(e))
      })
      .finally(() => !abort.signal.aborted && setLoading(false))
    return () => abort.abort()
  }, [net, requested, start, end, mode, online, session.status, replan])

  // Closed paths for the map; refreshed whenever a route is planned or the map view comes back.
  useEffect(() => {
    if (!online || view !== 'plan') return
    api<ActiveClosure[]>('/closures').then(setClosures, () => setClosures([]))
  }, [online, view, outcome])

  const planned = outcome?.ok ? outcome : null
  const primary = planned?.primary.route ?? null
  const walk = walkOutcome?.ok && (!primary || walkOutcome.primary.route.seconds < primary.seconds) ? walkOutcome.primary.route : null
  const alternative = planned?.alternative?.route ?? null
  const shownOption = showAlt && planned?.alternative ? planned.alternative : (planned?.primary ?? null)
  const shown = shownOption?.route ?? null
  const other = shown === primary ? alternative : primary
  const steps = shownOption?.steps ?? []
  const popular = useMemo(() => TEXT.popularPlaces.map((n) => net.places.find((p) => p.name === n)).filter((p) => p !== undefined), [net])

  const resetView = () => {
    setShowAlt(false)
    setStep(0)
    setFocus(null)
  }
  const choose = (setter: (p: Place | null) => void) => (p: Place | null) => {
    setter(p)
    resetView()
  }
  const openTrip = (trip: SavedRoute) => {
    setStart(net.placeById.get(trip.source_id) ?? null)
    setEnd(net.placeById.get(trip.destination_id) ?? null)
    setMode(trip.transport_mode)
    setRequested(true)
    resetView()
    setView('plan')
  }
  const backToMap = () => {
    setView('plan')
    setPicking(false)
    setPickedSegment(null)
    setReplan((n) => n + 1)
  }
  const toggleTheme = () => {
    document.documentElement.classList.toggle('dark', !dark)
    localStorage.setItem('theme', dark ? 'light' : 'dark')
    setDark(!dark)
  }

  return (
    <div className="flex h-dvh flex-col bg-gray-50 text-gray-900 dark:bg-gray-950 dark:text-gray-100">
      <header className="flex items-center justify-between gap-2 bg-brand px-3 py-2 text-white sm:px-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/15">
            <MapIcon size={20} />
          </span>
          <h1 className="min-w-0 truncate text-base font-bold leading-tight sm:text-lg">{TEXT.appTitle}</h1>
        </div>
        <div className="flex shrink-0 gap-1.5">
          {online && (
            <button type="button" className={headerBtn} onClick={() => (view === 'account' ? backToMap() : setView('account'))} aria-pressed={view === 'account'} aria-label={session.user ? `${TEXT.account}: ${session.user.display_name}` : TEXT.signIn}>
              <UserRound size={14} />
              <span className="hidden sm:inline">{session.user ? session.user.display_name : TEXT.signIn}</span>
            </button>
          )}
          <button type="button" className={headerBtn} onClick={toggleTheme} aria-pressed={dark} aria-label={dark ? TEXT.lightMode : TEXT.darkMode}>
            {dark ? <Sun size={14} /> : <Moon size={14} />}
            <span className="hidden sm:inline">{dark ? TEXT.lightMode : TEXT.darkMode}</span>
          </button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <main className="relative h-[45dvh] shrink-0 md:order-2 md:m-3 md:ml-0 md:h-auto md:flex-1 md:overflow-hidden md:rounded-xl md:border md:border-gray-200 md:shadow-sm md:dark:border-gray-800">
          <MapView
            onReady={setMap}
            net={net}
            dark={dark}
            start={start}
            end={end}
            route={shown}
            otherRoute={other}
            onSelectOther={() => setShowAlt((v) => !v)}
            focus={focus}
            onSetStart={choose(setStart)}
            onSetEnd={choose(setEnd)}
            closures={closures}
            onPickSegment={
              picking
                ? (seg) => {
                    setPickedSegment(seg)
                    setPicking(false)
                  }
                : null
            }
            pickedSegment={view === 'report' ? pickedSegment : null}
          />
          <Legend places={net.places} folded={shown !== null} />
          <button
            type="button"
            className="absolute right-2 top-14 z-[500] flex items-center gap-1 rounded-md border border-gray-300 bg-white px-2 py-1 text-xs shadow-sm hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:hover:bg-gray-700"
            onClick={() => map && showWholeCampus(map, net)}
          >
            <Maximize size={12} />
            {TEXT.wholeCampus}
          </button>
        </main>

        <aside className="min-h-0 flex-1 overflow-y-auto p-3 md:order-1 md:w-[380px] md:flex-none">
          <div className="flex flex-col gap-3">
            {view !== 'plan' && (
              <button type="button" className={`${secondaryBtn} self-start`} onClick={backToMap}>
                &larr; {TEXT.backToMap}
              </button>
            )}
            {view === 'account' && <AccountPanel session={session} net={net} onOpenTrip={openTrip} refreshKey={tripsChanged} />}
            {view === 'report' && (
              <ReportForm
                places={net.places}
                segment={pickedSegment}
                picking={picking}
                onPick={() => setPicking(true)}
                onClose={backToMap}
                onError={session.handleError}
              />
            )}
            {view === 'plan' && (
              <>
              <section className={`${card} flex flex-col gap-3`}>
                <h2 className="text-lg font-bold">{TEXT.planTrip}</h2>
                <div className="flex flex-col gap-1">
                  <label className="text-sm font-medium">
                    {TEXT.from}
                    <PlaceSearch places={net.places} value={start} onSelect={choose(setStart)} label={TEXT.from} placeholder={TEXT.fromPlaceholder} icon={dot('bg-emerald-600')} className="mt-1 font-normal" />
                  </label>
                  <button
                    type="button"
                    className="flex items-center gap-1 self-end rounded px-1.5 py-0.5 text-xs text-gray-600 hover:bg-gray-100 hover:text-gray-900 disabled:opacity-40 dark:text-gray-400 dark:hover:bg-gray-700 dark:hover:text-white"
                    disabled={!start && !end}
                    onClick={() => {
                      setStart(end)
                      setEnd(start)
                      resetView()
                    }}
                  >
                    <ArrowUpDown size={12} /> {TEXT.swap}
                  </button>
                  <label className="text-sm font-medium">
                    {TEXT.to}
                    <PlaceSearch places={net.places} value={end} onSelect={choose(setEnd)} label={TEXT.to} placeholder={TEXT.toPlaceholder} icon={dot('bg-rose-600')} className="mt-1 font-normal" />
                  </label>
                </div>

                <ModeSelector
                  value={mode}
                  onChange={(m) => {
                    setMode(m)
                    resetView()
                  }}
                />

                {!primary && (
                  <button
                    type="button"
                    disabled={!start || !end || loading}
                    onClick={() => {
                      setRequested(true)
                      resetView()
                    }}
                    className={primaryBtn}
                  >
                    {loading ? TEXT.finding : TEXT.findRoute}
                  </button>
                )}
              </section>

              {(routeError || (outcome && !outcome.ok)) && (
                <p role="alert" className="rounded-lg border border-amber-400 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
                  {routeError ?? (outcome && !outcome.ok ? outcome.message : '')}
                </p>
              )}

              {walk && (
                <div role="status" className="flex flex-col gap-2 rounded-lg border border-sky-300 bg-sky-50 p-3 text-sm text-sky-900 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-100">
                  <p>
                    {primary
                      ? TEXT.walkFaster(TEXT.modes[mode].toLowerCase(), formatDuration(primary.seconds), formatDistance(primary.distance), formatDuration(walk.seconds), formatDistance(walk.distance))
                      : TEXT.walkInstead(formatDuration(walk.seconds), formatDistance(walk.distance))}
                  </p>
                  <button
                    type="button"
                    className="self-start rounded-md bg-brand px-3 py-1 text-sm font-semibold text-white hover:bg-brand-light"
                    onClick={() => {
                      setMode('walk')
                      resetView()
                    }}
                  >
                    🚶 {TEXT.switchToWalk}
                  </button>
                </div>
              )}

              {shown && (
                <div className={card}>
                  <RoutePanel
                    route={shown}
                    other={other}
                    showingAlternative={shown === alternative}
                    onToggleAlternative={() => {
                      setShowAlt((v) => !v)
                      setStep(0)
                      setFocus(null)
                    }}
                    steps={steps}
                    step={Math.min(step, steps.length - 1)}
                    onStep={(i) => {
                      setStep(i)
                      setFocus({ at: steps[i].at, key: Date.now() })
                    }}
                    onClear={() => {
                      setRequested(false)
                      setStart(null)
                      setEnd(null)
                      resetView()
                    }}
                  />
                  {planned && (planned.source === 'device' || planned.closures > 0) && (
                    <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">
                      {planned.source === 'device' ? TEXT.offlineNote : TEXT.closuresNote(planned.closures)}
                    </p>
                  )}
                  {online && (
                    <div className="mt-3 flex flex-col gap-2 border-t border-gray-200 pt-3 dark:border-gray-800">
                      {session.user ? (
                        <>
                          {start && end && (
                            <SaveTrip start={start} end={end} mode={mode} onSaved={() => setTripsChanged((n) => n + 1)} onError={session.handleError} />
                          )}
                          <button type="button" className={`${secondaryBtn} self-start`} onClick={() => setView('report')}>
                            {TEXT.reportProblem}
                          </button>
                        </>
                      ) : (
                        <p className="text-xs text-gray-500 dark:text-gray-400">
                          <button type="button" className="text-blue-700 underline dark:text-blue-400" onClick={() => setView('account')}>
                            {TEXT.signIn}
                          </button>{' '}
                          · {TEXT.signInToSave}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )}

              {!shown && popular.length > 0 && (
                <section className={card}>
                  <h2 className="mb-2 text-sm font-semibold">{TEXT.popular}</h2>
                  <div className="flex flex-wrap gap-1.5">
                    {popular.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        className="flex items-center gap-1.5 rounded-full border border-gray-300 px-3 py-1 text-sm hover:border-brand hover:bg-gray-50 dark:border-gray-700 dark:hover:border-sky-500 dark:hover:bg-gray-800"
                        // Fills From first, then To.
                        onClick={() => (start ? choose(setEnd) : choose(setStart))(p)}
                      >
                        <span className="size-2 rounded-full" style={{ background: CATEGORY[p.category].color }} />
                        {p.name}
                      </button>
                    ))}
                  </div>
                </section>
              )}

              {!shown && (
                <section className={`${card} text-sm`}>
                  <h2 className="mb-2 font-semibold">{TEXT.tipsTitle}</h2>
                  <ol className="list-decimal space-y-1.5 pl-5 text-gray-600 dark:text-gray-300">
                    {TEXT.tips.map((t) => (
                      <li key={t}>{t}</li>
                    ))}
                  </ol>
                </section>
              )}
              </>
            )}

              <p className="px-1 text-center text-xs text-gray-400 dark:text-gray-500">
                Made with ☕ by{' '}
                <a href={TEXT.authorUrl} target="_blank" rel="noreferrer" className="font-medium text-gray-600 underline hover:text-brand dark:text-gray-300 dark:hover:text-sky-400">
                  {TEXT.author}
                </a>{' '}
                · {TEXT.footer}
              </p>
          </div>
        </aside>
      </div>
    </div>
  )
}
