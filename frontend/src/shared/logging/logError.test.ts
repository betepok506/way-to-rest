import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/client'
import { logClientError } from './logError'

describe('logClientError', () => {
  it('логирует только код и статус, без текста ошибки', () => {
    const spy = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const error = new ApiError({
      status: 401,
      code: 'INVALID_CREDENTIALS',
      message: 'secret-detail',
    })

    logClientError('auth.test_failed', error)

    expect(spy).toHaveBeenCalledWith(
      '[waytorest] auth.test_failed {"status":401,"code":"INVALID_CREDENTIALS"}',
    )
    expect(String(spy.mock.calls[0]?.[0])).not.toContain('secret-detail')
    spy.mockRestore()
  })

  it('не логирует неизвестное исключение целиком', () => {
    const spy = vi.spyOn(console, 'warn').mockImplementation(() => {})

    logClientError('auth.test_failed', new Error('secret-detail'))

    expect(spy).toHaveBeenCalledWith(
      '[waytorest] auth.test_failed {"code":"UNKNOWN_ERROR"}',
    )
    expect(String(spy.mock.calls[0]?.[0])).not.toContain('secret-detail')
    spy.mockRestore()
  })
})
