import { MODES } from '../lib/modes'
import type { ModeId } from '../lib/types'
import { TEXT } from '../text'
import { MODE_ICON } from './icons'

export function ModeSelector({ value, onChange }: { value: ModeId; onChange: (m: ModeId) => void }) {
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{TEXT.travelMode}</legend>
      <div role="radiogroup" className="grid grid-cols-3 gap-1 rounded-lg bg-gray-100 p-1 dark:bg-gray-800">
        {Object.values(MODES).map((m) => {
          const Icon = MODE_ICON[m.id]
          const selected = m.id === value
          return (
            <button
              key={m.id}
              type="button"
              role="radio"
              aria-checked={selected}
              onClick={() => onChange(m.id)}
              className={`flex flex-col items-center rounded-md px-1 py-1.5 text-sm ${
                selected ? 'bg-brand font-semibold text-white shadow-sm' : 'text-gray-700 hover:bg-white dark:text-gray-300 dark:hover:bg-gray-700'
              }`}
            >
              <span className="flex items-center gap-1.5">
                <Icon size={16} />
                {TEXT.modes[m.id]}
              </span>
              <span className={`text-[10px] ${selected ? 'opacity-80' : 'text-gray-500 dark:text-gray-400'}`}>{m.speedKmh} km/h</span>
            </button>
          )
        })}
      </div>
    </fieldset>
  )
}
