/**
 * Хранилище токенов текущей вкладки.
 *
 * sessionStorage выбран как компромисс: сессия переживает перезагрузку
 * страницы, но не открывается в новой вкладке и очищается при закрытии.
 * Для production с повышенными требованиями к XSS токены стоит перенести
 * в httpOnly-cookie (BFF/SSR); это описано в README проекта.
 */

export interface TokenPair {
  access_token: string
  refresh_token: string
  token_type: string
  access_expires_at: string
  refresh_expires_at: string
}

const STORAGE_KEY = 'waytorest.auth.tokens'

let cachedTokens: TokenPair | null | undefined

export function isTokenPair(value: unknown): value is TokenPair {
  if (typeof value !== 'object' || value === null) {
    return false
  }
  const record = value as Record<string, unknown>
  return (
    typeof record.access_token === 'string' &&
    typeof record.refresh_token === 'string' &&
    typeof record.token_type === 'string' &&
    typeof record.access_expires_at === 'string' &&
    typeof record.refresh_expires_at === 'string'
  )
}

function readTokens(): TokenPair | null {
  if (typeof window === 'undefined') {
    return null
  }
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY)
    if (!raw) {
      return null
    }
    const parsed: unknown = JSON.parse(raw)
    return isTokenPair(parsed) ? parsed : null
  } catch {
    return null
  }
}

export const tokenStorage = {
  get(): TokenPair | null {
    if (cachedTokens === undefined) {
      cachedTokens = readTokens()
    }
    return cachedTokens
  },

  set(tokens: TokenPair): void {
    cachedTokens = tokens
    if (typeof window === 'undefined') {
      return
    }
    try {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(tokens))
    } catch {
      // Приватный режим или переполнение storage: токены остаются в памяти.
    }
  },

  clear(): void {
    cachedTokens = null
    if (typeof window === 'undefined') {
      return
    }
    try {
      window.sessionStorage.removeItem(STORAGE_KEY)
    } catch {
      // Сессия уже очищена в памяти.
    }
  },
}
