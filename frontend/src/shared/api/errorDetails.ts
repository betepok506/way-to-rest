import type { ApiError } from './client'

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function fieldFromLoc<Field extends string>(
  loc: unknown,
  resolve: (part: string) => Field | null,
): Field | null {
  if (!Array.isArray(loc)) {
    return null
  }
  for (const part of [...loc].reverse()) {
    if (typeof part === 'string') {
      const field = resolve(part)
      if (field) {
        return field
      }
    }
  }
  return null
}

export function fallbackErrorMessage(
  error: ApiError,
  fallback: string,
): string {
  return error.status >= 500 || error.status === 0
    ? 'Сервер временно недоступен. Попробуйте позже.'
    : fallback
}
