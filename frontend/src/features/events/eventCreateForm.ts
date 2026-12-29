import type { AccessType, CreateEventInput } from './types'

export const EVENT_CREATE_LIMITS = {
  name: 150,
  description: 2000,
  timeZone: 64,
  placeName: 200,
  address: 500,
  equipment: 1000,
  restrictions: 1000,
  maxParticipants: 10000,
} as const

const ACCESS_TYPES: readonly AccessType[] = [
  'OPEN',
  'REGISTRATION',
  'COMPETITION',
  'PARTNER_SEARCH',
]

const LOCAL_DATE_TIME_PATTERN =
  /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/
const TIME_PATTERN = /^\d{2}:\d{2}(?::\d{2})?$/
const DECIMAL_PATTERN = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/

export type EventCreateField =
  | 'name'
  | 'description'
  | 'sportTypeId'
  | 'accessType'
  | 'startsDate'
  | 'startsTime'
  | 'endsDate'
  | 'endsTime'
  | 'timeZone'
  | 'placeName'
  | 'address'
  | 'latitude'
  | 'longitude'
  | 'equipment'
  | 'restrictions'
  | 'maxParticipants'

export interface EventCreateFormValues {
  name: string
  description: string
  sportTypeId: string
  accessType: AccessType
  startsDate: string
  startsTime: string
  endsDate: string
  endsTime: string
  timeZone: string
  placeName: string
  address: string
  latitude: string
  longitude: string
  equipment: string
  restrictions: string
  maxParticipants: string
}

export type EventCreateErrors = Partial<Record<EventCreateField, string>>

export interface Coordinates {
  latitude: number
  longitude: number
}

interface LocalDateTimeParts {
  year: number
  month: number
  day: number
  hour: number
  minute: number
  second: number
}

const formatterCache = new Map<string, Intl.DateTimeFormat>()

function isAccessType(value: string): value is AccessType {
  return ACCESS_TYPES.includes(value as AccessType)
}

export function isValidTimeZone(value: string): boolean {
  if (!value.trim()) {
    return false
  }
  try {
    new Intl.DateTimeFormat('ru-RU', { timeZone: value }).format()
    return true
  } catch {
    return false
  }
}

function browserTimeZone(): string {
  try {
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone
    return zone && isValidTimeZone(zone) ? zone : 'UTC'
  } catch {
    return 'UTC'
  }
}

export function defaultTimeZone(profileTimeZone: string | null): string {
  if (profileTimeZone && isValidTimeZone(profileTimeZone)) {
    return profileTimeZone
  }
  return browserTimeZone()
}

function parseDecimal(value: string): number | null {
  const normalized = value.trim().replace(',', '.')
  if (!normalized || !DECIMAL_PATTERN.test(normalized)) {
    return null
  }
  const parsed = Number(normalized)
  return Number.isFinite(parsed) ? parsed : null
}

export function coordinatesFromFields(
  latitude: string,
  longitude: string,
): Coordinates | null {
  const parsedLatitude = parseDecimal(latitude)
  const parsedLongitude = parseDecimal(longitude)
  if (
    parsedLatitude === null ||
    parsedLongitude === null ||
    parsedLatitude < -90 ||
    parsedLatitude > 90 ||
    parsedLongitude < -180 ||
    parsedLongitude > 180
  ) {
    return null
  }
  return { latitude: parsedLatitude, longitude: parsedLongitude }
}

export function formatCoordinate(value: number): string {
  const rounded = Number(value.toFixed(6))
  return String(rounded === 0 ? 0 : rounded)
}

export function parseCoordinates(
  latitude: string | null | undefined,
  longitude: string | null | undefined,
): Coordinates | null {
  if (latitude == null || longitude == null) {
    return null
  }
  return coordinatesFromFields(latitude, longitude)
}

export function buildEventCreatePath(coordinates: Coordinates): string {
  const params = new URLSearchParams({
    lat: formatCoordinate(coordinates.latitude),
    lng: formatCoordinate(coordinates.longitude),
  })
  return `/events/new?${params.toString()}`
}

