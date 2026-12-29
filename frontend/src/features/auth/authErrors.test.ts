import { describe, expect, it } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { mapLoginError, mapRegisterError } from './authErrors'

describe('mapLoginError', () => {
  it('переводит неверные credentials', () => {
    const result = mapLoginError(
      new ApiError({
        status: 401,
        code: 'INVALID_CREDENTIALS',
        message: 'Invalid credentials',
      }),
    )
    expect(result.fieldErrors).toEqual({})
    expect(result.message).toContain('Неверный')
  })

  it('показывает сетевую ошибку', () => {
    const result = mapLoginError(
      new ApiError({
        status: 0,
        code: 'NETWORK_ERROR',
        message: 'network',
      }),
    )
    expect(result.message).toContain('соединение')
  })

  it('показывает понятное сообщение для 429', () => {
    const result = mapLoginError(
      new ApiError({
        status: 429,
        code: 'RATE_LIMIT_EXCEEDED',
        message: 'rate limited',
      }),
    )
    expect(result.message).toContain('Слишком много попыток')
  })

  it('не показывает служебное сообщение неизвестной ошибки', () => {
    const result = mapLoginError(
      new ApiError({
        status: 400,
        code: 'UNKNOWN_ERROR',
        message: 'internal-service-detail',
      }),
    )
    expect(result.message).not.toContain('internal-service-detail')
  })
})

describe('mapRegisterError', () => {
  it('привязывает занятый username к полю', () => {
    const result = mapRegisterError(
      new ApiError({
        status: 409,
        code: 'USERNAME_TAKEN',
        message: 'username is taken',
        details: { field: 'username' },
      }),
    )
    expect(result.fieldErrors.username).toContain('занято')
    expect(result.message).toBeUndefined()
  })

  it('разбирает VALIDATION_ERROR по loc', () => {
    const result = mapRegisterError(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'validation failed',
        details: {
          errors: [{ loc: ['body', 'email'], msg: 'invalid email' }],
        },
      }),
    )
    expect(result.fieldErrors.email).toBeDefined()
    expect(result.message).toBeUndefined()
  })

  it('показывает понятное требование к паролю без технических деталей', () => {
    const result = mapRegisterError(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'validation failed',
        details: {
          errors: [{ loc: ['body', 'password'], msg: 'password is invalid' }],
        },
      }),
    )
    expect(result.fieldErrors.password).toContain('8')
    expect(result.fieldErrors.password).not.toContain('72')
  })
})
