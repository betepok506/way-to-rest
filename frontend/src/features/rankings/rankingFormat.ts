export const EMPTY_VALUE = '—'

const numberFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 2,
})

export function formatRating(value: number): string {
  if (!Number.isFinite(value)) {
    return EMPTY_VALUE
  }
  return numberFormatter.format(value)
}

export function formatAchievementProgress(
  progress: number,
  target: number,
): string {
  return `${formatRating(Math.min(progress, target))} / ${formatRating(target)}`
}

export function formatShortDate(value: string): string {
  const date = new Date(`${value}T00:00:00Z`)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return new Intl.DateTimeFormat('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    timeZone: 'UTC',
  }).format(date)
}
