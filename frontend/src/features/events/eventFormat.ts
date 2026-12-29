import {
  CITIES,
  REGIONS,
} from '../../shared/geography/russian-geography'
import { ACCESS_TYPE_LABELS, type Event } from './types'

const EVENT_ADDRESS_VISIBLE_PARTS = 3
const POSTAL_CODE_PATTERN = /^\d{5,6}$/
const COUNTRY_NAMES = new Set([
  'россия',
  'российская федерация',
  'рф',
  'russia',
  'russian federation',
])
const LOCALITY_PREFIX = new RegExp(
  [
    '^(?:г\\.?|город|пос\\.?|посёлок|поселок|',
    'с\\.?|село|д\\.?|деревня|станица|хутор|',
    'респ\\.?|республика|обл\\.?|область|край)\\s+',
  ].join(''),
)
const SETTLEMENT_PREFIX = new RegExp(
  [
    '^(?:деревня|село|посёлок|поселок|станица|',
    'хутор|рабочий посёлок|снт|днт)\\s+',
  ].join(''),
)
const ADMINISTRATIVE_PATTERNS: readonly RegExp[] = [
  /\b(?:федеральный|городской|муниципальный) округ\b/,
  /\bмуниципальный район\b/,
  /\b(?:городское|сельское) поселение\b/,
  /\b(?:автономный округ|автономная область)\b/,
  /(?:^|\s)(?:область|край|республика|обл\.?|респ\.?)$/,
  SETTLEMENT_PREFIX,
]

function normalizeAddressPart(value: string): string {
  return value
    .trim()
    .toLocaleLowerCase('ru-RU')
    .replace(/ё/g, 'е')
    .replace(/\s+/g, ' ')
}

function stripLocalityPrefix(value: string): string {
  return value.replace(LOCALITY_PREFIX, '')
}

function regionDisplayNames(): string[] {
  return REGIONS.flatMap((region) => {
    const names = [normalizeAddressPart(region.fullname)]
    const shortName = normalizeAddressPart(region.name)
    if (region.republic || shortName === names[0]) {
      names.push(shortName)
    }
    return names
  })
}

const CITY_NAMES = new Set(
  CITIES.map((city) => normalizeAddressPart(city.name)),
)
const REGION_NAMES = new Set(regionDisplayNames())

function isAdministrativePart(part: string): boolean {
  const normalized = normalizeAddressPart(part)
  const localityName = stripLocalityPrefix(normalized)
  return (
    COUNTRY_NAMES.has(normalized) ||
    POSTAL_CODE_PATTERN.test(normalized) ||
    ADMINISTRATIVE_PATTERNS.some((pattern) => pattern.test(normalized)) ||
    CITY_NAMES.has(localityName) ||
    REGION_NAMES.has(normalized) ||
    REGION_NAMES.has(localityName)
  )
}

function validDate(value: string): Date | null {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

function validTimeZone(value: string | null): string | undefined {
  if (!value) {
    return undefined
  }
  try {
    new Intl.DateTimeFormat('ru-RU', { timeZone: value }).format()
    return value
  } catch {
    return undefined
  }
}

export function formatEventDateRange(event: Event): string {
  const startsAt = validDate(event.starts_at)
  const endsAt = validDate(event.ends_at)
  if (!startsAt) {
    return 'Дата не указана'
  }
  const timeZone = validTimeZone(event.time_zone)
  const dateFormatter = new Intl.DateTimeFormat('ru-RU', {
    day: 'numeric',
    month: 'long',
    weekday: 'short',
    timeZone,
  })
  const timeFormatter = new Intl.DateTimeFormat('ru-RU', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone,
  })
  const dateKeyFormatter = new Intl.DateTimeFormat('ru-RU', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    timeZone,
  })

  if (!endsAt) {
    return `${dateFormatter.format(startsAt)} · ${timeFormatter.format(startsAt)}`
  }
  if (dateKeyFormatter.format(startsAt) === dateKeyFormatter.format(endsAt)) {
    const start = dateFormatter.format(startsAt)
    const startTime = timeFormatter.format(startsAt)
    return `${start} · ${startTime}–${timeFormatter.format(endsAt)}`
  }
  const start = dateFormatter.format(startsAt)
  const startTime = timeFormatter.format(startsAt)
  const end = dateFormatter.format(endsAt)
  return `${start} · ${startTime} — ${end} · ${timeFormatter.format(endsAt)}`
}

export function formatShortEventAddress(
  event: Pick<Event, 'address'>,
): string {
  const parts = event.address
    .split(',')
    .map((part) => part.trim())
    .filter((part) => part.length > 0)
  const visibleParts = parts
    .filter((part) => !isAdministrativePart(part))
    .slice(0, EVENT_ADDRESS_VISIBLE_PARTS)
  if (visibleParts.length === 0) {
    return 'Адрес не указан'
  }
  return visibleParts.join(', ')
}

export function getEventPlaceName(
  event: Pick<Event, 'place_name'>,
): string | null {
  const placeName = event.place_name?.trim()
  return placeName ? placeName : null
}

export function formatParticipants(event: Event): string {
  if (event.max_participants !== null) {
    return `${event.participants_count} / ${event.max_participants} участников`
  }
  return `${event.participants_count} участников`
}

export function formatDistance(event: Event): string | null {
  if (event.distance_km === null) {
    return null
  }
  return `${event.distance_km.toFixed(1)} км`
}

export function accessTypeLabel(event: Event): string {
  return ACCESS_TYPE_LABELS[event.access_type]
}
