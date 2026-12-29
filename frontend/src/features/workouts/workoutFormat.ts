import {
  WORKOUT_KIND_LABELS,
  WORKOUT_SOURCE_LABELS,
  type Workout,
  type WorkoutKind,
  type WorkoutSource,
} from './types'

const EMPTY = '—'

const numberFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 2,
})

function isFiniteNumber(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

export function workoutKindLabel(kind: WorkoutKind): string {
  return WORKOUT_KIND_LABELS[kind]
}

export function workoutSourceLabel(source: WorkoutSource): string {
  return WORKOUT_SOURCE_LABELS[source]
}

export function formatDistance(distanceKm: number | null): string {
  return isFiniteNumber(distanceKm)
    ? `${numberFormatter.format(distanceKm)} км`
    : EMPTY
}

export function formatDurationMinutes(minutes: number | null): string {
  if (!isFiniteNumber(minutes) || minutes <= 0) {
    return EMPTY
  }
  const whole = Math.round(minutes)
  const hours = Math.floor(whole / 60)
  const rest = whole % 60
  if (hours === 0) {
    return `${rest} мин`
  }
  return rest === 0 ? `${hours} ч` : `${hours} ч ${rest} мин`
}

export function formatClock(totalSeconds: number | null): string {
  if (!isFiniteNumber(totalSeconds) || totalSeconds < 0) {
    return EMPTY
  }
  const rounded = Math.round(totalSeconds)
  const hours = Math.floor(rounded / 3600)
  const minutes = Math.floor((rounded % 3600) / 60)
  const seconds = rounded % 60
  const minuteText = String(minutes).padStart(hours > 0 ? 2 : 1, '0')
  const secondText = String(seconds).padStart(2, '0')
  return hours > 0
    ? `${hours}:${minuteText}:${secondText}`
    : `${minuteText}:${secondText}`
}

export function formatPace(secondsPerKm: number | null): string {
  if (!isFiniteNumber(secondsPerKm) || secondsPerKm <= 0) {
    return EMPTY
  }
  const rounded = Math.round(secondsPerKm)
  const minutes = Math.floor(rounded / 60)
  const seconds = String(rounded % 60).padStart(2, '0')
  return `${minutes}:${seconds} /км`
}

export function formatSpeed(speedKmh: number | null): string {
  return isFiniteNumber(speedKmh)
    ? `${numberFormatter.format(speedKmh)} км/ч`
    : EMPTY
}

export function formatCalories(calories: number | null): string {
  return isFiniteNumber(calories)
    ? `${new Intl.NumberFormat('ru-RU').format(calories)} ккал`
    : EMPTY
}

export function formatHeartRate(heartRate: number | null): string {
  return isFiniteNumber(heartRate)
    ? `${Math.round(heartRate)} уд/мин`
    : EMPTY
}

export function formatElevation(elevationM: number | null): string {
  return isFiniteNumber(elevationM)
    ? `${numberFormatter.format(elevationM)} м`
    : EMPTY
}

export function formatVolume(volumeKg: number | null): string {
  return isFiniteNumber(volumeKg)
    ? `${numberFormatter.format(volumeKg)} кг`
    : EMPTY
}

export function formatWorkoutDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return EMPTY
  }
  return new Intl.DateTimeFormat('ru-RU', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

export function getWorkoutTitle(workout: Workout): string {
  const title = workout.title?.trim()
  if (title) {
    return title
  }
  const distance =
    workout.distance_km !== null
      ? ` · ${formatDistance(workout.distance_km)}`
      : ''
  return `${workoutKindLabel(workout.kind)}${distance}`
}

export function getAverageHeartRate(workout: Workout): number | null {
  return workout.average_heart_rate ?? workout.details.heart_rate_avg ?? null
}

export function getMaxHeartRate(workout: Workout): number | null {
  return workout.max_heart_rate ?? null
}

export function getElevationGain(workout: Workout): number | null {
  return workout.elevation_gain_m ?? workout.details.elevation_gain_m ?? null
}

export function getRpe(workout: Workout): number | null {
  return workout.details.rpe ?? null
}

export function getPaceOrSpeed(
  workout: Workout,
): { label: string; value: string } | null {
  if (!isFiniteNumber(workout.average_speed_kmh) || workout.average_speed_kmh <= 0) {
    return null
  }
  const paceKinds: readonly WorkoutKind[] = ['RUNNING', 'WALKING', 'HIKING']
  if (paceKinds.includes(workout.kind)) {
    return {
      label: 'Темп',
      value: formatPace(3600 / workout.average_speed_kmh),
    }
  }
  return {
    label: 'Скорость',
    value: formatSpeed(workout.average_speed_kmh),
  }
}

export function formatWarning(warning: string): string | null {
  if (warning === 'NO_GPS') {
    return 'В файле нет GPS-данных: маршрут не построен.'
  }
  if (warning === 'TRACK_DOWNSAMPLED') {
    return 'Трек упрощён для отображения; сводные метрики точные.'
  }
  return null
}
