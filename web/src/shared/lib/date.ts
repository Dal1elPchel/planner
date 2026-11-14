const dateFormatter = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long' })
const timeFormatter = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit' })

export function localDateKey(date = new Date()): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function formatDeadline(value: string | null): string {
  if (!value) return 'Без дедлайна'
  const date = new Date(value)
  const today = new Date()
  const tomorrow = new Date()
  tomorrow.setDate(today.getDate() + 1)
  const dateKey = localDateKey(date)
  let dayLabel = dateFormatter.format(date)
  if (dateKey === localDateKey(today)) dayLabel = 'Сегодня'
  if (dateKey === localDateKey(tomorrow)) dayLabel = 'Завтра'
  return `${dayLabel}, ${timeFormatter.format(date)}`
}

export function toLocalDateTimeInput(value: string | null): string {
  const date = value ? new Date(value) : new Date()
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

export function dateHeading(date = new Date()): string {
  return new Intl.DateTimeFormat('ru-RU', { weekday: 'long', day: 'numeric', month: 'long' }).format(date)
}
