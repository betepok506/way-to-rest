export type WorkoutKind =
  | 'RUNNING'
  | 'GYM'
  | 'CYCLING'
  | 'SWIMMING'
  | 'WALKING'
  | 'HIKING'
  | 'OTHER'

export type ImportableWorkoutKind = Exclude<WorkoutKind, 'GYM'>

export type WorkoutSource = 'MANUAL' | 'GPX' | 'TCX' | 'FIT'

export const WORKOUT_KIND_LABELS: Record<WorkoutKind, string> = {
  RUNNING: 'Бег',
  GYM: 'Зал',
  CYCLING: 'Велосипед',
  SWIMMING: 'Плавание',
  WALKING: 'Ходьба',
  HIKING: 'Треккинг',
  OTHER: 'Другое',
}

export const IMPORTABLE_KINDS: readonly ImportableWorkoutKind[] = [
  'RUNNING',
  'CYCLING',
  'SWIMMING',
  'WALKING',
  'HIKING',
  'OTHER',
]

export const WORKOUT_SOURCE_LABELS: Record<WorkoutSource, string> = {
  MANUAL: 'Вручную',
  GPX: 'Файл GPX',
  TCX: 'Файл TCX',
  FIT: 'Файл FIT',
}

export interface GymSet {
  reps: number
  weight_kg: number
}

export interface GymExercise {
  name: string
  sets: GymSet[]
}

export interface WorkoutDetails {
  heart_rate_avg?: number | null
  elevation_gain_m?: number | null
  rpe?: number | null
  exercises?: GymExercise[]
}

export interface Workout {
  id: string
  user_id: string
  kind: WorkoutKind
  title: string | null
  source: WorkoutSource
  imported_at: string | null
  started_at: string
  duration_minutes: number
  moving_time_seconds: number | null
  calories: number | null
  distance_km: number | null
  total_volume_kg: number | null
  elevation_gain_m: number | null
  average_heart_rate: number | null
  max_heart_rate: number | null
  average_speed_kmh: number | null
  max_speed_kmh: number | null
  details: WorkoutDetails
  notes: string | null
  created_at: string
  updated_at: string
}

export interface WorkoutSamples {
  time_s?: (number | null)[]
  distance_m?: (number | null)[]
  elevation_m?: (number | null)[]
  heart_rate?: (number | null)[]
  speed_mps?: (number | null)[]
  cadence?: (number | null)[]
  power_w?: (number | null)[]
}

export interface WorkoutSplit {
  index: number
  distance_km: number
  duration_seconds: number
  pace_seconds_per_km: number | null
  average_heart_rate: number | null
}

export interface WorkoutTrack {
  route: [number, number][]
  samples: WorkoutSamples
  splits: WorkoutSplit[]
  has_gps: boolean
  point_count: number
  file_name: string | null
}

export interface WorkoutDetail extends Workout {
  track: WorkoutTrack | null
}

export interface WorkoutPage {
  items: Workout[]
  next_cursor: string | null
  has_more: boolean
}

export interface WorkoutTotals {
  workouts_count: number
  duration_minutes: number
  distance_km: number
  calories: number
}

export interface WorkoutMonthlySummary extends WorkoutTotals {
  month: string
}

export interface WorkoutKindSummary extends WorkoutTotals {
  kind: WorkoutKind
}

export interface WorkoutSummary {
  totals: WorkoutTotals
  monthly: WorkoutMonthlySummary[]
  kinds: WorkoutKindSummary[]
}

export interface WorkoutImportResponse {
  workout: WorkoutDetail
  already_imported: boolean
  warnings: string[]
}

export interface WorkoutListFilters {
  kind?: WorkoutKind | null
  source?: WorkoutSource | null
}

export interface WorkoutListQuery extends WorkoutListFilters {
  limit?: number
  cursor?: string | null
}

export interface ImportWorkoutInput {
  file: File
  title?: string
  kind?: ImportableWorkoutKind | null
}

export interface WorkoutImportNotice {
  alreadyImported: boolean
  warnings: string[]
}

export interface WorkoutDetailLocationState {
  importNotice?: WorkoutImportNotice
}
