import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { ApiError, AUTH_EXPIRED_EVENT } from '../../shared/api/client'
import { tokenStorage } from '../../shared/auth/tokenStorage'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import { AuthContext, type AuthContextValue, type AuthStatus } from './auth-context'
import { authApi } from './authApi'
import type {
  LoginInput,
  RegisterInput,
  UpdateProfileInput,
  User,
  UserProfile,
} from './types'

interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [status, setStatus] = useState<AuthStatus>(() =>
    tokenStorage.get() ? 'loading' : 'unauthenticated',
  )
  const [user, setUser] = useState<User | null>(null)
  const [profile, setProfile] = useState<UserProfile | null>(null)

  useEffect(() => {
    let cancelled = false

    const handleExpired = () => {
      if (!cancelled) {
        clientLogger.warn('auth.session.expired')
        setUser(null)
        setProfile(null)
        setStatus('unauthenticated')
      }
    }

    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpired)

    if (tokenStorage.get()) {
      clientLogger.info('auth.session.restore_started')
      void authApi
        .me()
        .then((current) => {
          if (!cancelled) {
            clientLogger.info('auth.session.restore_completed')
            setUser(current.user)
            setProfile(current.profile)
            setStatus('authenticated')
          }
        })
        .catch((error: unknown) => {
          logClientError('auth.session.restore_failed', error)
          if (!cancelled) {
            tokenStorage.clear()
            setUser(null)
            setProfile(null)
            setStatus('unauthenticated')
          }
        })
    }

    return () => {
      cancelled = true
      window.removeEventListener(AUTH_EXPIRED_EVENT, handleExpired)
    }
  }, [])

  const login = useCallback(async (input: LoginInput) => {
    clientLogger.info('auth.login_started')
    try {
      const tokens = await authApi.login(input)
      tokenStorage.set(tokens)
      const current = await authApi.me()
      setUser(current.user)
      setProfile(current.profile)
      setStatus('authenticated')
      clientLogger.info('auth.login_completed')
    } catch (error) {
      tokenStorage.clear()
      setUser(null)
      setProfile(null)
      setStatus('unauthenticated')
      logClientError('auth.login_failed', error)
      throw error
    }
  }, [])

  const register = useCallback(
    async (input: RegisterInput) => {
      clientLogger.info('auth.register_started')
      try {
        await authApi.register(input)
        clientLogger.info('auth.register_completed')
      } catch (error) {
        logClientError('auth.register_failed', error)
        throw error
      }
      try {
        await login({ login: input.username, password: input.password })
      } catch {
        const error = new ApiError({
          status: 0,
          code: 'AUTO_LOGIN_FAILED',
          message:
            'Аккаунт создан, но автоматический вход не удался. Попробуйте войти вручную.',
        })
        logClientError('auth.register_failed', error)
        throw error
      }
    },
    [login],
  )

  const logout = useCallback(async () => {
    clientLogger.info('auth.logout_started')
    try {
      if (tokenStorage.get()) {
        await authApi.logout()
      }
    } catch (error) {
      logClientError('auth.logout_failed', error)
      // Локальный выход важнее результата отзыва refresh-токенов.
    } finally {
      tokenStorage.clear()
      setUser(null)
      setProfile(null)
      setStatus('unauthenticated')
      clientLogger.info('auth.logout_completed')
    }
  }, [])

  const updateProfile = useCallback(async (input: UpdateProfileInput) => {
    clientLogger.info('profile.update_started')
    try {
      const updated = await authApi.updateProfile(input)
      setProfile(updated)
      clientLogger.info('profile.update_completed')
    } catch (error) {
      logClientError('profile.update_failed', error)
      throw error
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, profile, login, register, updateProfile, logout }),
    [status, user, profile, login, register, updateProfile, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
