import { ApiError } from '../../shared/api/client'
import type { ProfileErrors, ProfileField } from './types'

const API_FIELD_TO_FORM: Record<string, ProfileField> = {
  country: 'country',
  region: 'region',
  republic: 'republic',
  city: 'city',
  time_zone: 'timeZone',
}

const FIELD_MESSAGES: Record<ProfileField, string> = {
  country: 'Проверьте название страны.',
  region: 'Проверьте название региона.',
  republic: 'Проверьте название республики.',
  city: 'Проверьте название города.',
  timeZone: 'Выберите корректный часовой пояс.',
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function fieldFromLoc(loc: unknown): ProfileField | null {
  if (!Array.isArray(loc)) {
    return null
  }
  for (const part of [...loc].reverse()) {
    if (typeof part === 'string' && part in API_FIELD_TO_FORM) {
      return API_FIELD_TO_FORM[part] ?? null
    }
  }
  return null
}

export function mapProfileError(error: unknown): {
  fieldErrors: ProfileErrors
  message?: string
} {
  if (!(error instanceof ApiError)) {
    return {
      fieldErrors: {},
      message: 'Не удалось сохранить профиль. Попробуйте ещё раз.',
    }
  }

  const fieldErrors: ProfileErrors = {}

  if (error.code === 'INVALID_TIME_ZONE') {
    fieldErrors.timeZone = 'Проверьте часовой пояс. Например, Europe/Moscow.'
    return { fieldErrors }
  }

  if (error.code === 'VALIDATION_ERROR' && error.details) {
    const rawErrors = error.details.errors
    if (Array.isArray(rawErrors)) {
      for (const item of rawErrors) {
        if (!isRecord(item)) {
          continue
        }
        const field = fieldFromLoc(item.loc)
        if (field && !fieldErrors[field]) {
          fieldErrors[field] = FIELD_MESSAGES[field]
        }
      }
    }
    if (Object.keys(fieldErrors).length > 0) {
      return { fieldErrors }
    }
    return { fieldErrors, message: 'Проверьте правильность заполнения полей.' }
  }

  const messageByCode: Record<string, string> = {
    USER_NOT_FOUND: 'Профиль не найден. Войдите снова.',
    RATE_LIMIT_EXCEEDED: 'Слишком много попыток. Попробуйте немного позже.',
    NETWORK_ERROR: 'Не удалось подключиться к серверу. Проверьте соединение.',
    TOKEN_EXPIRED: 'Сессия истекла. Войдите снова.',
    TOKEN_INVALID: 'Сессия недействительна. Войдите снова.',
    NOT_AUTHENTICATED: 'Требуется вход в аккаунт.',
    USER_INACTIVE: 'Аккаунт деактивирован.',
  }

  return {
    fieldErrors,
    message:
      messageByCode[error.code] ??
      (error.status >= 500 || error.status === 0
        ? 'Сервер временно недоступен. Попробуйте позже.'
        : 'Не удалось сохранить профиль. Попробуйте ещё раз.'),
  }
}
