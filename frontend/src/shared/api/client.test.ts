import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { tokenStorage, type TokenPair } from '../auth/tokenStorage'
import {
  AUTH_EXPIRED_EVENT,
  ApiError,
  apiRequest,
  refreshSession,
} from './client'

const originalTokens: TokenPair = {
  access_token: 'access-1',
  refresh_token: 'refresh-1',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

const refreshedTokens: TokenPair = {
  ...originalTokens,
  access_token: 'access-2',
  refresh_token: 'refresh-2',
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function header(init: RequestInit | undefined, name: string): string | null {
  return new Headers(init?.headers).get(name)
}

function isRefresh(url: string): boolean {
  return url.endsWith('/api/v2/token/refresh')
}

function mockFetch(
  handler: (
    url: string,
    init: RequestInit | undefined,
  ) => Response | Promise<Response>,
) {
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> =>
      handler(String(input), init),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function listenAuthExpired() {
  const listener = vi.fn()
  window.addEventListener(AUTH_EXPIRED_EVENT, listener)
  return {
    listener,
    dispose: () => window.removeEventListener(AUTH_EXPIRED_EVENT, listener),
  }
}

describe('apiRequest', () => {
  beforeEach(() => {
    tokenStorage.clear()
    tokenStorage.set(originalTokens)
  })

  afterEach(() => {
    tokenStorage.clear()
    vi.unstubAllGlobals()
  })

  it('добавляет Authorization: Bearer с access-токеном', async () => {
    const fetchMock = mockFetch((url, init) => {
      expect(url).toBe('/api/v2/user/me')
      expect(header(init, 'Authorization')).toBe('Bearer access-1')
      return jsonResponse({ user: { id: '1' } })
    })

    await expect(apiRequest('/api/v2/user/me')).resolves.toEqual({
      user: { id: '1' },
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('при 401 один раз обновляет пару и повторяет исходный запрос', async () => {
    const refreshBodies: unknown[] = []
    const requestBodies: unknown[] = []
    const fetchMock = mockFetch((url, init) => {
      if (isRefresh(url)) {
        refreshBodies.push(JSON.parse(String(init?.body)))
        expect(header(init, 'Authorization')).toBeNull()
        return jsonResponse(refreshedTokens)
      }
      requestBodies.push(init?.body ? JSON.parse(String(init.body)) : null)
      if (header(init, 'Authorization') === 'Bearer access-1') {
        return jsonResponse(
          { error_code: 'TOKEN_EXPIRED', message: 'access expired' },
          401,
        )
      }
      expect(header(init, 'Authorization')).toBe('Bearer access-2')
      return jsonResponse({ city: 'Казань' })
    })

    await expect(
      apiRequest('/api/v2/user/profile', {
        method: 'PATCH',
        body: { city: 'Казань' },
      }),
    ).resolves.toEqual({ city: 'Казань' })

    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(refreshBodies).toEqual([{ refresh_token: 'refresh-1' }])
    expect(requestBodies).toEqual([{ city: 'Казань' }, { city: 'Казань' }])
    expect(tokenStorage.get()).toEqual(refreshedTokens)
  })

  it('не передаёт refresh-токен в URL', async () => {
    const urls: string[] = []
    mockFetch((url, init) => {
      urls.push(url)
      if (isRefresh(url)) {
        return jsonResponse(refreshedTokens)
      }
      if (header(init, 'Authorization') === 'Bearer access-1') {
        return jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401)
      }
      return jsonResponse({})
    })

    await apiRequest('/api/v2/user/me')

    expect(urls.some((url) => url.includes('refresh_token'))).toBe(false)
    expect(urls).toContain('/api/v2/token/refresh')
  })

  it('объединяет параллельные refresh в один запрос', async () => {
    let refreshCalls = 0
    const fetchMock = mockFetch(async (url, init) => {
      if (isRefresh(url)) {
        refreshCalls += 1
        await new Promise((resolve) => setTimeout(resolve, 10))
        return jsonResponse(refreshedTokens)
      }
      if (header(init, 'Authorization') === 'Bearer access-1') {
        return jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401)
      }
      return jsonResponse({ path: url })
    })

    const results = await Promise.all([
      apiRequest('/api/v2/user/me'),
      apiRequest('/api/v2/events'),
      apiRequest('/api/v2/user/profile'),
    ])

    expect(results).toEqual([
      { path: '/api/v2/user/me' },
      { path: '/api/v2/events' },
      { path: '/api/v2/user/profile' },
    ])
    expect(refreshCalls).toBe(1)
    expect(fetchMock).toHaveBeenCalledTimes(7)
  })

  it('при отклонённом refresh очищает токены, публикует событие и не повторяет запрос', async () => {
    const expired = listenAuthExpired()
    const fetchMock = mockFetch((url) => {
      if (isRefresh(url)) {
        return jsonResponse(
          { error_code: 'TOKEN_INVALID', message: 'refresh rejected' },
          401,
        )
      }
      return jsonResponse(
        { error_code: 'TOKEN_EXPIRED', message: 'access expired' },
        401,
      )
    })

    try {
      await expect(apiRequest('/api/v2/user/me')).rejects.toBeInstanceOf(ApiError)
    } finally {
      expired.dispose()
    }

    expect(tokenStorage.get()).toBeNull()
    expect(window.sessionStorage.getItem('waytorest.auth.tokens')).toBeNull()
    expect(expired.listener).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock.mock.calls.filter(([input]) => isRefresh(String(input)))).toHaveLength(1)
  })

  it('при некорректном теле refresh очищает сессию и публикует событие', async () => {
    const expired = listenAuthExpired()
    const fetchMock = mockFetch((url) => {
      if (isRefresh(url)) {
        return jsonResponse({ access_token: 'only-access' })
      }
      return jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401)
    })

    try {
      await expect(apiRequest('/api/v2/user/me')).rejects.toBeInstanceOf(ApiError)
    } finally {
      expired.dispose()
    }

    expect(tokenStorage.get()).toBeNull()
    expect(expired.listener).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('сетевой сбой refresh возвращает NETWORK_ERROR без очистки токенов и цикла', async () => {
    const expired = listenAuthExpired()
    let refreshCalls = 0
    const fetchMock = mockFetch((url) => {
      if (isRefresh(url)) {
        refreshCalls += 1
        return Promise.reject(new TypeError('Failed to fetch'))
      }
      return jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401)
    })

    try {
      await expect(apiRequest('/api/v2/user/me')).rejects.toMatchObject({
        status: 0,
        code: 'NETWORK_ERROR',
      })
    } finally {
      expired.dispose()
    }

    expect(refreshCalls).toBe(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(tokenStorage.get()).toEqual(originalTokens)
    expect(expired.listener).not.toHaveBeenCalled()
  })

  it('не обновляет сессию повторно, если повторный запрос снова вернул 401', async () => {
    const expired = listenAuthExpired()
    let refreshCalls = 0
    const fetchMock = mockFetch((url) => {
      if (isRefresh(url)) {
        refreshCalls += 1
        return jsonResponse(refreshedTokens)
      }
      return jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401)
    })

    try {
      await expect(apiRequest('/api/v2/user/me')).rejects.toMatchObject({
        status: 401,
      })
    } finally {
      expired.dispose()
    }

    expect(refreshCalls).toBe(1)
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(tokenStorage.get()).toBeNull()
    expect(expired.listener).toHaveBeenCalledTimes(1)
  })

  it('не обновляет сессию без refresh-токена', async () => {
    tokenStorage.set({ ...originalTokens, refresh_token: '' })
    const fetchMock = mockFetch(() =>
      jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401),
    )

    await expect(apiRequest('/api/v2/user/me')).rejects.toMatchObject({
      status: 401,
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('не обновляет сессию при retryOnUnauthorized: false', async () => {
    const fetchMock = mockFetch(() =>
      jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401),
    )

    await expect(
      apiRequest('/api/v2/user/me', { retryOnUnauthorized: false }),
    ).rejects.toMatchObject({ status: 401 })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(tokenStorage.get()).toEqual(originalTokens)
  })

  it('не логирует токены при обновлении сессии', async () => {
    const info = vi.spyOn(console, 'info').mockImplementation(() => undefined)
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    mockFetch((url, init) => {
      if (isRefresh(url)) {
        return jsonResponse(refreshedTokens)
      }
      if (header(init, 'Authorization') === 'Bearer access-1') {
        return jsonResponse({ error_code: 'TOKEN_EXPIRED' }, 401)
      }
      return jsonResponse({ ok: true })
    })

    await apiRequest('/api/v2/user/me')

    const logs = [...info.mock.calls, ...warn.mock.calls].flat().join(' ')
    expect(logs).toContain('auth.session.refresh_started')
    expect(logs).toContain('auth.session.refresh_completed')
    expect(logs).not.toContain(originalTokens.access_token)
    expect(logs).not.toContain(originalTokens.refresh_token)
    expect(logs).not.toContain(refreshedTokens.access_token)
    expect(logs).not.toContain(refreshedTokens.refresh_token)
  })

  it('отправляет FormData без JSON Content-Type и без сериализации', async () => {
    const form = new FormData()
    form.append('title', 'Утренняя пробежка')
    form.append('file', new File(['gpx'], 'run.gpx', { type: 'application/gpx+xml' }))
    const fetchMock = mockFetch((url, init) => {
      expect(url).toBe('/api/v2/workouts/import')
      expect(header(init, 'Content-Type')).toBeNull()
      expect(header(init, 'Accept')).toBe('application/json')
      expect(init?.body).toBe(form)
      return jsonResponse({ already_imported: false })
    })

    await expect(
      apiRequest('/api/v2/workouts/import', { method: 'POST', body: form }),
    ).resolves.toEqual({ already_imported: false })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe('refreshSession', () => {
  beforeEach(() => {
    tokenStorage.clear()
    tokenStorage.set(originalTokens)
  })

  afterEach(() => {
    tokenStorage.clear()
    vi.unstubAllGlobals()
  })

  it('переиспользует один in-flight запрос для параллельных вызовов', async () => {
    let refreshCalls = 0
    mockFetch(async () => {
      refreshCalls += 1
      await new Promise((resolve) => setTimeout(resolve, 10))
      return jsonResponse(refreshedTokens)
    })

    const [first, second, third] = await Promise.all([
      refreshSession(),
      refreshSession(),
      refreshSession(),
    ])

    expect(first).toEqual(refreshedTokens)
    expect(second).toEqual(refreshedTokens)
    expect(third).toEqual(refreshedTokens)
    expect(refreshCalls).toBe(1)
  })
})
