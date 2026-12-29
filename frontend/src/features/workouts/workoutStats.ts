// FEAT-014: расчёты и подписи для дашборда тренировок.

import type { WorkoutKind, WorkoutKindSummary } from './types'

export const WORKOUT_KIND_COLORS: Record<WorkoutKind, string> = {
  RUNNING: '#f2b24b',
  GYM: '#5b9cf6',
  CYCLING: '#a78bfa',
  SWIMMING: '#38bdf8',
  WALKING: '#f472b6',
  HIKING: '#fb923c',
  OTHER: '#93a4b1',
}

const MONTHS_SHORT = [
  'янв',
  'фев',
  'мар',
  'апр',
  'май',
  'июн',
  'июл',
  'авг',
  'сен',
  'окт',
  'ноя',
  'дек',
]

const MONTHS_FULL = [
  'январь',
  'февраль',
  'март',
  'апрель',
  'май',
  'июнь',
  'июль',
  'август',
  'сентябрь',
  'октябрь',
  'ноябрь',
  'декабрь',
]

const integerFormatter = new Intl.NumberFormat('ru-RU')
const oneDecimalFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 1,
})
const twoDecimalFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 2,
})

export interface SummaryCardValue {
  value: string
  unit: string
}

export function formatSummaryCount(count: number): SummaryCardValue {
  return { value: integerFormatter.format(count), unit: '' }
}

export function formatSummaryDistance(distanceKm: number): SummaryCardValue {
  return { value: twoDecimalFormatter.format(distanceKm), unit: 'км' }
}

export function formatSummaryCalories(calories: number): SummaryCardValue {
  return { value: integerFormatter.format(calories), unit: 'ккал' }
}

export function formatSummaryDuration(minutes: number): SummaryCardValue {
  const whole = Math.round(minutes)
  if (whole < 60) {
    return { value: integerFormatter.format(whole), unit: 'мин' }
  }
  return { value: oneDecimalFormatter.format(whole / 60), unit: 'ч' }
}

export function workoutCountWord(count: number): string {
  const mod10 = Math.abs(count) % 10
  const mod100 = Math.abs(count) % 100
  if (mod10 === 1 && mod100 !== 11) {
    return 'тренировка'
  }
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) {
    return 'тренировки'
  }
  return 'тренировок'
}

export function workoutCountLabel(count: number): string {
  return `${integerFormatter.format(count)} ${workoutCountWord(count)}`
}

function parseMonth(month: string): { year: number; index: number } | null {
  const match = /^(\d{4})-(\d{2})$/.exec(month)
  if (!match) {
    return null
  }
  const index = Number(match[2]) - 1
  if (index < 0 || index > 11) {
    return null
  }
  return { year: Number(match[1]), index }
}

export function formatMonthAxisLabel(month: string): string {
  const parsed = parseMonth(month)
  if (parsed === null) {
    return month
  }
  return `${MONTHS_SHORT[parsed.index]} ${String(parsed.year).slice(-2)}`
}

export function formatMonthTitle(month: string): string {
  const parsed = parseMonth(month)
  if (parsed === null) {
    return month
  }
  return `${MONTHS_FULL[parsed.index]} ${parsed.year}`
}

export function formatShare(part: number, total: number): string {
  if (total <= 0 || part <= 0) {
    return '0%'
  }
  const percent = (part / total) * 100
  if (percent < 1) {
    return '<1%'
  }
  return `${integerFormatter.format(Math.round(percent))}%`
}

export interface SparklineGeometry {
  line: string
  area: string
  last: { x: number; y: number } | null
}

const SPARKLINE_WIDTH = 120
const SPARKLINE_HEIGHT = 36
const SPARKLINE_PADDING = 4

export function buildSparkline(
  values: number[],
  width = SPARKLINE_WIDTH,
  height = SPARKLINE_HEIGHT,
  padding = SPARKLINE_PADDING,
): SparklineGeometry {
  if (values.length === 0) {
    return { line: '', area: '', last: null }
  }
  const max = Math.max(...values)
  const min = Math.min(...values)
  const span = max - min || 1
  const innerWidth = width - padding * 2
  const innerHeight = height - padding * 2
  const points = values.map((value, index) => {
    const x =
      values.length === 1
        ? width / 2
        : padding + (index / (values.length - 1)) * innerWidth
    const y = padding + innerHeight - ((value - min) / span) * innerHeight
    return {
      x: Number(x.toFixed(2)),
      y: Number(y.toFixed(2)),
    }
  })
  const line = points
    .map(
      (point, index) =>
        `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`,
    )
    .join(' ')
  const first = points[0]
  const last = points[points.length - 1]
  return {
    line,
    area: `${line} L ${last.x} ${height - padding} L ${first.x} ${height - padding} Z`,
    last,
  }
}

export interface DonutSegment {
  kind: WorkoutKind
  count: number
  share: number
  start: number
}

export function buildDonutSegments(
  kinds: WorkoutKindSummary[],
): DonutSegment[] {
  const total = kinds.reduce(
    (sum, item) => sum + item.workouts_count,
    0,
  )
  if (total <= 0) {
    return []
  }
  let cursor = 0
  return kinds.map((item) => {
    const share = item.workouts_count / total
    const segment: DonutSegment = {
      kind: item.kind,
      count: item.workouts_count,
      share,
      start: cursor,
    }
    cursor += share
    return segment
  })
}