export function createEventFormValues(
  timeZone: string,
  coordinates: Coordinates | null = null,
): EventCreateFormValues {
  return {
    name: '',
    description: '',
    sportTypeId: '',
    accessType: 'OPEN',
    startsDate: '',
    startsTime: '',
    endsDate: '',
    endsTime: '',
    timeZone,
    placeName: '',
    address: '',
    latitude: coordinates ? formatCoordinate(coordinates.latitude) : '',
    longitude: coordinates ? formatCoordinate(coordinates.longitude) : '',
    equipment: '',
    restrictions: '',
    maxParticipants: '',
  }
}

function localPartsToUtcMillis(parts: LocalDateTimeParts): number {
  const date = new Date(0)
  date.setUTCFullYear(parts.year, parts.month - 1, parts.day)
  date.setUTCHours(parts.hour, parts.minute, parts.second, 0)
  return date.getTime()
}

function parseLocalDateTime(value: string): LocalDateTimeParts | null {
  const match = LOCAL_DATE_TIME_PATTERN.exec(value.trim())
  if (!match) {
    return null
  }
  const parts: LocalDateTimeParts = {
    year: Number(match[1]),
    month: Number(match[2]),
    day: Number(match[3]),
    hour: Number(match[4]),
    minute: Number(match[5]),
    second: match[6] ? Number(match[6]) : 0,
  }
  if (
    parts.month < 1 ||
    parts.month > 12 ||
    parts.day < 1 ||
    parts.day > 31 ||
    parts.hour > 23 ||
    parts.minute > 59 ||
    parts.second > 59
  ) {
    return null
  }
  const date = new Date(localPartsToUtcMillis(parts))
  if (
    Number.isNaN(date.getTime()) ||
    date.getUTCFullYear() !== parts.year ||
    date.getUTCMonth() !== parts.month - 1 ||
    date.getUTCDate() !== parts.day ||
    date.getUTCHours() !== parts.hour ||
    date.getUTCMinutes() !== parts.minute ||
    date.getUTCSeconds() !== parts.second
  ) {
    return null
  }
  return parts
}

function validDate(value: string): boolean {
  const trimmed = value.trim()
  return (
    DATE_PATTERN.test(trimmed) &&
    parseLocalDateTime(`${trimmed}T00:00`) !== null
  )
}

function validTime(value: string): boolean {
  const trimmed = value.trim()
  return (
    TIME_PATTERN.test(trimmed) &&
    parseLocalDateTime(`2000-01-01T${trimmed}`) !== null
  )
}

function combinedLocalDateTime(
  dateValue: string,
  timeValue: string,
): string | null {
  const date = dateValue.trim()
  const time = timeValue.trim()
  if (!validDate(date) || !validTime(time)) {
    return null
  }
  return `${date}T${time}`
}

function zonedParts(date: Date, timeZone: string): LocalDateTimeParts | null {
  let formatter = formatterCache.get(timeZone)
  if (!formatter) {
    try {
      formatter = new Intl.DateTimeFormat('en-US', {
        timeZone,
        hourCycle: 'h23',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      })
    } catch {
      return null
    }
    formatterCache.set(timeZone, formatter)
  }

  const values: Record<string, string> = {}
  for (const part of formatter.formatToParts(date)) {
    if (part.type !== 'literal') {
      values[part.type] = part.value
    }
  }
  const parts: LocalDateTimeParts = {
    year: Number(values.year),
    month: Number(values.month),
    day: Number(values.day),
    hour: Number(values.hour),
    minute: Number(values.minute),
    second: Number(values.second),
  }
  if (
    !Number.isInteger(parts.year) ||
    !Number.isInteger(parts.month) ||
    !Number.isInteger(parts.day) ||
    !Number.isInteger(parts.hour) ||
    !Number.isInteger(parts.minute) ||
    !Number.isInteger(parts.second)
  ) {
    return null
  }
  return parts
}

/**
 * Преобразует настенное время в выбранном IANA-поясе в UTC.
 * Возвращает null для несуществующего местного времени при переходе часов.
 */
