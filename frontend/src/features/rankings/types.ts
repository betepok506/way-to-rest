import type { WorkoutKind } from '../workouts/types'

export type RatingSport = WorkoutKind | 'ALL'

export type RatingMetric =
  | 'duration_minutes'
  | 'moving_time_seconds'
  | 'distance_km'
  | 'calories'
  | 'average_heart_rate'
  | 'max_heart_rate'
  | 'elevation_gain_m'
  | 'average_speed_kmh'
  | 'max_speed_kmh'
  | 'total_volume_kg'

export interface RankingTitle {
  name: string
  color: string
}

export interface RankingCategory {
  code: string
  name: string
}

export interface RankingRow {
  user_id: string
  username: string
  full_name: string | null
  city: string | null
  category: RankingCategory | null
  rating: number
  position: number
  title: RankingTitle | null
}

export interface RankingLeaderboardPage {
  items: RankingRow[]
  next_cursor: string | null
  has_more: boolean
  window_days: number
}

export interface RankingMeta {
  categories: RankingCategory[]
  cities: string[]
  window_days: number
  history_days: number
}

export interface RankingHistoryPoint {
  date: string
  rating: number
}

export interface RankingAchievement {
  code: string
  title: string
  description: string
  color: string
  unlocked: boolean
  progress: number
  target: number
}

export interface UserRanking {
  username: string
  kind: RatingSport
  rating: number
  position: number | null
  title: RankingTitle | null
  window_days: number
  history_days: number
  history: RankingHistoryPoint[]
  achievements: RankingAchievement[]
}

export interface RankingListFilters {
  kind?: WorkoutKind | null
  category?: string | null
  city?: string | null
  q?: string | null
}

export interface RankingListQuery extends RankingListFilters {
  limit?: number
  cursor?: string | null
}
