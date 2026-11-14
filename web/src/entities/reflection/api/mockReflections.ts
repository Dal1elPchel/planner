import type { Reflection } from '../model/types'

const today = new Date().toLocaleDateString('en-CA')
let reflections: Reflection[] = [
  { id: 1, kind: 'topic', topic: 'Какие 5 качеств мне в себе нравятся?', body: 'Я ценю в себе упорство, любознательность, доброту, чувство юмора и желание развиваться.', mood: null, entryDate: today, createdAt: new Date().toISOString() },
  { id: 2, kind: 'topic', topic: 'Что сегодня получилось особенно хорошо?', body: 'Удалось спокойно закончить важную задачу и найти время на прогулку.', mood: null, entryDate: new Date(Date.now() - 86_400_000).toLocaleDateString('en-CA'), createdAt: new Date(Date.now() - 86_400_000).toISOString() },
]

const topics = [
  'Какие 5 качеств мне в себе нравятся?',
  'За что я могу поблагодарить себя сегодня?',
  'Что помогло мне почувствовать спокойствие?',
]
let topicIndex = 0

export const reflectionApi = {
  async list(): Promise<Reflection[]> {
    return structuredClone(reflections)
  },
  async save(topic: string, body: string, id?: number): Promise<void> {
    if (id) {
      reflections = reflections.map((item) => item.id === id ? { ...item, topic, body } : item)
      return
    }
    reflections = [{ id: Math.max(0, ...reflections.map((item) => item.id)) + 1, kind: 'topic', topic, body, mood: null, entryDate: today, createdAt: new Date().toISOString() }, ...reflections]
  },
  async remove(id: number): Promise<void> {
    reflections = reflections.filter((item) => item.id !== id)
  },
  async randomTopic(): Promise<string> {
    topicIndex = (topicIndex + 1) % topics.length
    return topics[topicIndex]
  },
}
