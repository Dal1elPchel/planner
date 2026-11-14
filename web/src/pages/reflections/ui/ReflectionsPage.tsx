import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, CalendarDays, Clock3, Pencil, RefreshCw, Sparkles, Trash2 } from 'lucide-react'
import { reflectionApi, type Reflection } from '@/entities/reflection'
import { Modal } from '@/shared/ui/Modal'

export function ReflectionsPage() {
  const [topic, setTopic] = useState('Какие 5 качеств мне в себе нравятся?')
  const [body, setBody] = useState('')
  const [selected, setSelected] = useState<Reflection | null>(null)
  const [editing, setEditing] = useState<Reflection | null>(null)
  const queryClient = useQueryClient()
  const { data: entries = [] } = useQuery({ queryKey: ['reflections'], queryFn: reflectionApi.list })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['reflections'] })
  const saveMutation = useMutation({ mutationFn: ({ prompt, text, id }: { prompt: string; text: string; id?: number }) => reflectionApi.save(prompt, text, id), onSuccess: refresh })
  const removeMutation = useMutation({ mutationFn: reflectionApi.remove, onSuccess: () => { setSelected(null); refresh() } })
  const topicMutation = useMutation({ mutationFn: reflectionApi.randomTopic, onSuccess: setTopic })

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!body.trim()) return
    void saveMutation.mutateAsync({ prompt: topic, text: body, id: editing?.id }).then(() => { setBody(''); setEditing(null) })
  }

  function edit(entry: Reflection) {
    setTopic(entry.topic ?? 'Итоги дня')
    setBody(entry.body)
    setEditing(entry)
    setSelected(null)
  }

  return (
    <div className="page-stack reflection-page">
      <section className="page-title-row"><div><p className="eyebrow">ЗАМЕТИТЬ ВАЖНОЕ</p><h1>Рефлексия</h1><p className="muted">Пара минут внимания к себе — уже хорошее начало.</p></div><div className="round-icon round-icon--purple"><Clock3 size={20} /></div></section>
      <div className="reflection-layout">
        <section className="card reflection-compose">
          <div className="prompt-card"><div className="prompt-card__icon"><Sparkles size={20} /></div><div><span className="eyebrow">ВОПРОС ДНЯ</span><h2>{topic}</h2></div></div>
          <form className="form-stack" onSubmit={save}>
            <label className="field"><span className="sr-only">Твоя запись</span><textarea className="reflection-input" maxLength={5000} placeholder="Напиши свои мысли..." value={body} onChange={(event) => setBody(event.target.value)} rows={6} /></label>
            <button className="button button--primary" type="submit" disabled={!body.trim()}>{editing ? 'Сохранить изменения' : 'Сохранить запись'}</button>
            {editing && <button className="button button--ghost" type="button" onClick={() => { setEditing(null); setBody('') }}>Отмена редактирования</button>}
            <button className="button button--outlined" type="button" onClick={() => void topicMutation.mutateAsync()}><RefreshCw size={16} />Новая тема</button>
          </form>
        </section>
        <section className="history-section"><div className="section-heading"><div><span className="eyebrow">ТВОИ МЫСЛИ</span><h2>История записей</h2></div><span className="history-count">{entries.length} записи</span></div>
          <div className="history-list">{entries.map((entry) => <button className="history-item" key={entry.id} onClick={() => setSelected(entry)}><span className="history-item__date"><CalendarDays size={16} />{new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short' }).format(new Date(`${entry.entryDate}T12:00:00`))}</span><strong>{entry.topic ?? 'Итоги дня'}</strong><span>{entry.body}</span><ArrowRight size={16} /></button>)}</div>
          {entries.length === 0 && <div className="empty-state">Записи появятся здесь, когда сохранишь первую мысль.</div>}
        </section>
      </div>
      {selected && <Modal title="Запись" onClose={() => setSelected(null)}><article className="reflection-detail"><p className="muted">{new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(`${selected.entryDate}T12:00:00`))}</p><h2>{selected.topic ?? 'Итоги дня'}</h2><p>{selected.body}</p><div className="form-actions"><button className="button button--outlined" onClick={() => edit(selected)}><Pencil size={16} />Редактировать</button><button className="button button--danger" onClick={() => void removeMutation.mutateAsync(selected.id)}><Trash2 size={16} />Удалить запись</button></div></article></Modal>}
    </div>
  )
}
