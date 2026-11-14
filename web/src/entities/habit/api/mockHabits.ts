import type { Habit, HabitDraft } from '../model/types'
import { localDateKey } from '@/shared/lib/date'

const thisMonth = new Date()
const monthKey = `${thisMonth.getFullYear()}-${String(thisMonth.getMonth() + 1).padStart(2, '0')}`
const makeChecks = (days: number[]) => days.map((day) => `${monthKey}-${String(day).padStart(2, '0')}`)

let habits: Habit[] = [
  { id: 1, title: 'Тренировки', target: 15, period: 'month', color: '#a77bff', archived: false, checks: makeChecks([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]) },
  { id: 2, title: 'Чтение книг', target: 10, period: 'month', color: '#73c9ae', archived: false, checks: makeChecks([1, 2, 3, 4, 5, 6, 7, 8]) },
  { id: 3, title: 'Пить воду', target: 31, period: 'month', color: '#f5c857', archived: false, checks: makeChecks([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]) },
]

export const habitApi = {
  async list(): Promise<Habit[]> {
    return structuredClone(habits.filter((habit) => !habit.archived))
  },
  async save(draft: HabitDraft, id?: number): Promise<void> {
    if (id) {
      habits = habits.map((habit) => habit.id === id ? { ...habit, ...draft } : habit)
      return
    }
    habits = [...habits, { ...draft, id: Math.max(0, ...habits.map((item) => item.id)) + 1, archived: false, checks: [] }]
  },
  async remove(id: number): Promise<void> {
    habits = habits.filter((habit) => habit.id !== id)
  },
  async toggleToday(id: number): Promise<void> {
    const today = localDateKey()
    habits = habits.map((habit) => {
      if (habit.id !== id) return habit
      const hasToday = habit.checks.includes(today)
      return { ...habit, checks: hasToday ? habit.checks.filter((date) => date !== today) : [...habit.checks, today] }
    })
  },
}
