import { RATING_METRIC_ORDER } from '../rankings/ratingLabels'
import type { RatingMetric } from '../rankings/types'
import type { SportField } from './types'

export const MAX_SPORT_COEFFICIENT = 1_000_000
export const MAX_CATEGORY_COEFFICIENT = 1_000_000
export const MAX_CATEGORY_CODE_LENGTH = 32
export const MAX_CATEGORY_NAME_LENGTH = 100
export const MAX_TITLE_LENGTH = 100
export const MAX_COLOR_LENGTH = 7
export const MAX_MIN_POINTS = 2_147_483_647

export const CATEGORY_CODE_PATTERN = /^[A-Za-z][A-Za-z0-9_]{1,31}$/
export const COLOR_PATTERN = /^#[0-9A-Fa-f]{6}$/

export const SPORT_COEFFICIENT_ERROR = 'Укажите число от 0 до 1 000 000.'
export const CATEGORY_COEFFICIENT_ERROR =
  'Укажите число больше 0 и не больше 1 000 000.'
export const CATEGORY_CODE_ERROR =
  'Код: 2–32 латинских символа, первая — буква; допустимы цифры и подчёркивание.'
export const CATEGORY_NAME_ERROR = 'Укажите название категории.'
export const CATEGORY_NAME_LENGTH_ERROR =
  'Название категории не должно превышать 100 символов.'
export const TITLE_ERROR = 'Укажите название титула.'
export const TITLE_LENGTH_ERROR =
  'Название титула не должно превышать 100 символов.'
export const COLOR_ERROR = 'Укажите цвет в формате #RRGGBB.'
export const MIN_POINTS_ERROR = 'Укажите целое число баллов от 0.'

const NUMBER_PATTERN = /^-?\d+(?:[.,]\d+)?$/

function parseNumber(raw: string): number | null {
  const trimmed = raw.trim()
  if (!trimmed) {
    return null
  }
  const normalized = NUMBER_PATTERN.test(trimmed)
    ? trimmed.replace(',', '.')
    : trimmed
  const value = Number(normalized)
  return Number.isFinite(value) ? value : null
}

export function parseSportCoefficient(raw: string): number | null {
  const value = parseNumber(raw)
  if (
    value === null ||
    value < 0 ||
    value > MAX_SPORT_COEFFICIENT
  ) {
    return null
  }
  return value
}

export function validateSportCoefficient(raw: string): string | null {
  return parseSportCoefficient(raw) === null
    ? SPORT_COEFFICIENT_ERROR
    : null
}

export function parseCategoryCoefficient(raw: string): number | null {
  const value = parseNumber(raw)
  if (
    value === null ||
    value <= 0 ||
    value > MAX_CATEGORY_COEFFICIENT
  ) {
    return null
  }
  return value
}

export function validateCategoryCoefficient(raw: string): string | null {
  return parseCategoryCoefficient(raw) === null
    ? CATEGORY_COEFFICIENT_ERROR
    : null
}

export function normalizeCategoryCode(raw: string): string {
  return raw.trim().toUpperCase()
}

export function validateCategoryCode(raw: string): string | null {
  const value = raw.trim()
  if (!value) {
    return 'Укажите код категории.'
  }
  if (value.length > MAX_CATEGORY_CODE_LENGTH) {
    return 'Код категории не должен превышать 32 символа.'
  }
  if (!CATEGORY_CODE_PATTERN.test(value)) {
    return CATEGORY_CODE_ERROR
  }
  return null
}

export function validateCategoryName(raw: string): string | null {
  const value = raw.trim()
  if (!value) {
    return CATEGORY_NAME_ERROR
  }
  if (value.length > MAX_CATEGORY_NAME_LENGTH) {
    return CATEGORY_NAME_LENGTH_ERROR
  }
  return null
}

export function parseMinPoints(raw: string): number | null {
  const value = parseNumber(raw)
  if (
    value === null ||
    !Number.isInteger(value) ||
    value < 0 ||
    value > MAX_MIN_POINTS
  ) {
    return null
  }
  return value
}

export function validateMinPoints(raw: string): string | null {
  return parseMinPoints(raw) === null
    ? MIN_POINTS_ERROR
    : null
}

export function validateTitle(raw: string): string | null {
  const value = raw.trim()
  if (!value) {
    return TITLE_ERROR
  }
  if (value.length > MAX_TITLE_LENGTH) {
    return TITLE_LENGTH_ERROR
  }
  return null
}

export function validateColor(raw: string): string | null {
  const value = raw.trim()
  if (!value) {
    return COLOR_ERROR
  }
  if (value.length > MAX_COLOR_LENGTH || !COLOR_PATTERN.test(value)) {
    return COLOR_ERROR
  }
  return null
}

export function getAvailableMetrics(
  fields: readonly Pick<SportField, 'metric'>[],
): RatingMetric[] {
  const used = new Set(fields.map((field) => field.metric))
  return RATING_METRIC_ORDER.filter((metric) => !used.has(metric))
}

export function formatCoefficient(value: number): string {
  return String(value)
}
