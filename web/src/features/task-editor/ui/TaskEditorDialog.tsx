import { useState, type FormEvent } from 'react'
import type { Task, TaskDraft, TaskPriority } from '@/entities/task'
import { toLocalDateTimeInput } from '@/shared/lib/date'
import { Modal } from '@/shared/ui/Modal'

interface TaskEditorDialogProps {
  task?: Task
  onClose: () => void
  onSave: (draft: TaskDraft) => void
}

const priorityLabels: Record<TaskPriority, string> = { low: 'Низкий', medium: 'Средний', high: 'Высокий' }

export function TaskEditorDialog({ task, onClose, onSave }: TaskEditorDialogProps) {
  const [title, setTitle] = useState(task?.title ?? '')
  const [description, setDescription] = useState(task?.description ?? '')
  const [priority, setPriority] = useState<TaskPriority>(task?.priority ?? 'low')
  const [deadline, setDeadline] = useState(toLocalDateTimeInput(task?.deadlineAt ?? null))

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!title.trim()) return
    onSave({
      title: title.trim(),
      description: description.trim() || null,
      priority,
      deadlineAt: deadline ? new Date(deadline).toISOString() : null,
    })
  }

  return (
    <Modal title={task ? 'Редактировать задачу' : 'Новая задача'} onClose={onClose}>
      <form className="form-stack" onSubmit={submit}>
        <label className="field"><span>Название</span><input autoFocus maxLength={200} placeholder="Например: Сделать ДЗ" value={title} onChange={(event) => setTitle(event.target.value)} required /></label>
        <label className="field"><span>Описание <small>необязательно</small></span><textarea maxLength={2000} rows={3} placeholder="Добавьте детали..." value={description} onChange={(event) => setDescription(event.target.value)} /></label>
        <label className="field"><span>Дедлайн <small>дата и время</small></span><input type="datetime-local" value={deadline} onChange={(event) => setDeadline(event.target.value)} /></label>
        <fieldset className="field priority-field"><legend>Приоритет</legend><div className="priority-options">
          {(Object.keys(priorityLabels) as TaskPriority[]).map((item) => (
            <button key={item} className={`priority-choice priority-choice--${item}${priority === item ? ' priority-choice--selected' : ''}`} type="button" onClick={() => setPriority(item)}>
              <span className="priority-dot" />{priorityLabels[item]}
            </button>
          ))}
        </div></fieldset>
        <div className="form-actions"><button className="button button--primary" type="submit">{task ? 'Сохранить изменения' : 'Создать задачу'}</button><button className="button button--ghost" type="button" onClick={onClose}>Отмена</button></div>
      </form>
    </Modal>
  )
}
