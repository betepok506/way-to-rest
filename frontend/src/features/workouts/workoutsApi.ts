import { ApiError, apiRequest } from '../../shared/api/client'
import type {
  ImportWorkoutInput,
  WorkoutDetail,
  WorkoutImportResponse,
  WorkoutListQuery,
  WorkoutPage,
  WorkoutSummary,
} from './types'

function withQuery(path: string, params: URLSearchParams): string {
  const query = params.toString()
  return query ? `${path}?${query}` : path
}

export function buildWorkoutListParams(
  query: WorkoutListQuery,
): URLSearchParams {
  const params = new URLSearchParams()
  if (query.kind) {
    params.set('kind', query.kind)
  }
  if (query.source) {
    params.set('source', query.source)
  }
  if (query.limit !== undefined) {
    params.set('limit', String(query.limit))
  }
  if (query.cursor) {
    params.set('cursor', query.cursor)
  }
  return params
}

export function listWorkouts(
  query: WorkoutListQuery,
  signal?: AbortSignal,
): Promise<WorkoutPage> {
  return apiRequest<WorkoutPage>(
    withQuery('/api/v2/workouts', buildWorkoutListParams(query)),
    { signal },
  )
}

export function getWorkoutSummary(
  signal?: AbortSignal,
): Promise<WorkoutSummary> {
  return apiRequest<WorkoutSummary>('/api/v2/workouts/summary', { signal })
}

export function getWorkout(
  workoutId: string,
  signal?: AbortSignal,
): Promise<WorkoutDetail> {
  return apiRequest<WorkoutDetail>(
    `/api/v2/workouts/${encodeURIComponent(workoutId)}`,
    { signal },
  )
}

export function importWorkout(
  input: ImportWorkoutInput,
): Promise<WorkoutImportResponse> {
  const body = new FormData()
  body.append('file', input.file, input.file.name)
  if (input.title && input.title.trim()) {
    body.append('title', input.title.trim())
  }
  if (input.kind) {
    body.append('kind', input.kind)
  }
  return apiRequest<WorkoutImportResponse>('/api/v2/workouts/import', {
    method: 'POST',
    body,
  })
}

export function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}

export function workoutLoadMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'WORKOUT_NOT_FOUND') {
      return 'Тренировка не найдена или недоступна.'
    }
    if (error.code === 'NETWORK_ERROR' || error.status === 0) {
      return 'Не удалось подключиться к серверу. Проверьте соединение.'
    }
    if (error.status === 429) {
      return 'Слишком много запросов. Попробуйте немного позже.'
    }
    if (error.status >= 500) {
      return 'Сервер временно недоступен. Попробуйте позже.'
    }
  }
  return 'Не удалось загрузить тренировки. Попробуйте ещё раз.'
}
