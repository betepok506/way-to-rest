import { useState, type ChangeEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FormField } from '../../shared/components/FormField'
import { SelectField } from '../../shared/components/SelectField'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import {
  IMPORT_FILE_ACCEPT,
  MAX_IMPORT_TITLE_LENGTH,
  mapImportError,
  validateImportFile,
  validateImportForm,
  validateImportTitle,
  type ImportErrors,
  type ImportField,
  type ImportFormValues,
} from './importWorkoutForm'
import { WORKOUT_KIND_LABELS, type ImportableWorkoutKind } from './types'
import { importWorkout } from './workoutsApi'
import './workouts.css'

const KIND_OPTIONS = [
  { value: '', label: 'Определить из файла' },
  ...(
    ['RUNNING', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER'] as const
  ).map((kind) => ({ value: kind, label: WORKOUT_KIND_LABELS[kind] })),
]

export function ImportWorkoutPage() {
  const navigate = useNavigate()
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<ImportableWorkoutKind | ''>('')
  const [errors, setErrors] = useState<ImportErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const clearFieldError = (field: ImportField) => {
    setErrors((current) => {
      if (!current[field]) {
        return current
      }
      const next = { ...current }
      delete next[field]
      return next
    })
  }

  const validateField = (field: ImportField) => {
    const message =
      field === 'file' ? validateImportFile(file) : validateImportTitle(title)
    setErrors((current) => {
      const next = { ...current }
      if (message) {
        next[field] = message
      } else {
        delete next[field]
      }
      return next
    })
  }

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    setFile(event.target.files?.[0] ?? null)
    clearFieldError('file')
  }

  const handleSubmit = async () => {
    const values: ImportFormValues = { file, title, kind }
    const nextErrors = validateImportForm(values)
    setErrors(nextErrors)
    setFormError(null)
    clientLogger.info('workout.import_submitted', {
      has_title: title.trim().length > 0,
      kind: kind || 'auto',
    })
    if (Object.keys(nextErrors).length > 0) {
      clientLogger.warn('workout.import_validation_failed', {
        fields: Object.keys(nextErrors).join(','),
      })
      return
    }
    if (!file) {
      return
    }
    setSubmitting(true)
    try {
      const result = await importWorkout({
        file,
        title,
        kind: kind || null,
      })
      clientLogger.info('workout.import_completed', {
        already_imported: result.already_imported,
        warnings_count: result.warnings.length,
      })
      navigate(`/workouts/${result.workout.id}`, {
        replace: true,
        state: {
          importNotice: {
            alreadyImported: result.already_imported,
            warnings: result.warnings,
          },
        },
      })
    } catch (error) {
      logClientError('workout.import_failed', error)
      const mapped = mapImportError(error)
      setErrors(mapped.fieldErrors)
      setFormError(mapped.message ?? null)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="workouts-page workouts-import-page">
      <header className="workouts-header">
        <div>
          <p className="eyebrow">Импорт тренировки</p>
          <h1>Загрузите файл активности</h1>
          <p className="workouts-lead">
            Поддерживаются GPX, TCX и FIT до 20 МБ — штатный экспорт из Garmin
            Connect, Strava, COROS, Suunto и Polar. Подключение аккаунтов не
            требуется.
          </p>
        </div>
        <Link to="/workouts" className="workouts-import-link">
          ← К тренировкам
        </Link>
      </header>

      <form
        className="workouts-form workout-panel"
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void handleSubmit()
        }}
      >
        <div className="field">
          <label className="field-label" htmlFor="workout-import-file">
            <span>Файл тренировки</span>
          </label>
          <div className="field-control">
            <input
              id="workout-import-file"
              name="file"
              type="file"
              accept={IMPORT_FILE_ACCEPT}
              className="field-input workout-file-input"
              onChange={handleFileChange}
              onBlur={() => validateField('file')}
              disabled={submitting}
              required
              aria-invalid={errors.file ? true : undefined}
              aria-describedby={
                errors.file
                  ? 'workout-import-file-error workout-import-file-hint'
                  : 'workout-import-file-hint'
              }
            />
          </div>
          <p id="workout-import-file-hint" className="field-hint">
            Файл GPX, TCX или FIT, не больше 20 МБ.
          </p>
          {errors.file ? (
            <p
              id="workout-import-file-error"
              className="field-error"
              role="alert"
            >
              {errors.file}
            </p>
          ) : null}
        </div>

        <FormField
          name="title"
          label="Название (необязательно)"
          value={title}
          onChange={(value) => {
            setTitle(value)
            clearFieldError('title')
          }}
          onBlur={() => validateField('title')}
          error={errors.title}
          hint="Если не заполнить, возьмём название из файла."
          maxLength={MAX_IMPORT_TITLE_LENGTH}
          disabled={submitting}
          required={false}
        />

        <SelectField
          name="kind"
          label="Вид тренировки"
          value={kind}
          onChange={(value) => setKind(value as ImportableWorkoutKind | '')}
          onBlur={() => undefined}
          options={KIND_OPTIONS}
          hint="Для GPX вид обычно берётся из файла; можно переопределить."
          disabled={submitting}
        />

        {formError ? (
          <p className="workouts-form-error" role="alert">
            {formError}
          </p>
        ) : null}

        <div className="workouts-form-actions">
          <button
            type="submit"
            className="workouts-button"
            disabled={submitting}
          >
            {submitting ? 'Импортируем…' : 'Импортировать'}
          </button>
          <Link to="/workouts" className="workouts-button workouts-button--ghost">
            Отмена
          </Link>
        </div>
      </form>
    </div>
  )
}
