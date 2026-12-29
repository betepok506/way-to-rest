import { ApiError } from '../../shared/api/client'
import {
  fallbackErrorMessage,
  fieldFromLoc,
  isRecord,
} from '../../shared/api/errorDetails'

export const ADMIN_ACCESS_DENIED_MESSAGE =
  'Недостаточно прав для администрирования.'

export type AdminField =
  | 'sport'
  | 'metric'
  | 'coefficient'
  | 'code'
  | 'name'
  | 'title'
  | 'color'
  | 'min_points'

export type AdminFieldErrors = Partial<Record<AdminField, string>>

export interface AdminErrorMapping {
  fieldErrors: AdminFieldErrors
  message?: string
}

const ADMIN_FIELDS: readonly AdminField[] = [
  'sport',
  'metric',
  'coefficient',
  'code',
  'name',
  'title',
  'color',
  'min_points',
]

const FIELD_MESSAGES: Record<AdminField, string> = {
  sport: 'Выберите вид из списка.',
  metric: 'Выберите метрику из списка.',
  coefficient: 'Укажите корректный коэффициент.',
  code: 'Код категории: 2–32 латинских символа, первая — буква; допустимы цифры и подчёркивание.',
  name: 'Проверьте название категории.',
  title: 'Проверьте название титула.',
  color: 'Цвет должен быть в формате #RRGGBB.',
  min_points: 'Укажите целое неотрицательное число баллов.',
}

const MESSAGE_BY_CODE: Record<string, string> = {
  ADMIN_REQUIRED: 'Недостаточно прав для выполнения действия.',
  FORBIDDEN: 'Недостаточно прав для выполнения действия.',
  RATING_FIELD_EXISTS:
    'Поле с такой метрикой для выбранного вида уже существует.',
  PARTICIPANT_CATEGORY_EXISTS:
    'Категория с таким кодом или названием уже существует.',
  PARTICIPANT_CATEGORY_IN_USE:
    'Категорию нельзя удалить: она назначена хотя бы одному пользователю.',
  RATING_TITLE_EXISTS:
    'Титул с таким названием или порогом баллов для выбранного вида уже существует.',
  RATING_FIELD_NOT_FOUND:
    'Поле не найдено. Возможно, его уже удалили. Обновите список.',
  PARTICIPANT_CATEGORY_NOT_FOUND:
    'Категория не найдена. Возможно, её уже удалили. Обновите список.',
  RATING_TITLE_NOT_FOUND:
    'Титул не найден. Возможно, его уже удалили. Обновите список.',
  NOT_AUTHENTICATED: 'Сессия истекла. Войдите снова.',
  TOKEN_EXPIRED: 'Сессия истекла. Войдите снова.',
  TOKEN_INVALID: 'Сессия истекла. Войдите снова.',
  USER_INACTIVE: 'Аккаунт деактивирован.',
  NETWORK_ERROR: 'Не удалось подключиться к серверу. Проверьте соединение.',
  RATE_LIMIT_EXCEEDED: 'Слишком много запросов. Попробуйте немного позже.',
}

function isAdminField(value: unknown): value is AdminField {
  return (
    typeof value === 'string' &&
    ADMIN_FIELDS.includes(value as AdminField)
  )
}

function validationFieldErrors(error: ApiError): AdminFieldErrors {
  const fieldErrors: AdminFieldErrors = {}
  const rawErrors = error.details?.errors
  if (!Array.isArray(rawErrors)) {
    return fieldErrors
  }
  for (const item of rawErrors) {
    if (!isRecord(item)) {
      continue
    }
    const field = fieldFromLoc(item.loc, (part) =>
      isAdminField(part) ? part : null,
    )
    if (field && !fieldErrors[field]) {
      fieldErrors[field] = FIELD_MESSAGES[field]
    }
  }
  return fieldErrors
}

function fallbackByStatus(error: ApiError): string {
  switch (error.status) {
    case 0:
      return MESSAGE_BY_CODE.NETWORK_ERROR
    case 401:
      return MESSAGE_BY_CODE.NOT_AUTHENTICATED
    case 403:
      return MESSAGE_BY_CODE.ADMIN_REQUIRED
    case 404:
      return 'Данные не найдены. Возможно, запись уже удалена. Обновите список.'
    case 409:
      return 'Не удалось выполнить действие: данные уже существуют или используются.'
    case 422:
      return 'Проверьте правильность заполнения полей.'
    case 429:
      return MESSAGE_BY_CODE.RATE_LIMIT_EXCEEDED
    default:
      return fallbackErrorMessage(
        error,
        'Не удалось выполнить запрос. Попробуйте ещё раз.',
      )
  }
}

export function mapAdminError(error: unknown): AdminErrorMapping {
  if (!(error instanceof ApiError)) {
    return {
      fieldErrors: {},
      message: 'Не удалось выполнить запрос. Попробуйте ещё раз.',
    }
  }

  if (error.code === 'VALIDATION_ERROR') {
    const fieldErrors = validationFieldErrors(error)
    if (Object.keys(fieldErrors).length > 0) {
      return { fieldErrors }
    }
    return {
      fieldErrors,
      message: 'Проверьте правильность заполнения полей.',
    }
  }

  return {
    fieldErrors: {},
    message: MESSAGE_BY_CODE[error.code] ?? fallbackByStatus(error),
  }
}

export function adminLoadMessage(
  error: unknown,
  fallback = 'Не удалось загрузить данные. Попробуйте ещё раз.',
): string {
  const mapped = mapAdminError(error)
  if (mapped.message) {
    return mapped.message
  }
  return Object.values(mapped.fieldErrors)[0] ?? fallback
}

export function firstAdminErrorMessage(
  mapping: AdminErrorMapping,
  fallback: string,
): string {
  return (
    mapping.message ??
    Object.values(mapping.fieldErrors)[0] ??
    fallback
  )
}
