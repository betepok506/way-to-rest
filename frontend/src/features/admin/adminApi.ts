import { apiRequest } from '../../shared/api/client'
import type { RatingSport } from '../rankings/types'
import type { WorkoutKind } from '../workouts/types'
import type {
  AdminOverview,
  CreateCategoryInput,
  CreateRatingTitleInput,
  CreateSportFieldInput,
  ParticipantCategory,
  ParticipantCategoryPage,
  RatingTitle,
  RatingTitlePage,
  SportField,
  SportFieldPage,
  UpdateCategoryInput,
  UpdateRatingTitleInput,
  UpdateSportFieldInput,
} from './types'

function sportQuery(sport: RatingSport): string {
  return `?sport=${encodeURIComponent(sport)}`
}

export function getAdminOverview(
  signal?: AbortSignal,
): Promise<AdminOverview> {
  return apiRequest<AdminOverview>('/api/v2/admin/overview', { signal })
}

export function listSportFields(
  sport: WorkoutKind,
  signal?: AbortSignal,
): Promise<SportFieldPage> {
  return apiRequest<SportFieldPage>(
    `/api/v2/admin/sport-fields${sportQuery(sport)}`,
    { signal },
  )
}

export function createSportField(
  input: CreateSportFieldInput,
): Promise<SportField> {
  return apiRequest<SportField>('/api/v2/admin/sport-fields', {
    method: 'POST',
    body: input,
  })
}

export function updateSportField(
  id: string,
  input: UpdateSportFieldInput,
): Promise<SportField> {
  return apiRequest<SportField>(
    `/api/v2/admin/sport-fields/${encodeURIComponent(id)}`,
    { method: 'PATCH', body: input },
  )
}

export function deleteSportField(id: string): Promise<void> {
  return apiRequest<void>(
    `/api/v2/admin/sport-fields/${encodeURIComponent(id)}`,
    { method: 'DELETE' },
  )
}

export function listCategories(
  signal?: AbortSignal,
): Promise<ParticipantCategoryPage> {
  return apiRequest<ParticipantCategoryPage>('/api/v2/admin/categories', {
    signal,
  })
}

export function createCategory(
  input: CreateCategoryInput,
): Promise<ParticipantCategory> {
  return apiRequest<ParticipantCategory>('/api/v2/admin/categories', {
    method: 'POST',
    body: input,
  })
}

export function updateCategory(
  id: string,
  input: UpdateCategoryInput,
): Promise<ParticipantCategory> {
  return apiRequest<ParticipantCategory>(
    `/api/v2/admin/categories/${encodeURIComponent(id)}`,
    { method: 'PATCH', body: input },
  )
}

export function deleteCategory(id: string): Promise<void> {
  return apiRequest<void>(
    `/api/v2/admin/categories/${encodeURIComponent(id)}`,
    { method: 'DELETE' },
  )
}

export function listRatingTitles(
  sport: RatingSport,
  signal?: AbortSignal,
): Promise<RatingTitlePage> {
  return apiRequest<RatingTitlePage>(
    `/api/v2/admin/rating-titles${sportQuery(sport)}`,
    { signal },
  )
}

export function createRatingTitle(
  input: CreateRatingTitleInput,
): Promise<RatingTitle> {
  return apiRequest<RatingTitle>('/api/v2/admin/rating-titles', {
    method: 'POST',
    body: input,
  })
}

export function updateRatingTitle(
  id: string,
  input: UpdateRatingTitleInput,
): Promise<RatingTitle> {
  return apiRequest<RatingTitle>(
    `/api/v2/admin/rating-titles/${encodeURIComponent(id)}`,
    { method: 'PATCH', body: input },
  )
}

export function deleteRatingTitle(id: string): Promise<void> {
  return apiRequest<void>(
    `/api/v2/admin/rating-titles/${encodeURIComponent(id)}`,
    { method: 'DELETE' },
  )
}

export function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}
