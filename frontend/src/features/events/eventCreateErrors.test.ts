import { describe, expect, it } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { mapEventCreateError } from './eventCreateErrors'

describe('mapEventCreateError', () => {
  it('раскладывает ошибки валидации по полям формы', () => {
    const result = mapEventCreateError(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Ошибка валидации данных',
        details: {
          errors: [
            { loc: ['body', 'name'], msg: 'String should have at most 150 characters' },
            { loc: ['body', 'starts_at'], msg: 'Invalid datetime' },
          ],
        },
      }),
    )
    expect(result.fieldErrors.name).toBe('Проверьте название события.')
    expect(result.fieldErrors.startsDate).toBe(
      'Проверьте дату и время начала.',
    )
    expect(result.message).toBeUndefined()
  })

  it('маппит вид спорта и часовой пояс', () => {
    expect(
      mapEventCreateError(
        new ApiError({
          status: 404,
          code: 'SPORT_TYPE_NOT_FOUND',
          message: 'not found',
        }),
      ).fieldErrors.sportTypeId,
    ).toContain('недоступен')
    expect(
      mapEventCreateError(
        new ApiError({
          status: 422,
          code: 'INVALID_TIME_ZONE',
          message: 'invalid zone',
        }),
      ).message,
    ).toContain('часовой пояс в профиле')
    const validation = mapEventCreateError(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'invalid zone',
        details: {
          errors: [{ loc: ['body', 'time_zone'], msg: 'invalid' }],
        },
      }),
    )
    expect(validation.fieldErrors.timeZone).toBeUndefined()
    expect(validation.message).toContain('часовой пояс в профиле')
  })

  it('возвращает безопасные сообщения для сети, лимита и 500', () => {
    expect(
      mapEventCreateError(
        new ApiError({
          status: 0,
          code: 'NETWORK_ERROR',
          message: 'fetch failed',
        }),
      ).message,
    ).toBe('Не удалось подключиться к серверу. Проверьте соединение.')
    expect(
      mapEventCreateError(
        new ApiError({
          status: 429,
          code: 'RATE_LIMIT_EXCEEDED',
          message: 'too many',
        }),
      ).message,
    ).toContain('Слишком много запросов')
    expect(
      mapEventCreateError(
        new ApiError({
          status: 500,
          code: 'INTERNAL_ERROR',
          message: 'SQL SELECT * FROM events',
        }),
      ).message,
    ).toBe('Сервер временно недоступен. Попробуйте позже.')
  })

  it('не показывает неизвестный технический код и сообщение', () => {
    const result = mapEventCreateError(
      new ApiError({
        status: 409,
        code: 'TRACEBACK_SECRET',
        message: 'SQL SELECT * FROM events',
      }),
    )
    expect(result.message).toBe(
      'Не удалось создать событие. Попробуйте ещё раз.',
    )
    expect(result.fieldErrors).toEqual({})
  })

  it('имеет нейтральный fallback для не-API ошибки', () => {
    expect(mapEventCreateError(new Error('boom')).message).toBe(
      'Не удалось создать событие. Попробуйте ещё раз.',
    )
  })
})
