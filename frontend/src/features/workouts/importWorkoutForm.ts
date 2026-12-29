import { ApiError } from '../../shared/api/client'
import {
  fallbackErrorMessage,
  fieldFromLoc,
  isRecord,
} from '../../shared/api/errorDetails'
import type { ImportableWorkoutKind } from './types'

export const MAX_IMPORT_FILE_BYTES = 20 * 1024 * 1024
export const MAX_IMPORT_TITLE_LENGTH = 150
export const IMPORT_FILE_ACCEPT = '.gpx,.tcx,.fit'
export const IMPORT_FILE_EXTENSIONS: readonly string[] = ['gpx', 'tcx', 'fit']

export type ImportField = 'file' | 'title'

export interface ImportFormValues {
  file: File | null
  title: string
  kind: ImportableWorkoutKind | ''
}

export type ImportErrors = Partial<Record<ImportField, string>>

export interface MappedImportError {
  fieldErrors: ImportErrors
  message?: string
}

function fileExtension(name: string): string {
  const baseName = name.split(/[\\/]/).pop() ?? ''
  const dotIndex = baseName.lastIndexOf('.')
  return dotIndex === -1 ? '' : baseName.slice(dotIndex + 1).toLowerCase()
}

export function validateImportFile(file: File | null): string | undefined {
  if (!file) {
    return 'Выберите файл тренировки.'
  }
  if (file.size <= 0) {
    return 'Файл пустой. Выберите другой файл.'
  }
  if (!IMPORT_FILE_EXTENSIONS.includes(fileExtension(file.name))) {
    return 'Поддерживаются только файлы GPX, TCX и FIT.'
  }
  if (file.size > MAX_IMPORT_FILE_BYTES) {
    return 'Файл больше 20 МБ. Выберите файл меньшего размера.'
  }
  return undefined
}

export function validateImportTitle(title: string): string | undefined {
  if (title.trim().length > MAX_IMPORT_TITLE_LENGTH) {
    return 'Название должно быть не длиннее 150 символов.'
  }
  return undefined
}

export function validateImportForm(values: ImportFormValues): ImportErrors {
  const errors: ImportErrors = {}
  const fileError = validateImportFile(values.file)
  if (fileError) {
    errors.file = fileError
  }
  const titleError = validateImportTitle(values.title)
  if (titleError) {
    errors.title = titleError
  }
  return errors
}

const FIELD_MESSAGES: Record<ImportField, string> = {
  file: 'Проверьте выбранный файл.',
  title: 'Проверьте название тренировки.',
}

export function mapImportError(error: unknown): MappedImportError {
  if (!(error instanceof ApiError)) {
    return {
      fieldErrors: {},
      message: 'Не удалось импортировать тренировку. Попробуйте ещё раз.',
    }
  }

  if (error.code === 'WORKOUT_IMPORT_UNSUPPORTED_FORMAT') {
    return {
      fieldErrors: {
        file: 'Формат файла не поддерживается. Выберите GPX, TCX или FIT.',
      },
    }
  }
  if (error.code === 'WORKOUT_IMPORT_INVALID_FILE') {
    return {
      fieldErrors: {
        file: 'Не удалось прочитать файл. Проверьте, что он не повреждён.',
      },
    }
  }
  if (error.code === 'PAYLOAD_TOO_LARGE') {
    return {
      fieldErrors: {
        file: 'Файл больше 20 МБ. Выберите файл меньшего размера.',
      },
    }
  }
  if (error.code === 'VALIDATION_ERROR' && error.details) {
    const fieldErrors: ImportErrors = {}
    const rawErrors = error.details.errors
    if (Array.isArray(rawErrors)) {
      for (const item of rawErrors) {
        if (!isRecord(item)) {
          continue
        }
        const field = fieldFromLoc(item.loc, (part) =>
          part === 'file' || part === 'title' ? part : null,
        )
        if (field && !fieldErrors[field]) {
          fieldErrors[field] = FIELD_MESSAGES[field]
        }
      }
    }
    if (Object.keys(fieldErrors).length > 0) {
      return { fieldErrors }
    }
    return {
      fieldErrors,
      message: 'Проверьте выбранный файл и название тренировки.',
    }
  }

  const messages: Record<string, string> = {
    RATE_LIMIT_EXCEEDED: 'Слишком много попыток. Попробуйте немного позже.',
    NETWORK_ERROR: 'Не удалось подключиться к серверу. Проверьте соединение.',
    TOKEN_EXPIRED: 'Сессия истекла. Войдите снова.',
    TOKEN_INVALID: 'Сессия недействительна. Войдите снова.',
    NOT_AUTHENTICATED: 'Требуется вход в аккаунт.',
    USER_INACTIVE: 'Аккаунт деактивирован.',
  }
  return {
    fieldErrors: {},
    message:
      messages[error.code] ??
      fallbackErrorMessage(
        error,
        'Не удалось импортировать тренировку. Попробуйте ещё раз.',
      ),
  }
}
