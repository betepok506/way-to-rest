type LogLevel = 'info' | 'warn' | 'error'
type LogDetails = Record<string, string | number | boolean | null | undefined>

function emit(level: LogLevel, event: string, details?: LogDetails): void {
  const suffix = details ? ` ${JSON.stringify(details)}` : ''
  const line = `[waytorest] ${event}${suffix}`
  if (level === 'error') {
    console.error(line)
    return
  }
  if (level === 'warn') {
    console.warn(line)
    return
  }
  console.info(line)
}

export const clientLogger = {
  info(event: string, details?: LogDetails): void {
    emit('info', event, details)
  },
  warn(event: string, details?: LogDetails): void {
    emit('warn', event, details)
  },
  error(event: string, details?: LogDetails): void {
    emit('error', event, details)
  },
}