export function localDateTimeToUtc(
  value: string,
  timeZone: string,
): Date | null {
  if (!isValidTimeZone(timeZone)) {
    return null
  }
  const local = parseLocalDateTime(value)
  if (!local) {
    return null
  }
  const target = localPartsToUtcMillis(local)
  let guess = target
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const actual = zonedParts(new Date(guess), timeZone)
    if (!actual) {
      return null
    }
    guess = target - (localPartsToUtcMillis(actual) - guess)
  }
  const finalParts = zonedParts(new Date(guess), timeZone)
  if (!finalParts || localPartsToUtcMillis(finalParts) !== target) {
    return null
  }
  return new Date(guess)
}

function hasControlCharacters(value: string): boolean {
  for (const character of value) {
    const code = character.charCodeAt(0)
    if (
      code === 127 ||
      (code < 32 && code !== 9 && code !== 10 && code !== 13)
    ) {
      return true
    }
  }
  return false
}

function validateTextLength(
  errors: EventCreateErrors,
  field: EventCreateField,
  value: string,
  maxLength: number,
  requiredMessage: string,
  tooLongMessage: string,
): void {
  const trimmed = value.trim()
  if (!trimmed) {
    errors[field] = requiredMessage
    return
  }
  if (trimmed.length > maxLength) {
    errors[field] = tooLongMessage
    return
  }
  if (hasControlCharacters(value)) {
    errors[field] = 'Уберите недопустимые символы.'
  }
}

function validateOptionalText(
  errors: EventCreateErrors,
  field: EventCreateField,
  value: string,
  maxLength: number,
  tooLongMessage: string,
): void {
  if (value.trim().length > maxLength) {
    errors[field] = tooLongMessage
    return
  }
  if (hasControlCharacters(value)) {
    errors[field] = 'Уберите недопустимые символы.'
  }
}

