import { ApiError } from '../api/client'
import { clientLogger } from './clientLogger'

export function logClientError(
  event: string,
  error: unknown,
  level: 'warn' | 'error' = 'warn',
): void {
  if (error instanceof ApiError) {
    clientLogger[level](event, {
      status: error.status,
      code: error.code,
    })
    return
  }
  clientLogger[level](event, { code: 'UNKNOWN_ERROR' })
}
