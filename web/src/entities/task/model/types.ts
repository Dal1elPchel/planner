export type TaskPriority = 'low' | 'medium' | 'high'
export type TaskStatus = 'active' | 'done' | 'cancelled'

export interface Task {
  id: number
  title: string
  description: string | null
  status: TaskStatus
  priority: TaskPriority
  /** ISO 8601 timestamp with an explicit offset; persisted by the API in UTC. */
  deadlineAt: string | null
  createdAt: string
}

export interface TaskDraft {
  title: string
  description: string | null
  priority: TaskPriority
  deadlineAt: string | null
}
