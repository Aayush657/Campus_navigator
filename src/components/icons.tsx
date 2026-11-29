import {
  Bike,
  BookOpen,
  DoorOpen,
  Footprints,
  GraduationCap,
  House,
  Landmark,
  Store,
  Theater,
  Trophy,
  UtensilsCrossed,
  BedDouble,
  type LucideIcon,
  type LucideProps,
} from 'lucide-react'
import type { Category, ModeId } from '../lib/types'
import { TEXT } from '../text'

/** Lucide has no skateboard icon; this one matches its 24px, 2px-stroke style. */
export function Skateboard(props: LucideProps) {
  const { size = 24, strokeWidth = 2, ...rest } = props
  return (
    <svg xmlns="http://www.w3.org/2000/svg" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...rest}>
      <path d="M2 11.5c0 1 .7 1.5 1.5 1.5h17c.8 0 1.5-.5 1.5-1.5" />
      <path d="M5 13v1.5M19 13v1.5" />
      <circle cx="6.5" cy="17" r="1.5" />
      <circle cx="17.5" cy="17" r="1.5" />
    </svg>
  )
}

export const MODE_ICON: Record<ModeId, LucideIcon | typeof Skateboard> = {
  walk: Footprints,
  cycle: Bike,
  skate: Skateboard,
}

export const CATEGORY: Record<Category, { label: string; color: string; Icon: LucideIcon }> = {
  academic: { label: TEXT.categories.academic, color: '#4f46e5', Icon: GraduationCap },
  hostel: { label: TEXT.categories.hostel, color: '#0891b2', Icon: BedDouble },
  library: { label: TEXT.categories.library, color: '#7c3aed', Icon: BookOpen },
  food: { label: TEXT.categories.food, color: '#ea580c', Icon: UtensilsCrossed },
  auditorium: { label: TEXT.categories.auditorium, color: '#db2777', Icon: Theater },
  sports: { label: TEXT.categories.sports, color: '#16a34a', Icon: Trophy },
  gate: { label: TEXT.categories.gate, color: '#475569', Icon: DoorOpen },
  residential: { label: TEXT.categories.residential, color: '#a16207', Icon: House },
  services: { label: TEXT.categories.services, color: '#0d9488', Icon: Store },
  landmark: { label: TEXT.categories.landmark, color: '#64748b', Icon: Landmark },
}
