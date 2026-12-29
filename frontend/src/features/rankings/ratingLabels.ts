import { WORKOUT_KIND_LABELS } from '../workouts/types'
import type { RatingMetric, RatingSport } from './types'

export const RATING_METRIC_LABELS: Record<RatingMetric, string> = {
  duration_minutes: 'Длительность, мин',
  moving_time_seconds: 'Время в движении, с',
  distance_km: 'Дистанция, км',
  calories: 'Калории, ккал',
  average_heart_rate: 'Средний пульс, уд/мин',
  max_heart_rate: 'Максимальный пульс, уд/мин',
  elevation_gain_m: 'Набор высоты, м',
  average_speed_kmh: 'Средняя скорость, км/ч',
  max_speed_kmh: 'Максимальная скорость, км/ч',
  total_volume_kg: 'Объём, кг',
}

export const RATING_METRIC_ORDER: readonly RatingMetric[] = [
  'duration_minutes',
  'moving_time_seconds',
  'distance_km',
  'calories',
  'average_heart_rate',
  'max_heart_rate',
  'elevation_gain_m',
  'average_speed_kmh',
  'max_speed_kmh',
  'total_volume_kg',
]

export const RATING_SPORT_LABELS: Record<RatingSport, string> = {
  ALL: 'Все виды',
  RUNNING: WORKOUT_KIND_LABELS.RUNNING,
  GYM: WORKOUT_KIND_LABELS.GYM,
  CYCLING: WORKOUT_KIND_LABELS.CYCLING,
  SWIMMING: WORKOUT_KIND_LABELS.SWIMMING,
  WALKING: WORKOUT_KIND_LABELS.WALKING,
  HIKING: WORKOUT_KIND_LABELS.HIKING,
  OTHER: WORKOUT_KIND_LABELS.OTHER,
}
