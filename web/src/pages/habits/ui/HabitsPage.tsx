import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Check, ChevronDown, Pencil, Plus, Trash2 } from 'lucide-react'
import { habitApi, type Habit, type HabitDraft, type HabitPeriod } from '@/entities/habit'
import { localDateKey } from '@/shared/lib/date'
import { Modal } from '@/shared/ui/Modal'

const colors = ['#a77bff', '#7ca7ff', '#73c9ae', '#f5c857', '#f18a68', '#e96da5']
const periodLabels: Record<HabitPeriod, string> = { week: 'неделю', month: 'месяц', year: 'год' }
const targetMax: Record<HabitPeriod, number> = { week: 7, month: 31, year: 366 }

function monthLabel(date: Date) {
  return new Intl.DateTimeFormat('ru-RU', { month: 'long', year: 'numeric' }).format(date)
}

export function HabitsPage() {
  const [month, setMonth] = useState(() => new Date())
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState<Habit | null>(null)
  const [deleting, setDeleting] = useState<Habit | null>(null)
  const queryClient = useQueryClient()
  const { data: habits = [] } = useQuery({ queryKey: ['habits'], queryFn: habitApi.list })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['habits'] })
  const toggleMutation = useMutation({ mutationFn: habitApi.toggleToday, onSuccess: refresh })
  const saveMutation = useMutation({ mutationFn: ({ draft, id }: { draft: HabitDraft; id?: number }) => habitApi.save(draft, id), onSuccess: refresh })
  const removeMutation = useMutation({ mutationFn: habitApi.remove, onSuccess: () => { setDeleting(null); refresh() } })

  function saveHabit(draft: HabitDraft, id?: number) {
    void saveMutation.mutateAsync({ draft, id }).then(() => {
      setCreating(false)
      setEditing(null)
    })
  }

  return (
    <div className="page-stack">
      <section className="page-title-row"><div><p className="eyebrow">НЕБОЛЬШИЕ ПОВТОРЕНИЯ</p><h1>Привычки</h1><p className="muted">Смотри на ритм, а не на идеальную серию.</p></div><button className="button button--primary" onClick={() => setCreating(true)}><Plus size={18} /> Новая привычка</button></section>
      <div className="month-switcher"><button className="icon-button" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))} aria-label="Предыдущий месяц"><ArrowLeft size={18} /></button><span>{monthLabel(month)}</span><button className="icon-button" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))} aria-label="Следующий месяц"><ArrowRight size={18} /></button></div>
      <div className="habit-list">{habits.map((habit) => {
        const monthKey = `${month.getFullYear()}-${String(month.getMonth() + 1).padStart(2, '0')}`
        const completed = habit.checks.filter((date) => date.startsWith(monthKey)).length
        const percent = Math.min(100, Math.round(completed / habit.target * 100))
        const checkedToday = habit.checks.includes(localDateKey())
        return <article className="card habit-card" key={habit.id}>
          <div className="habit-card__heading"><span className="habit-color" style={{ backgroundColor: habit.color }} /><div className="habit-card__title"><strong>{habit.title}</strong><span>Цель: {habit.target} раз за {periodLabels[habit.period]}</span></div><div className="habit-card__count"><strong>{completed}<span> / {habit.target}</span></strong><small>{percent}%</small></div><div className="habit-actions"><button className="icon-button" type="button" onClick={() => setEditing(habit)} aria-label={`Редактировать привычку «${habit.title}»`} title="Редактировать"><Pencil size={16} /></button><button className="icon-button icon-button--danger" type="button" onClick={() => setDeleting(habit)} aria-label={`Удалить привычку «${habit.title}»`} title="Удалить"><Trash2 size={16} /></button></div></div>
          <div className="progress-track"><span style={{ width: `${percent}%`, backgroundColor: habit.color }} /></div>
          <div className="habit-dots" aria-label={`${completed} из ${habit.target} выполнено`}>{Array.from({ length: Math.min(habit.target, 31) }, (_, index) => <span key={index} className={`habit-dot${index < completed ? ' habit-dot--done' : ''}`} style={index < completed ? { backgroundColor: habit.color, borderColor: habit.color } : undefined}>{index < completed && <Check size={11} />}</span>)}</div>
          <button className={`button button--check-today${checkedToday ? ' button--check-today-done' : ''}`} onClick={() => void toggleMutation.mutateAsync(habit.id)}><Check size={16} />{checkedToday ? 'Отметка за сегодня добавлена' : 'Отметить сегодня'}</button>
        </article>
      })}</div>
      {habits.length === 0 && <div className="empty-card">Добавь первую привычку, чтобы начать отслеживать свой ритм.</div>}
      {creating && <HabitEditor onClose={() => setCreating(false)} onSave={(draft) => saveHabit(draft)} />}
      {editing && <HabitEditor habit={editing} onClose={() => setEditing(null)} onSave={(draft) => saveHabit(draft, editing.id)} />}
      {deleting && <Modal title="Удалить привычку?" onClose={() => setDeleting(null)}><div className="delete-confirm"><p>Привычка «{deleting.title}» и все её отметки будут удалены без возможности восстановления.</p><div className="form-actions"><button className="button button--danger" type="button" onClick={() => void removeMutation.mutateAsync(deleting.id)}>Удалить привычку</button><button className="button button--ghost" type="button" onClick={() => setDeleting(null)}>Оставить</button></div></div></Modal>}
    </div>
  )
}

function HabitEditor({ habit, onClose, onSave }: { habit?: Habit; onClose: () => void; onSave: (draft: HabitDraft) => void }) {
  const [title, setTitle] = useState(habit?.title ?? '')
  const [period, setPeriod] = useState<HabitPeriod>(habit?.period ?? 'month')
  const [target, setTarget] = useState(habit?.target ?? 15)
  const [color, setColor] = useState(habit?.color ?? colors[0])

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (title.trim()) onSave({ title: title.trim(), period, target: Math.min(targetMax[period], Math.max(1, target)), color })
  }

  return <Modal title={habit ? 'Редактировать привычку' : 'Новая привычка'} onClose={onClose}><form className="form-stack" onSubmit={submit}>
    <label className="field"><span>Название</span><input autoFocus maxLength={100} placeholder="Например: Тренировки" value={title} onChange={(event) => setTitle(event.target.value)} required /></label>
    <label className="field"><span>Период цели</span><span className="select-wrap"><select value={period} onChange={(event) => { const next = event.target.value as HabitPeriod; setPeriod(next); setTarget((value) => Math.min(value, targetMax[next])) }}><option value="week">За неделю</option><option value="month">За месяц</option><option value="year">За год</option></select><ChevronDown size={16} /></span></label>
    <label className="field"><span>Цель за {periodLabels[period]}</span><div className="target-picker"><button type="button" className="icon-button" onClick={() => setTarget((value) => Math.max(1, value - 1))}>−</button><strong>{target}</strong><button type="button" className="icon-button" onClick={() => setTarget((value) => Math.min(targetMax[period], value + 1))}><Plus size={18} /></button></div></label>
    <fieldset className="field"><legend>Цвет</legend><div className="color-options">{colors.map((item) => <button key={item} type="button" className={`color-swatch${color === item ? ' color-swatch--selected' : ''}`} style={{ backgroundColor: item }} onClick={() => setColor(item)} aria-label={`Выбрать цвет ${item}`} />)}</div></fieldset>
    <div className="form-actions"><button className="button button--primary" type="submit">{habit ? 'Сохранить изменения' : 'Сохранить привычку'}</button><button className="button button--ghost" type="button" onClick={onClose}>Отмена</button></div>
  </form></Modal>
}
