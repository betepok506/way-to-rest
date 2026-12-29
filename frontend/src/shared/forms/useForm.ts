import { useRef, useState, type FormEvent } from 'react'
import { clientLogger } from '../logging/clientLogger'
import { logClientError } from '../logging/logError'

export type FormErrors<Field extends PropertyKey> = Partial<Record<Field, string>>

export interface MappedFormError<Field extends PropertyKey> {
  fieldErrors: FormErrors<Field>
  message?: string
}

interface FormEvents {
  submitted: string
  validationFailed: string
  fieldInvalid: string
  failed: string
}

interface UseFormOptions<Values, Field extends keyof Values & string> {
  initialValues: Values
  validate: (values: Values) => FormErrors<Field>
  onSubmit: (values: Values) => Promise<void>
  mapError: (error: unknown) => MappedFormError<Field>
  beforeSubmit?: (values: Values) => boolean
  events: FormEvents
}

/**
 * Общий контроллер формы по FEAT-007: значения, ошибки полей и формы,
 * проверка, отправка, защита от повторной отправки и безопасное логирование.
 */
export function useForm<Values, Field extends keyof Values & string>({
  initialValues,
  validate,
  onSubmit,
  mapError,
  beforeSubmit,
  events,
}: UseFormOptions<Values, Field>) {
  const [values, setValues] = useState(initialValues)
  const [errors, setErrors] = useState<FormErrors<Field>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const submittingRef = useRef(false)

  const clearErrors = (fields: readonly Field[]) => {
    setErrors((current) => {
      const next = { ...current }
      let changed = false
      for (const field of fields) {
        if (next[field]) {
          delete next[field]
          changed = true
        }
      }
      return changed ? next : current
    })
  }

  const updateField = (
    field: Field,
    value: string,
    additionalFields: readonly Field[] = [],
  ) => {
    setValues((current) => ({ ...current, [field]: value }))
    clearErrors([field, ...additionalFields])
  }

  const validateField = (fields: readonly Field[]) => {
    const next = validate(values)
    for (const field of fields) {
      if (next[field]) {
        clientLogger.warn(events.fieldInvalid, { field })
      }
    }
    setErrors((current) => {
      const updated = { ...current }
      for (const field of fields) {
        if (next[field]) {
          updated[field] = next[field]
        } else {
          delete updated[field]
        }
      }
      return updated
    })
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (submittingRef.current) {
      return
    }
    clientLogger.info(events.submitted)
    setFormError(null)
    if (beforeSubmit && !beforeSubmit(values)) {
      return
    }

    const nextErrors = validate(values)
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) {
      clientLogger.warn(events.validationFailed, {
        fields: Object.keys(nextErrors).join(','),
      })
      return
    }

    submittingRef.current = true
    setSubmitting(true)
    try {
      await onSubmit(values)
    } catch (error) {
      logClientError(events.failed, error)
      const mapped = mapError(error)
      setErrors(mapped.fieldErrors)
      setFormError(mapped.message ?? null)
    } finally {
      submittingRef.current = false
      setSubmitting(false)
    }
  }

  return {
    values,
    setValues,
    errors,
    setErrors,
    formError,
    setFormError,
    submitting,
    updateField,
    validateField,
    clearErrors,
    handleSubmit,
  }
}
