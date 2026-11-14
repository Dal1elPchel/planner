import { useQuery } from '@tanstack/react-query'
import { ArrowRight, ArrowUpRight, Check, Circle, Flame, Plus, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { taskApi, type Task } from '@/entities/task'
import { habitApi } from '@/entities/habit'
import { formatDeadline, dateHeading } from '@/shared/lib/date'

const priorityDot: Record<Task['priority'], string> = { low: 'dot--purple', medium: 'dot--yellow', high: 'dot--red' }

export function DashboardPage() {
  const { data: tasks = [] } = useQuery({ queryKey: ['tasks'], queryFn: taskApi.list })
  const { data: habits = [] } = useQuery({ queryKey: ['habits'], queryFn: habitApi.list })
  const completed = tasks.filter((task) => task.status === 'done').length
  const total = tasks.filter((task) => task.status !== 'cancelled').length
  const progress = total ? Math.round((completed / total) * 100) : 0
  const upcoming = tasks.filter((task) => task.status === 'active' && task.deadlineAt).sort((a, b) => new Date(a.deadlineAt!).getTime() - new Date(b.deadlineAt!).getTime()).slice(0, 3)
  const habitTotal = habits.reduce((sum, habit) => sum + habit.checks.length, 0)
  const habitGoal = habits.reduce((sum, habit) => sum + habit.target, 0)
  const habitProgress = habitGoal ? Math.min(100, Math.round((habitTotal / habitGoal) * 100)) : 0

  return (
    <div className="dashboard-page">
      <section className="welcome-row">
        <div><p className="eyebrow">СЕГОДНЯ · {dateHeading()}</p><h1>Доброе утро, Даня <span className="wave">✦</span></h1><p className="muted">Выбери главное и двигайся в своём ритме.</p></div>
        <Link className="button button--soft" to="/tasks"><Plus size={17} /> Новая задача</Link>
      </section>

      <section className="dashboard-grid">
        <article className="card day-card">
          <div className="section-heading"><div><span className="eyebrow">ТВОЙ ДЕНЬ</span><h2>Хороший темп</h2></div><div className="round-icon round-icon--purple"><Check size={21} /></div></div>
          <div className="day-progress"><strong>{completed} <span>/ {total}</span></strong><span className="muted">задач выполнено</span></div>
          <div className="progress-track"><span style={{ width: `${progress}%` }} /></div>
          <div className="card-foot"><span>{progress}% дня позади</span><span className="positive">Так держать</span></div>
        </article>
        <article className="card habits-summary">
          <div className="section-heading"><div><span className="eyebrow">ПРИВЫЧКИ</span><h2>Регулярность важнее идеала</h2></div><div className="round-icon round-icon--mint"><Flame size={20} /></div></div>
          <div className="habit-summary-number"><strong>{habitTotal} <span>/ {habitGoal}</span></strong><span>{habitProgress}%</span></div>
          <div className="progress-track progress-track--mint"><span style={{ width: `${habitProgress}%` }} /></div>
          <Link className="text-link" to="/habits">Посмотреть привычки <ArrowUpRight size={16} /></Link>
        </article>
      </section>

      <section className="section-block">
        <div className="section-heading section-heading--wide"><div><span className="eyebrow">НА БЛИЖАЙШЕЕ ВРЕМЯ</span><h2>Задачи на радаре</h2></div><Link className="text-link" to="/tasks">Все задачи <ArrowRight size={16} /></Link></div>
        {upcoming.length ? <div className="task-preview-list">{upcoming.map((task) => (
          <article className="task-preview" key={task.id}><span className={`priority-dot ${priorityDot[task.priority]}`} /><div className="task-preview__body"><strong>{task.title}</strong><span>{formatDeadline(task.deadlineAt)}</span></div><Circle size={20} className="task-preview__check" /></article>
        ))}</div> : <div className="empty-state">Пока нет задач с дедлайном. <Link to="/tasks">Добавить задачу</Link></div>}
      </section>

      <Link className="reflection-banner" to="/reflections"><div className="reflection-banner__sparkle"><Sparkles size={20} /></div><div><span className="eyebrow">ПАУЗА ДЛЯ СЕБЯ</span><strong>Время для размышлений</strong><span>Один вопрос поможет заметить важное.</span></div><ArrowRight size={19} /></Link>
    </div>
  )
}
