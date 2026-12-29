import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { TokenPair } from './tokenStorage'

const STORAGE_KEY = 'waytorest.auth.tokens'

const tokens: TokenPair = {
  access_token: 'access-token-1',
  refresh_token: 'refresh-token-1',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

async function loadTokenStorage() {
  vi.resetModules()
  const module = await import('./tokenStorage')
  return module.tokenStorage
}

describe('tokenStorage', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.localStorage.clear()
  })

  it('сохраняет пару токенов в sessionStorage под ключом waytorest.auth.tokens', async () => {
    const storage = await loadTokenStorage()

    storage.set(tokens)

    const raw = window.sessionStorage.getItem(STORAGE_KEY)
    expect(raw).not.toBeNull()
    expect(JSON.parse(raw as string)).toEqual(tokens)
    expect(storage.get()).toEqual(tokens)
  })

  it('читает токены из sessionStorage после перезагрузки вкладки', async () => {
    const first = await loadTokenStorage()
    first.set(tokens)

    const second = await loadTokenStorage()

    expect(second.get()).toEqual(tokens)
  })

  it('очищает токены из памяти и sessionStorage', async () => {
    const storage = await loadTokenStorage()
    storage.set(tokens)

    storage.clear()

    expect(storage.get()).toBeNull()
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toBeNull()

    const reloaded = await loadTokenStorage()
    expect(reloaded.get()).toBeNull()
  })

  it('возвращает null для повреждённого или неполного JSON', async () => {
    window.sessionStorage.setItem(STORAGE_KEY, '{broken')
    const first = await loadTokenStorage()
    expect(first.get()).toBeNull()

    window.sessionStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ access_token: 'only-access' }),
    )
    const second = await loadTokenStorage()
    expect(second.get()).toBeNull()
  })

  it('не использует localStorage, URL и логи', async () => {
    const info = vi.spyOn(console, 'info').mockImplementation(() => undefined)
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const error = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const getItem = vi.spyOn(Storage.prototype, 'getItem')
    const removeItem = vi.spyOn(Storage.prototype, 'removeItem')
    const storage = await loadTokenStorage()

    storage.set(tokens)
    storage.get()
    storage.clear()

    expect(setItem.mock.contexts).not.toContain(window.localStorage)
    expect(getItem.mock.contexts).not.toContain(window.localStorage)
    expect(removeItem.mock.contexts).not.toContain(window.localStorage)
    expect(window.localStorage.length).toBe(0)
    expect(window.location.href).not.toContain(tokens.access_token)
    expect(window.location.href).not.toContain(tokens.refresh_token)

    const logs = [
      ...info.mock.calls,
      ...warn.mock.calls,
      ...error.mock.calls,
    ]
      .flat()
      .join(' ')
    expect(logs).not.toContain(tokens.access_token)
    expect(logs).not.toContain(tokens.refresh_token)
  })

  it('не выбрасывает ошибку, если storage недоступен', async () => {
    const storage = await loadTokenStorage()
    const setItem = vi
      .spyOn(window.sessionStorage, 'setItem')
      .mockImplementation(() => {
        throw new Error('QuotaExceededError')
      })

    expect(() => storage.set(tokens)).not.toThrow()
    expect(storage.get()).toEqual(tokens)

    setItem.mockRestore()
  })
})
