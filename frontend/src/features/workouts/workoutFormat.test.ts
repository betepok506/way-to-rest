import { describe, expect, it } from 'vitest'
import {
  formatCalories,
  formatClock,
  formatDistance,
  formatDurationMinutes,
  formatPace,
  formatWarning,
  getAverageHeartRate,
  getPaceOrSpeed,
  getWorkoutTitle,
  workoutKindLabel,
  workoutSourceLabel,
} from './workoutFormat'
import type { Workout } from './types'

function makeWorkout(overrides: Partial<Workout> = {}): Workout {
  return {
    id: 'workout-1',
    user_id: 'user-1',
    kind: 'RUNNING',
    title: null,
    source: 'MANUAL',
    imported_at: null,
    started_at: '2024-05-02T07:00:00Z',
    duration_minutes: 30,
    moving_time_seconds: null,
    calories: 350,
    distance_km: 5,
    total_volume_kg: null,
    elevation_gain_m: null,
    average_heart_rate: null,
    max_heart_rate: null,
    average_speed_kmh: 10,
    max_speed_kmh: null,
    details: {},
    notes: null,
    created_at: '2024-05-02T07:30:00Z',
    updated_at: '2024-05-02T07:30:00Z',
    ...overrides,
  }
}

describe('форматирование тренировок', () => {
  it('форматирует дистанцию, длительность, часы и темп', () => {
    expect(formatDistance(1.5)).toBe('1,5 км')
    expect(formatDistance(null)).toBe('—')
    expect(formatDurationMinutes(90)).toBe('1 ч 30 мин')
    expect(formatClock(3661)).toBe('1:01:01')
    expect(formatClock(65)).toBe('1:05')
    expect(formatPace(330)).toBe('5:30 /км')
    expect(formatPace(null)).toBe('—')
    expect(formatCalories(350)).toBe('350 ккал')
  })

  it('переводит подписи вида, источника и предупреждений', () => {
    expect(workoutKindLabel('CYCLING')).toBe('Велосипед')
    expect(workoutSourceLabel('FIT')).toBe('Файл FIT')
    expect(formatWarning('NO_GPS')).toContain('GPS')
    expect(formatWarning('TRACK_DOWNSAMPLED')).toContain('упрощён')
    expect(formatWarning('UNKNOWN')).toBeNull()
  })

  it('показывает темп для бега и скорость для велосипеда', () => {
    expect(getPaceOrSpeed(makeWorkout())).toEqual({
      label: 'Темп',
      value: '6:00 /км',
    })
    expect(
      getPaceOrSpeed(makeWorkout({ kind: 'CYCLING', average_speed_kmh: 25 })),
    ).toEqual({ label: 'Скорость', value: '25 км/ч' })
  })

  it('берёт запасное название и пульс из details', () => {
    expect(getWorkoutTitle(makeWorkout())).toBe('Бег · 5 км')
    expect(getWorkoutTitle(makeWorkout({ title: 'Утро' }))).toBe('Утро')
    expect(
      getAverageHeartRate(
        makeWorkout({ average_heart_rate: null, details: { heart_rate_avg: 150 } }),
      ),
    ).toBe(150)
  })
})
