import { act, render, screen, waitFor } from '@testing-library/react'
import { useEffect } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, AUTH_EXPIRED_EVENT } from '../../shared/api/client'
import { tokenStorage, type TokenPair } from '../../shared/auth/tokenStorage'
import { makeProfile, makeUser } from '../../test/authFixtures'
import { AuthProvider } from './AuthProvider'
import { useAuth, type AuthContextValue } from './auth-context'
import { authApi } from './authApi'
import type { CurrentUserResponse } from './types'

vi.mock('./authApi', () => ({
  authApi: {
    register: vi.fn(),
    login: vi.fn(),
    me: vi.fn(),
    logout: vi.fn(),
    updateProfile: vi.fn(),
  },
}))

const mockedApi = vi.mocked(authApi)

const STORAGE_KEY = 'waytorest.auth.tokens'

const tokens: TokenPair = {
  access_token: 'access-1',
  refresh_token: 'refresh-1',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

const current: CurrentUserResponse = {
  user: makeUser(),
  profile: makeProfile(),
  is_admin: false,
}

interface ProviderState {
  value: AuthContextValue | null
}

function Probe({
  capture,
}: {
  capture: (value: AuthContextValue) => void
}) {
  const value = useAuth()
  useEffect(() => {
    capture(value)
  }, [capture, value])
  return (
    <div>
      <span data-testid="status">{value.status}</span>
      <span data-testid="is-admin">{String(value.isAdmin)}</span>
      {value.user ? (
        <span data-testid="username">{value.user.username}</span>
      ) : null}
      {value.profile ? (
        <span data-testid="city">{value.profile.city ?? ''}</span>
      ) : null}
    </div>
  )
}

function renderProvider(): ProviderState {
  const state: ProviderState = { value: null }
  const capture = (value: AuthContextValue) => {
    state.value = value
  }
  render(
    <AuthProvider>
      <Probe capture={capture} />
    </AuthProvider>,
  )
  return state
}

function getAuth(state: ProviderState): AuthContextValue {
  if (state.value === null) {
    throw new Error('AuthProvider не смонтирован')
  }
  return state.value
}

describe('AuthProvider', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    tokenStorage.clear()
    window.sessionStorage.clear()
  })

  it('успешный вход сохраняет токены, вызывает /user/me и переводит сессию в authenticated', async () => {
    mockedApi.login.mockResolvedValue(tokens)
    mockedApi.me.mockResolvedValue(current)
    const state = renderProvider()

    expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated')
    expect(mockedApi.me).not.toHaveBeenCalled()

    await act(async () => {
      await getAuth(state).login({ login: 'runner_ivan', password: 'Secret123' })
    })

    expect(mockedApi.login).toHaveBeenCalledWith({
      login: 'runner_ivan',
      password: 'Secret123',
    })
    expect(mockedApi.me).toHaveBeenCalledTimes(1)
    expect(tokenStorage.get()).toEqual(tokens)
    expect(window.sessionStorage.getItem(STORAGE_KEY)).not.toBeNull()
    expect(screen.getByTestId('status')).toHaveTextContent('authenticated')
    expect(screen.getByTestId('username')).toHaveTextContent('runner_ivan')
    expect(screen.getByTestId('city')).toHaveTextContent('Москва')
    expect(screen.getByTestId('is-admin')).toHaveTextContent('false')
  })

  it('передаёт is_admin из /user/me в контекст', async () => {
    mockedApi.me.mockResolvedValue({ ...current, is_admin: true })
    tokenStorage.set(tokens)
    const state = renderProvider()

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('authenticated'),
    )
    expect(screen.getByTestId('is-admin')).toHaveTextContent('true')
    expect(getAuth(state).isAdmin).toBe(true)
  })

  it('ошибка входа очищает локальную сессию и переводит в unauthenticated', async () => {
    mockedApi.me.mockResolvedValue(current)
    tokenStorage.set(tokens)
    const state = renderProvider()
    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('authenticated'),
    )

    mockedApi.login.mockRejectedValue(
      new ApiError({
        status: 401,
        code: 'INVALID_CREDENTIALS',
        message: 'Неверный логин или пароль',
      }),
    )

    await act(async () => {
      await expect(
        getAuth(state).login({ login: 'runner_ivan', password: 'wrong' }),
      ).rejects.toMatchObject({ code: 'INVALID_CREDENTIALS' })
    })

    expect(tokenStorage.get()).toBeNull()
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toBeNull()
    expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated')
    expect(screen.queryByTestId('username')).not.toBeInTheDocument()
  })

  it('восстанавливает сессию по токенам, показывая loading до ответа /user/me', async () => {
    let resolveMe: (value: CurrentUserResponse) => void = () => undefined
    mockedApi.me.mockReturnValue(
      new Promise<CurrentUserResponse>((resolve) => {
        resolveMe = resolve
      }),
    )
    tokenStorage.set(tokens)
    const state = renderProvider()

    expect(screen.getByTestId('status')).toHaveTextContent('loading')
    expect(screen.queryByTestId('username')).not.toBeInTheDocument()
    expect(mockedApi.me).toHaveBeenCalledTimes(1)

    await act(async () => {
      resolveMe(current)
    })

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('authenticated'),
    )
    expect(tokenStorage.get()).toEqual(tokens)
    expect(screen.getByTestId('username')).toHaveTextContent('runner_ivan')
    expect(getAuth(state).profile?.city).toBe('Москва')
  })

  it('при ошибке восстановления очищает токены и переходит в unauthenticated', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    mockedApi.me.mockRejectedValue(
      new ApiError({
        status: 401,
        code: 'TOKEN_EXPIRED',
        message: 'raw server detail',
      }),
    )
    tokenStorage.set(tokens)
    renderProvider()

    expect(screen.getByTestId('status')).toHaveTextContent('loading')
    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'),
    )

    expect(tokenStorage.get()).toBeNull()
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toBeNull()
    expect(screen.queryByTestId('username')).not.toBeInTheDocument()
    const logs = warn.mock.calls.flat().join(' ')
    expect(logs).toContain('auth.session.restore_failed')
    expect(logs).not.toContain('raw server detail')
  })

  it('без токенов не вызывает /user/me', () => {
    renderProvider()

    expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated')
    expect(mockedApi.me).not.toHaveBeenCalled()
  })

  it('реагирует на событие истечения сессии', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    mockedApi.me.mockResolvedValue(current)
    tokenStorage.set(tokens)
    renderProvider()
    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('authenticated'),
    )

    act(() => {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
    })

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'),
    )
    expect(screen.queryByTestId('username')).not.toBeInTheDocument()
    expect(warn.mock.calls.flat().join(' ')).toContain('auth.session.expired')
  })

  it('выход вызывает /auth/logout и очищает сессию', async () => {
    mockedApi.me.mockResolvedValue(current)
    mockedApi.logout.mockResolvedValue({ message: 'ok' })
    tokenStorage.set(tokens)
    const state = renderProvider()
    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('authenticated'),
    )

    await act(async () => {
      await getAuth(state).logout()
    })

    expect(mockedApi.logout).toHaveBeenCalledTimes(1)
    expect(tokenStorage.get()).toBeNull()
    expect(window.sessionStorage.getItem(STORAGE_KEY)).toBeNull()
    expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated')
    expect(screen.queryByTestId('username')).not.toBeInTheDocument()
  })

  it('ошибка сети при выходе всё равно очищает локальную сессию', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    mockedApi.me.mockResolvedValue(current)
    mockedApi.logout.mockRejectedValue(
      new ApiError({
        status: 0,
        code: 'NETWORK_ERROR',
        message: 'Не удалось подключиться',
      }),
    )
    tokenStorage.set(tokens)
    const state = renderProvider()
    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('authenticated'),
    )

    await act(async () => {
      await getAuth(state).logout()
    })

    expect(mockedApi.logout).toHaveBeenCalledTimes(1)
    expect(tokenStorage.get()).toBeNull()
    expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated')
    expect(warn.mock.calls.flat().join(' ')).toContain('auth.logout_failed')
  })

  it('без токенов не вызывает /auth/logout, но оставляет unauthenticated', async () => {
    const state = renderProvider()

    await act(async () => {
      await getAuth(state).logout()
    })

    expect(mockedApi.logout).not.toHaveBeenCalled()
    expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated')
  })

  it('регистрация автоматически выполняет вход', async () => {
    mockedApi.register.mockResolvedValue(makeUser())
    mockedApi.login.mockResolvedValue(tokens)
    mockedApi.me.mockResolvedValue(current)
    const state = renderProvider()

    await act(async () => {
      await getAuth(state).register({
        username: 'runner_ivan',
        email: 'ivan@example.com',
        password: 'Secret123',
      })
    })

    expect(mockedApi.register).toHaveBeenCalledWith({
      username: 'runner_ivan',
      email: 'ivan@example.com',
      password: 'Secret123',
    })
    expect(mockedApi.login).toHaveBeenCalledWith({
      login: 'runner_ivan',
      password: 'Secret123',
    })
    expect(tokenStorage.get()).toEqual(tokens)
    expect(screen.getByTestId('status')).toHaveTextContent('authenticated')
  })

  it('ошибка автологина после регистрации сообщает AUTO_LOGIN_FAILED', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    mockedApi.register.mockResolvedValue(makeUser())
    mockedApi.login.mockRejectedValue(
      new ApiError({
        status: 401,
        code: 'INVALID_CREDENTIALS',
        message: 'raw server detail',
      }),
    )
    const state = renderProvider()

    await act(async () => {
      await expect(
        getAuth(state).register({
          username: 'runner_ivan',
          email: 'ivan@example.com',
          password: 'Secret123',
        }),
      ).rejects.toMatchObject({
        code: 'AUTO_LOGIN_FAILED',
        message: expect.stringContaining('Аккаунт создан'),
      })
    })

    expect(tokenStorage.get()).toBeNull()
    expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated')
    expect(warn.mock.calls.flat().join(' ')).not.toContain('raw server detail')
  })

  it('обновляет профиль в общем контексте после сохранения', async () => {
    mockedApi.me.mockResolvedValue(current)
    mockedApi.updateProfile.mockResolvedValue({
      ...current.profile,
      city: 'Казань',
    })
    tokenStorage.set(tokens)
    const state = renderProvider()
    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent('authenticated'),
    )

    await act(async () => {
      await getAuth(state).updateProfile({ city: 'Казань' })
    })

    expect(mockedApi.updateProfile).toHaveBeenCalledWith({ city: 'Казань' })
    expect(screen.getByTestId('city')).toHaveTextContent('Казань')
  })
})
