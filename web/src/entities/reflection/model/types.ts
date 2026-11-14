export type ReflectionKind = 'topic' | 'daily_review'

export interface Reflection {
  id: number
  kind: ReflectionKind
  topic: string | null
  body: string
  mood: number | null
  entryDate: string
  createdAt: string
}
