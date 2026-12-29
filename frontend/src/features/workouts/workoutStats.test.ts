import { describe, expect, it } from 'vitest'
import {
  buildDonutSegments,
  buildSparkline,
  formatMonthAxisLabel,
  formatMonthTitle,
  formatShare,
  formatSummaryCalories,
  formatSummaryCount,
  formatSummaryDistance,
  formatSummaryDuration,
  workoutCountLabel,
  workoutCountWord,
} from './workoutStats'
import type { WorkoutKindSummary } from './types'

describe('workoutStats', () => {
  it('форматирует значения карточек показателей', () => {
    expect(formatSummaryCount(1234)).toEqual({
      value: '1\u00a0234',
      unit: '',
    })
    expect(formatSummaryDistance(12.5)).toEqual({
      value: '12,5',
      unit: 'км',
    })
    expect(formatSummaryCalories(830)).toEqual({
      value: '830',
      unit: 'ккал',
    })
    expect(formatSummaryDuration(45)).toEqual({
      value: '45',
      unit: 'мин',
    })
    expect(formatSummaryDuration(90)).toEqual({
      value: '1,5',
      unit: 'ч',
    })
    expect(formatSummaryDuration(0)).toEqual({
      value: '0',
      unit: 'мин',
    })
  })

  it('склоняет слово «тренировка» по числу', () => {
    expect(workoutCountWord(1)).toBe('тренировка')
    expect(workoutCountWord(2)).toBe('тренировки')
    expect(workoutCountWord(5)).toBe('тренировок')
    expect(workoutCountWord(11)).toBe('тренировок')
    expect(workoutCountWord(21)).toBe('тренировка')
    expect(workoutCountWord(22)).toBe('тренировки')
    expect(workoutCountLabel(1234)).toBe('1\u00a0234 тренировки')
  })

  it('подписывает месяцы для оси и подсказки', () => {
    expect(formatMonthAxisLabel('2026-12')).toBe('дек 26')
    expect(formatMonthAxisLabel('2027-01')).toBe('янв 27')
    expect(formatMonthTitle('2026-01')).toBe('январь 2026')
    expect(formatMonthAxisLabel('не месяц')).toBe('не месяц')
    expect(formatMonthTitle('2026-13')).toBe('2026-13')
  })

  it('считает доли и проценты', () => {
    expect(formatShare(0, 4)).toBe('0%')
    expect(formatShare(1, 4)).toBe('25%')
    expect(formatShare(1, 3)).toBe('33%')
    expect(formatShare(1, 1000)).toBe('<1%')
    expect(formatShare(1, 0)).toBe('0%')
  })

  it('строит линию, область и последнюю точку спарклайна', () => {
    const geometry = buildSparkline([0, 1, 2], 100, 20, 2)
    expect(geometry.line).toBe('M 2 18 L 50 10 L 98 2')
    expect(geometry.area).toBe(
      'M 2 18 L 50 10 L 98 2 L 98 18 L 2 18 Z',
    )
    expect(geometry.last).toEqual({ x: 98, y: 2 })
    expect(buildSparkline([])).toEqual({ line: '', area: '', last: null })
  })

  it('делит кольцевую диаграмму на сегменты по видам', () => {
    const kinds: WorkoutKindSummary[] = [
      {
        kind: 'RUNNING',
        workouts_count: 2,
        duration_minutes: 60,
        distance_km: 10,
        calories: 400,
      },
      {
        kind: 'GYM',
        workouts_count: 1,
        duration_minutes: 40,
        distance_km: 0,
        calories: 200,
      },
    ]
    const segments = buildDonutSegments(kinds)
    expect(segments).toHaveLength(2)
    expect(segments[0].kind).toBe('RUNNING')
    expect(segments[0].start).toBe(0)
    expect(segments[0].share).toBeCloseTo(2 / 3)
    expect(segments[1].kind).toBe('GYM')
    expect(segments[1].start).toBeCloseTo(2 / 3)
    expect(segments[1].share).toBeCloseTo(1 / 3)
    expect(
      buildDonutSegments([
        {
          ...kinds[0],
          workouts_count: 0,
        },
      ]),
    ).toEqual([])
  })
})
