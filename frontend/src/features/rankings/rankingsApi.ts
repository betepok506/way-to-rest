import { ApiError, apiRequest } from '../../shared/api/client'
import type { WorkoutKind } from '../workouts/types'
import type {
  RankingLeaderboardPage,
  RankingListQuery,
  RankingMeta,
  UserRanking,
} from './types'

function withQuery(path: string, params: URLSearchParams): string {
  const query = params.toString()
  return query ? `${path}?${query}` : path
}

export function buildRankingParams(query: RankingListQuery): URLSearchParams {
  const params = new URLSearchParams()
  if (query.kind) {
    params.set('kind', query.kind)
  }
  if (query.category) {
    params.set('category', query.category)
  }
  if (query.city) {
    params.set('city', query.city)
  }
  if (query.q?.trim()) {
    params.set('q', query.q.trim())
  }
  if (query.limit !== undefined) {
    params.set('limit', String(query.limit))
  }
  if (query.cursor) {
    params.set('cursor', query.cursor)
  }
  return params
}

export function listRankings(
  query: RankingListQuery,
  signal?: AbortSignal,
): Promise<RankingLeaderboardPage> {
  return apiRequest<RankingLeaderboardPage>(
    withQuery('/api/v2/rankings/leaderboard', buildRankingParams(query)),
    { auth: false, signal },
  )
}

export function getRankingMeta(signal?: AbortSignal): Promise<RankingMeta> {
  return apiRequest<RankingMeta>('/api/v2/rankings/meta', {
    auth: false,
    signal,
  })
}

export function getUserRanking(
  username: string,
  kind?: WorkoutKind | null,
  signal?: AbortSignal,
): Promise<UserRanking> {
  const params = new URLSearchParams()
  if (kind) {
    params.set('kind', kind)
  }
  return apiRequest<UserRanking>(
    withQuery(
      `/api/v2/rankings/users/${encodeURIComponent(username)}`,
      params,
    ),
    { auth: false, signal },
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

export function rankingLoadMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'USER_NOT_FOUND') {
      return 'Пользователь не найден.'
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
  return 'Не удалось загрузить рейтинг. Попробуйте ещё раз.'
}