export function validateEventCreate(
  values: EventCreateFormValues,
  now: Date = new Date(),
): EventCreateErrors {
  const errors: EventCreateErrors = {}

  validateTextLength(
    errors,
    'name',
    values.name,
    EVENT_CREATE_LIMITS.name,
    'Укажите название события.',
    'Название должно быть не длиннее 150 символов.',
  )
  validateTextLength(
    errors,
    'description',
    values.description,
    EVENT_CREATE_LIMITS.description,
    'Опишите событие.',
    'Описание должно быть не длиннее 2000 символов.',
  )

  if (!values.sportTypeId.trim()) {
    errors.sportTypeId = 'Выберите вид спорта.'
  }
  if (!isAccessType(values.accessType)) {
    errors.accessType = 'Выберите тип доступности.'
  }

  const timeZone = values.timeZone.trim()
  if (!timeZone) {
    errors.timeZone = 'Выберите часовой пояс.'
  } else if (timeZone.length > EVENT_CREATE_LIMITS.timeZone) {
    errors.timeZone = 'Слишком длинное значение.'
  } else if (!isValidTimeZone(timeZone)) {
    errors.timeZone = 'Проверьте часовой пояс. Например, Europe/Moscow.'
  }

  const canConvert = !errors.timeZone
  let startsAt: Date | null = null
  let endsAt: Date | null = null

  if (!values.startsDate.trim()) {
    errors.startsDate = 'Укажите дату начала.'
  } else if (!validDate(values.startsDate)) {
    errors.startsDate = 'Укажите корректную дату начала.'
  }
  if (!values.startsTime.trim()) {
    errors.startsTime = 'Укажите время начала.'
  } else if (!validTime(values.startsTime)) {
    errors.startsTime = 'Укажите корректное время начала.'
  }
  if (
    !errors.startsDate &&
    !errors.startsTime &&
    canConvert &&
    combinedLocalDateTime(values.startsDate, values.startsTime)
  ) {
    startsAt = localDateTimeToUtc(
      `${values.startsDate.trim()}T${values.startsTime.trim()}`,
      timeZone,
    )
    if (!startsAt) {
      errors.startsTime = 'В выбранном часовом поясе такого времени нет.'
    }
  }

  if (!values.endsDate.trim()) {
    errors.endsDate = 'Укажите дату окончания.'
  } else if (!validDate(values.endsDate)) {
    errors.endsDate = 'Укажите корректную дату окончания.'
  }
  if (!values.endsTime.trim()) {
    errors.endsTime = 'Укажите время окончания.'
  } else if (!validTime(values.endsTime)) {
    errors.endsTime = 'Укажите корректное время окончания.'
  }
  if (
    !errors.endsDate &&
    !errors.endsTime &&
    canConvert &&
    combinedLocalDateTime(values.endsDate, values.endsTime)
  ) {
    endsAt = localDateTimeToUtc(
      `${values.endsDate.trim()}T${values.endsTime.trim()}`,
      timeZone,
    )
    if (!endsAt) {
      errors.endsTime = 'В выбранном часовом поясе такого времени нет.'
    }
  }

  if (startsAt && endsAt && endsAt.getTime() <= startsAt.getTime()) {
    errors.endsTime = 'Окончание должно быть позже начала.'
  } else if (
    endsAt &&
    !errors.endsTime &&
    endsAt.getTime() <= now.getTime()
  ) {
    errors.endsTime = 'Окончание события должно быть в будущем.'
  }

  validateOptionalText(
    errors,
    'placeName',
    values.placeName,
    EVENT_CREATE_LIMITS.placeName,
    'Название места должно быть не длиннее 200 символов.',
  )
  validateTextLength(
    errors,
    'address',
    values.address,
    EVENT_CREATE_LIMITS.address,
    'Укажите адрес.',
    'Адрес должен быть не длиннее 500 символов.',
  )

  if (!coordinatesFromFields(values.latitude, values.longitude)) {
    errors.latitude = 'Укажите точку на карте.'
    errors.longitude = 'Укажите точку на карте.'
  }

  validateOptionalText(
    errors,
    'equipment',
    values.equipment,
    EVENT_CREATE_LIMITS.equipment,
    'Инвентарь должен быть не длиннее 1000 символов.',
  )
  validateOptionalText(
    errors,
    'restrictions',
    values.restrictions,
    EVENT_CREATE_LIMITS.restrictions,
    'Ограничения должны быть не длиннее 1000 символов.',
  )

  const maxParticipants = values.maxParticipants.trim()
  if (maxParticipants) {
    if (!/^\d+$/.test(maxParticipants)) {
      errors.maxParticipants = 'Укажите целое число от 1 до 10000.'
    } else {
      const parsed = Number(maxParticipants)
      if (!Number.isSafeInteger(parsed) || parsed < 1 || parsed > 10000) {
        errors.maxParticipants = 'Укажите целое число от 1 до 10000.'
      }
    }
  }

  return errors
}

export function buildCreateEventInput(
  values: EventCreateFormValues,
  now: Date = new Date(),
): CreateEventInput | null {
  if (Object.keys(validateEventCreate(values, now)).length > 0) {
    return null
  }
  const timeZone = values.timeZone.trim()
  const startsLocal = combinedLocalDateTime(
    values.startsDate,
    values.startsTime,
  )
  const endsLocal = combinedLocalDateTime(values.endsDate, values.endsTime)
  const startsAt = startsLocal
    ? localDateTimeToUtc(startsLocal, timeZone)
    : null
  const endsAt = endsLocal ? localDateTimeToUtc(endsLocal, timeZone) : null
  const coordinates = coordinatesFromFields(values.latitude, values.longitude)
  const maxParticipants = values.maxParticipants.trim()
  if (
    !startsAt ||
    !endsAt ||
    !coordinates ||
    !isAccessType(values.accessType)
  ) {
    return null
  }

  return {
    name: values.name.trim(),
    description: values.description.trim(),
    sport_type_id: values.sportTypeId.trim(),
    access_type: values.accessType,
    starts_at: startsAt.toISOString(),
    ends_at: endsAt.toISOString(),
    time_zone: timeZone,
    place_name: values.placeName.trim() || null,
    address: values.address.trim(),
    latitude: coordinates.latitude,
    longitude: coordinates.longitude,
    equipment: values.equipment.trim() || null,
    restrictions: values.restrictions.trim() || null,
    max_participants: maxParticipants ? Number(maxParticipants) : null,
  }
}
