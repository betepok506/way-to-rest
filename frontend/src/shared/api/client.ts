import {
  isTokenPair,
  tokenStorage,
  type TokenPair,
} from '../auth/tokenStorage'
import { clientLogger } from '../logging/clientLogger'

export const AUTH_EXPIRED_EVENT = 'waytorest:auth-expired'

export type ApiMethod = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'

export interface ApiRequestOptions {
  method?: ApiMethod
  body?: unknown
  auth?: boolean
  retryOnUnauthorized?: boolean
  signal?: AbortSignal
}

export interface ApiErrorInit {
  status: number
  code: string
  message: string
  details?: Record<string, unknown> | null
  traceId?: string | null
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown> | null
  readonly traceId: string | null

  constructor(init: ApiErrorInit) {
    super(init.message)
    this.name = 'ApiError'
    this.status = init.status
    this.code = init.code
    this.details = init.details ?? null
    this.traceId = init.traceId ?? null
  }
}

const RAW_API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''
const API_BASE_URL = RAW_API_BASE_URL.replace(/\/+$/, '')

let refreshInFlight: Promise<TokenPair> | null = null

function apiUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function notifyAuthExpired(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
  }
}

function createRequestId(): string | undefined {
  if (typeof crypto === 'undefined' || typeof crypto.randomUUID !== 'function') {
    return undefined
  }
  return crypto.randomUUID()
}

async function readApiError(response: Response): Promise<ApiError> {
  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }

  if (isRecord(payload)) {
    const code = typeof payload.error_code === 'string' ? payload.error_code : 'HTTP_ERROR'
    const message =
      typeof payload.message === 'string' && payload.message
        ? payload.message
        : 'Не удалось выполнить запрос.'
    const details = isRecord(payload.details) ? payload.details : null
    const traceId = typeof payload.trace_id === 'string' ? payload.trace_id : null
    return new ApiError({ status: response.status, code, message, details, traceId })
  }

  const message =
    response.status >= 500
      ? 'Сервер временно недоступен. Попробуйте позже.'
      : 'Не удалось выполнить запрос.'
  return new ApiError({
    status: response.status,
    code: response.status >= 500 ? 'INTERNAL_ERROR' : 'HTTP_ERROR',
    message,
  })
}

function isFormDataBody(body: unknown): body is FormData {
  return typeof FormData !== 'undefined' && body instanceof FormData
}

function buildHeaders(
  includeAuth: boolean,
  hasBody: boolean,
  isFormData: boolean,
): Headers {
  const headers = new Headers()
  headers.set('Accept', 'application/json')
  if (hasBody && !isFormData) {
    headers.set('Content-Type', 'application/json')
  }
  if (includeAuth) {
    const accessToken = tokenStorage.get()?.access_token
    if (accessToken) {
      headers.set('Authorization', `Bearer ${accessToken}`)
    }
  }
  const requestId = createRequestId()
  if (requestId) {
    headers.set('X-Request-ID', requestId)
  }
  return headers
}

async function sendRequest(
  path: string,
  options: ApiRequestOptions,
  includeAuth: boolean,
): Promise<Response> {
  const hasBody = options.body !== undefined
  const isFormData = isFormDataBody(options.body)
  let body: BodyInit | undefined
  if (options.body !== undefined) {
    body = isFormDataBody(options.body)
      ? options.body
      : JSON.stringify(options.body)
  }
  try {
    return await fetch(apiUrl(path), {
      method: options.method ?? 'GET',
      headers: buildHeaders(includeAuth, hasBody, isFormData),
      body,
      cache: 'no-store',
      signal: options.signal,
    })
  } catch (error) {
    if (options.signal?.aborted) {
      throw error
    }
    throw new ApiError({
      status: 0,
      code: 'NETWORK_ERROR',
      message: 'Не удалось подключиться к серверу. Проверьте соединение.',
    })
  }
}

async function performRefresh(): Promise<TokenPair> {
  const currentTokens = tokenStorage.get()
  if (!currentTokens?.refresh_token) {
    throw new ApiError({
      status: 401,
      code: 'NOT_AUTHENTICATED',
      message: 'Требуется повторный вход.',
    })
  }

  let response: Response
  clientLogger.info('auth.session.refresh_started')
  try {
    response = await fetch(apiUrl('/api/v2/token/refresh'), {
      method: 'POST',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ refresh_token: currentTokens.refresh_token }),
      cache: 'no-store',
    })
  } catch {
    clientLogger.warn('auth.session.refresh_failed', {
      code: 'NETWORK_ERROR',
    })
    throw new ApiError({
      status: 0,
      code: 'NETWORK_ERROR',
      message: 'Не удалось подключиться к серверу. Проверьте соединение.',
    })
  }

  if (!response.ok) {
    const error = await readApiError(response)
    clientLogger.warn('auth.session.refresh_failed', {
      status: error.status,
      code: error.code,
    })
    tokenStorage.clear()
    notifyAuthExpired()
    throw error
  }

  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    payload = null
  }
  if (!isTokenPair(payload)) {
    clientLogger.warn('auth.session.refresh_failed', {
      code: 'INVALID_RESPONSE',
    })
    tokenStorage.clear()
    notifyAuthExpired()
    throw new ApiError({
      status: 502,
      code: 'INVALID_RESPONSE',
      message: 'Сервер вернул некорректные данные сессии.',
    })
  }
  tokenStorage.set(payload)
  clientLogger.info('auth.session.refresh_completed')
  return payload
}

export function refreshSession(): Promise<TokenPair> {
  if (refreshInFlight === null) {
    refreshInFlight = performRefresh().finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const includeAuth = options.auth !== false
  const retryOnUnauthorized = options.retryOnUnauthorized !== false

  let response = await sendRequest(path, options, includeAuth)

  if (
    response.status === 401 &&
    includeAuth &&
    retryOnUnauthorized &&
    tokenStorage.get()?.refresh_token
  ) {
    try {
      await refreshSession()
    } catch (error) {
      if (error instanceof ApiError && error.code === 'NETWORK_ERROR') {
        throw error
      }
      throw await readApiError(response)
    }
    response = await sendRequest(path, options, includeAuth)
    if (response.status === 401) {
      tokenStorage.clear()
      notifyAuthExpired()
    }
  }

  if (!response.ok) {
    throw await readApiError(response)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}
