import type { Category, ModeId } from './lib/types'

/**
 * Every word the website shows, in one place. Edit freely: the page updates as soon as you save.
 * Not here: the direction sentences ("Turn left onto the footpath near ...") are built in
 * src/lib/instructions.ts, and route error messages are in src/lib/router.ts.
 */
export const TEXT = {
  appTitle: 'TIET Navigator',
  darkMode: 'Dark mode',
  lightMode: 'Light mode',

  planTrip: 'Where to?',
  from: 'From',
  to: 'To',
  fromPlaceholder: 'Type a place...',
  toPlaceholder: 'Type a place...',
  swap: 'Swap',
  travelMode: 'Travelling by',
  modes: { walk: 'Walk', cycle: 'Cycle', skate: 'Skateboard' } satisfies Record<ModeId, string>,
  findRoute: 'Find route',
  clearRoute: 'Clear',
  noMatch: (q: string) => `Nothing found for "${q}"`,

  shortestRoute: 'Shortest route',
  alternativeRoute: 'Other route',
  distance: 'Distance',
  time: 'Time',
  timeNote: (kmh: number) => `Time assumes ${kmh} km/h and no stops.`,
  estimatedNote: (d: string) => `${d} of it is a straight-line guess between a building and the nearest path.`,
  showAlternative: (d: string, t: string) => `Try the other route (${d}, ${t})`,
  showShortest: (d: string, t: string) => `Back to the shortest route (${d}, ${t})`,

  stepOf: (i: number, n: number) => `Step ${i} of ${n}`,
  previous: 'Previous',
  next: 'Next',
  backToStart: 'Back to start',
  done: 'Covered',
  toNext: 'To next step',
  left: 'Remaining',
  approx: 'approx.',
  // Shown when cycling or skateboarding would take longer than walking (or is not possible).
  walkFaster: (mode: string, modeTime: string, modeDist: string, walkTime: string, walkDist: string) =>
    `Walking is quicker here: ${walkTime} on foot vs ${modeTime} by ${mode}. The ${mode} route has to go the long way (${modeDist}), but on foot it's only ${walkDist}.`,
  walkInstead: (walkTime: string, walkDist: string) => `You can walk it instead: ${walkTime} (${walkDist}).`,
  switchToWalk: 'Switch to walking',
  popular: 'Popular spots',
  // Names must match places on the map exactly.
  popularPlaces: ['Main Block', 'Library', 'Cos Complex', 'Main Gate', 'Auditorium', 'Health Centre'],
  tipsTitle: 'How it works',
  tips: [
    'Pick the starting point and destination of your trip',
    'Select your mode of transport, walking, cycling or skateboarding.',
    'Press next to be guided by landmarks.',
  ],
  // Your credit in the footer: put your name and your GitHub (or LinkedIn) link here.
  author: 'Aayush Sharma',
  authorUrl: 'https://github.com/Aayush657/Campus_navigator',
  footer: 'not an official university app',
  pathsNote: 'Paths are from OpenStreetMap, so some may be out of date.',

  legend: 'Legend',
  legendRoute: 'Your route',
  legendOther: 'Other route (click it)',
  legendGuess: 'Guessed link to a path',
  legendDoor: 'Entrance',
  north: 'N',
  wholeCampus: 'Whole campus',

  startHere: 'Start here',
  goHere: 'Go here',
  sourceOsm: 'From OpenStreetMap',
  sourceSurvey: 'Added from survey',
  sourceManual: 'Added by hand',
  mapCredit: 'Map data © OpenStreetMap contributors',

  categories: {
    academic: 'Academic block',
    hostel: 'Hostel',
    library: 'Library',
    food: 'Food',
    auditorium: 'Auditorium',
    sports: 'Sports',
    gate: 'Gate',
    residential: 'Staff housing',
    services: 'Shops & market',
    landmark: 'Landmark',
  } satisfies Record<Category, string>,
}
