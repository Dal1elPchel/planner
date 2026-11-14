import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Circle, Clock3, MoreHorizontal, Plus, SquareCheckBig } from 'lucide-react'
import { taskApi, type Task, type TaskDraft } from '@/entities/task'
import { TaskEditorDialog } from '@/features/task-editor'
import { formatDeadline } from '@/shared/lib/date'
import { Modal } from '@/shared/ui/Modal'

type Filter = 'all' | 'today' | 'upcoming' | 'overdue'
const filters: { id: Filter; title: string }[] = [{ id: 'all', title: 'Все' }, { id: 'today', title: 'Сегодня' }, { id: 'upcoming', title: 'Предстоящие' }, { id: 'overdue', title: 'Просроченные' }]
const priorityText = { low: 'Низкий', medium: 'Средний', high: 'Высокий' }

function isToday(value: string | null) {
  return value ? new Date(value).toDateString() === new Date().toDateString() : false
}

export function TasksPage() {
  const [filter, setFilter] = useState<Filter>('all')
  const [editing, setEditing] = useState<Task | null | undefined>(undefined)
  const [selected, setSelected] = useState<Task | null>(null)
  const queryClient = useQueryClient()
  const { data: tasks = [] } = useQuery({ queryKey: ['tasks'], queryFn: taskApi.list })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['tasks'] })
  const saveMutation = useMutation({ mutationFn: ({ draft, id }: { draft: TaskDraft; id?: number }) => taskApi.save(draft, id), onSuccess: refresh })
  const toggleMutation = useMutation({ mutationFn: taskApi.toggleDone, onSuccess: refresh })
  const removeMutation = useMutation({ mutationFn: taskApi.remove, onSuccess: () => { setSelected(null); refresh() } })
  const visibleTasks = useMemo(() => tasks.filter((task) => {
    if (filter === 'all') return task.status !== 'cancelled'
    if (task.status !== 'active' || !task.deadlineAt) return false
    const at = new Date(task.deadlineAt)
    if (filter === 'today') return isToday(task.deadlineAt)
    if (filter === 'upcoming') return at > new Date() && !isToday(task.deadlineAt)
    return at < new Date() && !isToday(task.deadlineAt)
  }).sort((a, b) => {
    if (a.status !== b.status) return a.status === 'active' ? -1 : 1
    return (a.deadlineAt ? new Date(a.deadlineAt).getTime() : Infinity) - (b.deadlineAt ? new Date(b.deadlineAt).getTime() : Infinity)
  }), [tasks, filter])
  const activeCount = tasks.filter((task) => task.status === 'active').length

  function save(draft: TaskDraft) {
    void saveMutation.mutateAsync({ draft, id: editing?.id }).then(() => setEditing(undefined))
  }

  return (
    <div className="page-stack">
      <section className="page-title-row"><div><p className="eyebrow">ПЛАН НА ДЕНЬ</p><h1>Задачи</h1><p className="muted">Держи фокус на том, что важно.</p></div><button className="button button--primary" onClick={() => setEditing(null)}><Plus size={18} /> Новая задача</button></section>
      <div className="filter-row">{filters.map((item) => <button key={item.id} className={`filter-chip${filter === item.id ? ' filter-chip--active' : ''}`} onClick={() => setFilter(item.id)}>{item.title}</button>)}</div>
      <div className="list-caption"><span>{activeCount} активных задач</span><span>{visibleTasks.length} в списке</span></div>
      <div className="task-list">{visibleTasks.map((task) => <article className={`task-row${task.status === 'done' ? ' task-row--done' : ''}`} key={task.id}>
        <button className={`check-button${task.status === 'done' ? ' check-button--checked' : ''}`} aria-label={task.status === 'done' ? 'Вернуть в активные' : 'Отметить выполненной'} onClick={() => void toggleMutation.mutateAsync(task.id)}>{task.status === 'done' ? <Check size={16} /> : <Circle size={21} />}</button>
        <button className="task-row__main" onClick={() => setSelected(task)}><strong>{task.title}</strong><span><Clock3 size={14} />{formatDeadline(task.deadlineAt)}</span></button>
        <span className={`priority-label priority-label--${task.priority}`}><i />{priorityText[task.priority]}</span>
        <button className="icon-button task-more" onClick={() => setSelected(task)} aria-label="Действия с задачей"><MoreHorizontal size={19} /></button>
      </article>)}</div>
      {visibleTasks.length === 0 && <div className="empty-card"><SquareCheckBig size={28} /><strong>Здесь пока пусто</strong><span>Отличный повод выдохнуть или добавить задачу.</span></div>}

      {editing !== undefined && <TaskEditorDialog task={editing ?? undefined} onClose={() => setEditing(undefined)} onSave={save} />}
      {selected && <Modal title="Задача" onClose={() => setSelected(null)}><div className="task-detail"><div className="task-detail__title"><span className={`priority-dot priority-dot--${selected.priority}`} /><h3>{selected.title}</h3></div>{selected.description && <p className="task-detail__description">{selected.description}</p>}<div className="detail-line"><Clock3 size={18} /><span>{formatDeadline(selected.deadlineAt)}</span></div><div className="detail-line"><span className={`priority-dot priority-dot--${selected.priority}`} /><span>Приоритет: {priorityText[selected.priority]}</span></div><div className="form-actions"><button className="button button--primary" onClick={() => { setEditing(selected); setSelected(null) }}>Редактировать</button><button className="button button--danger" onClick={() => void removeMutation.mutateAsync(selected.id)}>Удалить задачу</button></div></div></Modal>}
    </div>
  )
}
