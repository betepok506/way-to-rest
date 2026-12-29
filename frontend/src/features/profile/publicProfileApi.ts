import { ApiError, apiRequest } from '../../shared/api/client'
import type { UserCategory } from '../auth/types'

export interface PublicProfile {
  id: string
  username: string
  country: string | null
  region: string | null
  republic: string | null
  city: string | null
  first_name: string | null
  last_name: string | null
  middle_name: string | null
  full_name: string | null
  category: UserCategory | null
}

export function getPublicProfile(
  username: string,
  signal?: AbortSignal,
): Promise<PublicProfile> {
  return apiRequest<PublicProfile>(
    `/api/v2/users/${encodeURIComponent(username)}`,
    { auth: false, signal },
  )
}

export function publicProfileLoadMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'USER_NOT_FOUND' || error.code === 'PROFILE_NOT_FOUND') {
      return 'Профиль участника не найден.'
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
  return 'Не удалось загрузить профиль. Попробуйте ещё раз.'
}
