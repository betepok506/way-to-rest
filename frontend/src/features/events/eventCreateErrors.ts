import { ApiError } from '../../shared/api/client'
import {
  fallbackErrorMessage,
  fieldFromLoc,
  isRecord,
} from '../../shared/api/errorDetails'
import type { EventCreateErrors, EventCreateField } from './eventCreateForm'

const API_FIELD_TO_FORM: Record<string, EventCreateField> = {
  name: 'name',
  description: 'description',
  sport_type_id: 'sportTypeId',
  access_type: 'accessType',
  starts_at: 'startsDate',
  ends_at: 'endsDate',
  time_zone: 'timeZone',
  place_name: 'placeName',
  address: 'address',
  latitude: 'latitude',
  longitude: 'longitude',
  equipment: 'equipment',
  restrictions: 'restrictions',
  max_participants: 'maxParticipants',
}

const FIELD_MESSAGES: Record<EventCreateField, string> = {
  name: 'Проверьте название события.',
  description: 'Проверьте описание события.',
  sportTypeId: 'Выберите активный вид спорта.',
  accessType: 'Выберите тип доступности.',
  startsDate: 'Проверьте дату и время начала.',
  startsTime: 'Проверьте время начала.',
  endsDate: 'Проверьте дату и время окончания.',
  endsTime: 'Проверьте время окончания.',
  timeZone: 'Проверьте часовой пояс. Например, Europe/Moscow.',
  placeName: 'Проверьте название места.',
  address: 'Проверьте адрес.',
  latitude: 'Проверьте точку на карте.',
  longitude: 'Проверьте точку на карте.',
  equipment: 'Проверьте список инвентаря.',
  restrictions: 'Проверьте ограничения.',
  maxParticipants: 'Укажите целое число от 1 до 10000.',
}

export function mapEventCreateError(error: unknown): {
  fieldErrors: EventCreateErrors
  message?: string
} {
  if (!(error instanceof ApiError)) {
    return {
      fieldErrors: {},
      message: 'Не удалось создать событие. Попробуйте ещё раз.',
    }
  }

  const fieldErrors: EventCreateErrors = {}

  if (error.code === 'INVALID_TIME_ZONE') {
    return {
      fieldErrors,
      message: 'Проверьте часовой пояс в профиле и попробуйте снова.',
    }
  }
  if (error.code === 'SPORT_TYPE_NOT_FOUND') {
    fieldErrors.sportTypeId = 'Этот вид спорта недоступен. Выберите другой.'
    return { fieldErrors }
  }

  if (error.code === 'VALIDATION_ERROR' && error.details) {
    const rawErrors = error.details.errors
    let hasTimeZoneError = false
    if (Array.isArray(rawErrors)) {
      for (const item of rawErrors) {
        if (!isRecord(item)) {
          continue
        }
        const field = fieldFromLoc(
          item.loc,
          (part) => API_FIELD_TO_FORM[part] ?? null,
        )
        if (field === 'timeZone') {
          hasTimeZoneError = true
          continue
        }
        if (field && !fieldErrors[field]) {
          fieldErrors[field] = FIELD_MESSAGES[field]
        }
      }
    }
    if (hasTimeZoneError) {
      return {
        fieldErrors,
        message: 'Проверьте часовой пояс в профиле и попробуйте снова.',
      }
    }
    if (Object.keys(fieldErrors).length > 0) {
      return { fieldErrors }
    }
    return {
      fieldErrors,
      message: 'Проверьте правильность заполнения полей.',
    }
  }

  const messageByCode: Record<string, string> = {
    NETWORK_ERROR: 'Не удалось подключиться к серверу. Проверьте соединение.',
    RATE_LIMIT_EXCEEDED: 'Слишком много запросов. Попробуйте немного позже.',
    NOT_AUTHENTICATED: 'Сессия истекла. Войдите снова.',
    TOKEN_EXPIRED: 'Сессия истекла. Войдите снова.',
    TOKEN_INVALID: 'Сессия истекла. Войдите снова.',
    USER_INACTIVE: 'Аккаунт деактивирован.',
    FORBIDDEN: 'Недостаточно прав для создания события.',
  }

  return {
    fieldErrors,
    message:
      messageByCode[error.code] ??
      fallbackErrorMessage(
        error,
        'Не удалось создать событие. Попробуйте ещё раз.',
      ),
  }
}
