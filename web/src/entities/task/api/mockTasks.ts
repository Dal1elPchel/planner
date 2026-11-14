import type { Task, TaskDraft } from '../model/types'

const today = new Date()
const localDate = (dayOffset: number, hour: number) => {
  const date = new Date(today)
  date.setDate(date.getDate() + dayOffset)
  date.setHours(hour, 0, 0, 0)
  return date.toISOString()
}

let tasks: Task[] = [
  {
    id: 1,
    title: 'Подготовить отчёт',
    description: 'Сдать отчёт по практике до конца недели.',
    status: 'done',
    priority: 'low',
    deadlineAt: localDate(0, 18),
    createdAt: new Date().toISOString(),
  },
  {
    id: 2,
    title: 'Закончить проект',
    description: 'Проверить последние замечания и отправить результат.',
    status: 'active',
    priority: 'medium',
    deadlineAt: localDate(0, 20),
    createdAt: new Date().toISOString(),
  },
  {
    id: 3,
    title: 'Прочитать главу книги',
    description: null,
    status: 'active',
    priority: 'low',
    deadlineAt: localDate(1, 10),
    createdAt: new Date().toISOString(),
  },
  {
    id: 4,
    title: 'Записаться к врачу',
    description: null,
    status: 'active',
    priority: 'high',
    deadlineAt: null,
    createdAt: new Date().toISOString(),
  },
  {
    id: 5,
    title: 'Разобрать заметки',
    description: 'Собрать идеи в один список.',
    status: 'active',
    priority: 'medium',
    deadlineAt: localDate(-1, 12),
    createdAt: new Date().toISOString(),
  },
]

export const taskApi = {
  async list(): Promise<Task[]> {
    return structuredClone(tasks)
  },
  async save(draft: TaskDraft, id?: number): Promise<Task> {
    if (id) {
      tasks = tasks.map((task) => (task.id === id ? { ...task, ...draft } : task))
      return structuredClone(tasks.find((task) => task.id === id)!)
    }
    const task: Task = {
      ...draft,
      id: Math.max(0, ...tasks.map((item) => item.id)) + 1,
      status: 'active',
      createdAt: new Date().toISOString(),
    }
    tasks = [task, ...tasks]
    return structuredClone(task)
  },
  async toggleDone(id: number): Promise<void> {
    tasks = tasks.map((task) =>
      task.id === id
        ? { ...task, status: task.status === 'done' ? 'active' : 'done' }
        : task,
    )
  },
  async remove(id: number): Promise<void> {
    tasks = tasks.filter((task) => task.id !== id)
  },
}
