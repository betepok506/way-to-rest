import {
  ACCESS_TYPE_LABELS,
  type EventFiltersErrors,
  type EventFiltersValues,
  type MapBounds,
} from './types'

export const EMPTY_EVENT_FILTERS: EventFiltersValues = {
  q: '',
  sportTypeId: '',
  accessType: '',
  timeFrom: '',
  timeTo: '',
}

const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const ACCESS_TYPE_VALUES = Object.keys(ACCESS_TYPE_LABELS)

function isAccessType(value: string): boolean {
  return ACCESS_TYPE_VALUES.includes(value)
}

function parseLocalDate(value: string): Date | null {
  if (!DATE_PATTERN.test(value)) {
    return null
  }
  const [year, month, day] = value.split('-').map(Number)
  const date = new Date(year, month - 1, day)
  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null
  }
  return date
}

export function localDateStartIso(value: string): string | undefined {
  const date = parseLocalDate(value)
  return date ? date.toISOString() : undefined
}

export function localDateEndIso(value: string): string | undefined {
  const date = parseLocalDate(value)
  if (!date) {
    return undefined
  }
  date.setHours(23, 59, 59, 999)
  return date.toISOString()
}

export function validateEventFilters(
  filters: EventFiltersValues,
  allowedSportTypeIds?: readonly string[],
): EventFiltersErrors {
  const errors: EventFiltersErrors = {}
  if (filters.q.trim().length > 100) {
    errors.q = 'Поисковый запрос должен быть не длиннее 100 символов.'
  }
  if (filters.sportTypeId) {
    const validShape = UUID_PATTERN.test(filters.sportTypeId)
    const inAllowedSet =
      allowedSportTypeIds === undefined ||
      allowedSportTypeIds.includes(filters.sportTypeId)
    if (!validShape || !inAllowedSet) {
      errors.sportTypeId = 'Выберите вид спорта из списка.'
    }
  }
  if (filters.accessType && !isAccessType(filters.accessType)) {
    errors.accessType = 'Выберите тип доступности из списка.'
  }
  if (filters.timeFrom && !parseLocalDate(filters.timeFrom)) {
    errors.timeFrom = 'Укажите корректную дату.'
  }
  if (filters.timeTo && !parseLocalDate(filters.timeTo)) {
    errors.timeTo = 'Укажите корректную дату.'
  }
  if (
    !errors.timeFrom &&
    !errors.timeTo &&
    filters.timeFrom &&
    filters.timeTo &&
    filters.timeFrom > filters.timeTo
  ) {
    errors.timeTo = 'Дата окончания должна быть не раньше даты начала.'
  }
  return errors
}

export function normalizeEventFilters(
  filters: EventFiltersValues,
): EventFiltersValues {
  return {
    ...filters,
    q: filters.q.trim(),
  }
}

export function buildEventListParams(
  filters: EventFiltersValues,
  bounds: MapBounds,
  cursor: string | null = null,
): URLSearchParams {
  const params = new URLSearchParams({
    limit: '100',
    sort: 'starts_at',
    order: 'asc',
    min_latitude: String(bounds.minLatitude),
    min_longitude: String(bounds.minLongitude),
    max_latitude: String(bounds.maxLatitude),
    max_longitude: String(bounds.maxLongitude),
  })

  const q = filters.q.trim()
  if (q) {
    params.set('q', q)
  }
  if (filters.sportTypeId) {
    params.set('sport_type_id', filters.sportTypeId)
  }
  if (filters.accessType) {
    params.set('access_type', filters.accessType)
  }
  const timeFrom = localDateStartIso(filters.timeFrom)
  if (timeFrom) {
    params.set('time_from', timeFrom)
  }
  const timeTo = localDateEndIso(filters.timeTo)
  if (timeTo) {
    params.set('time_to', timeTo)
  }
  if (cursor) {
    params.set('cursor', cursor)
  }
  return params
}
