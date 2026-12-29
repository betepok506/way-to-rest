import { describe, expect, it } from 'vitest'
import { ApiError } from '../../shared/api/client'
import {
  MAX_IMPORT_FILE_BYTES,
  mapImportError,
  validateImportFile,
  validateImportForm,
  validateImportTitle,
} from './importWorkoutForm'

function fileWithSize(name: string, size: number): File {
  const file = new File(['x'], name)
  Object.defineProperty(file, 'size', { value: size })
  return file
}

describe('валидация импорта', () => {
  it('требует файл и проверяет расширение', () => {
    expect(validateImportFile(null)).toContain('Выберите файл')
    expect(validateImportFile(new File(['x'], 'run.txt'))).toContain('GPX')
    expect(validateImportFile(new File([''], 'run.gpx'))).toContain('пустой')
    expect(validateImportFile(new File(['x'], 'run.GPX'))).toBeUndefined()
  })

  it('ограничивает размер файла 20 МБ', () => {
    expect(
      validateImportFile(fileWithSize('run.gpx', MAX_IMPORT_FILE_BYTES + 1)),
    ).toContain('20 МБ')
    expect(
      validateImportFile(fileWithSize('run.gpx', MAX_IMPORT_FILE_BYTES)),
    ).toBeUndefined()
  })

  it('проверяет длину названия', () => {
    expect(validateImportTitle('a'.repeat(151))).toContain('150')
    expect(validateImportTitle('a'.repeat(150))).toBeUndefined()
    expect(
      validateImportForm({
        file: null,
        title: '',
        kind: '',
      }),
    ).toEqual({ file: 'Выберите файл тренировки.' })
  })
})

describe('mapImportError', () => {
  it('переводит коды ошибок импорта в понятные сообщения', () => {
    expect(
      mapImportError(
        new ApiError({
          status: 422,
          code: 'WORKOUT_IMPORT_UNSUPPORTED_FORMAT',
          message: 'raw',
        }),
      ),
    ).toEqual({
      fieldErrors: {
        file: 'Формат файла не поддерживается. Выберите GPX, TCX или FIT.',
      },
    })
    expect(
      mapImportError(
        new ApiError({
          status: 422,
          code: 'WORKOUT_IMPORT_INVALID_FILE',
          message: 'raw',
        }),
      ).fieldErrors.file,
    ).toContain('не повреждён')
    expect(
      mapImportError(
        new ApiError({
          status: 413,
          code: 'PAYLOAD_TOO_LARGE',
          message: 'raw',
        }),
      ).fieldErrors.file,
    ).toContain('20 МБ')
  })

  it('не показывает служебные данные', () => {
    const mapped = mapImportError(
      new ApiError({ status: 500, code: 'INTERNAL_ERROR', message: 'trace-123' }),
    )
    expect(mapped.message).toBe('Сервер временно недоступен. Попробуйте позже.')
    expect(mapped.message).not.toContain('trace-123')
    expect(mapped.message).not.toContain('INTERNAL_ERROR')
  })

  it('распознаёт ошибки полей VALIDATION_ERROR', () => {
    const mapped = mapImportError(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'bad',
        details: {
          errors: [
            { loc: ['body', 'title'], msg: 'too long' },
            { loc: ['body', 'file'], msg: 'required' },
          ],
        },
      }),
    )
    expect(mapped.fieldErrors).toEqual({
      title: 'Проверьте название тренировки.',
      file: 'Проверьте выбранный файл.',
    })
  })
})
