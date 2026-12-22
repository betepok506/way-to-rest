import { describe, expect, it } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { mapProfileError } from './profileErrors'

describe('mapProfileError', () => {
  it('привязывает неверный часовой пояс к полю', () => {
    const result = mapProfileError(
      new ApiError({
        status: 422,
        code: 'INVALID_TIME_ZONE',
        message: 'invalid timezone',
      }),
    )
    expect(result.fieldErrors.timeZone).toBeDefined()
  })

  it('разбирает VALIDATION_ERROR для поля time_zone', () => {
    const result = mapProfileError(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'validation failed',
        details: {
          errors: [{ loc: ['body', 'time_zone'], msg: 'bad timezone' }],
        },
      }),
    )
    expect(result.fieldErrors.timeZone).toBeDefined()
  })

  it('показывает сетевую ошибку', () => {
    const result = mapProfileError(
      new ApiError({
        status: 0,
        code: 'NETWORK_ERROR',
        message: 'network',
      }),
    )
    expect(result.message).toContain('соединение')
  })

  it('не показывает служебное сообщение неизвестной ошибки', () => {
    const result = mapProfileError(
      new ApiError({
        status: 400,
        code: 'UNKNOWN_ERROR',
        message: 'internal-service-detail',
      }),
    )
    expect(result.message).not.toContain('internal-service-detail')
  })
})
