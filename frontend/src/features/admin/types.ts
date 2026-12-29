import type { RatingMetric, RatingSport } from '../rankings/types'
import type { WorkoutKind } from '../workouts/types'

export interface AdminOverview {
  users_count: number
  active_users_count: number
}

export interface SportField {
  id: string
  sport: WorkoutKind
  metric: RatingMetric
  coefficient: number
  created_at: string
  updated_at: string
}

export interface SportFieldPage {
  items: SportField[]
  next_cursor: string | null
  has_more: boolean
}

export interface ParticipantCategory {
  id: string
  code: string
  name: string
  coefficient: number
  sort_order: number
  created_at: string
  updated_at: string
}

export interface ParticipantCategoryPage {
  items: ParticipantCategory[]
  next_cursor: string | null
  has_more: boolean
}

export interface RatingTitle {
  id: string
  sport: RatingSport
  title: string
  color: string
  min_points: number
  created_at: string
  updated_at: string
}

export interface RatingTitlePage {
  items: RatingTitle[]
  next_cursor: string | null
  has_more: boolean
}

export interface CreateSportFieldInput {
  sport: WorkoutKind
  metric: RatingMetric
  coefficient: number
}

export interface UpdateSportFieldInput {
  coefficient: number
}

export interface CreateCategoryInput {
  code: string
  name: string
  coefficient: number
}

export interface UpdateCategoryInput {
  name?: string
  coefficient?: number
}

export interface CreateRatingTitleInput {
  sport: RatingSport
  title: string
  color: string
  min_points: number
}

export interface UpdateRatingTitleInput {
  title?: string
  color?: string
  min_points?: number
}
