export type HabitPeriod = 'week' | 'month' | 'year'

export interface Habit {
  id: number
  title: string
  target: number
  period: HabitPeriod
  color: string
  archived: boolean
  checks: string[]
}

export interface HabitDraft {
  title: string
  target: number
  period: HabitPeriod
  color: string
}
