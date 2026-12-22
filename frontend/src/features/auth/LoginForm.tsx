import { useState, type FormEvent } from 'react'
import { clientLogger } from '../../shared/logging/clientLogger'
import { useAuth } from './auth-context'
import { mapLoginError } from './authErrors'
import { FormField } from '../../shared/components/FormField'
import { PasswordField } from './components/PasswordField'
import type { LoginErrors, LoginField, LoginFormValues } from './types'
import { validateLogin } from './validation'

const EMPTY_VALUES: LoginFormValues = {
  login: '',
  password: '',
}

export function LoginForm() {
  const { login } = useAuth()
  const [values, setValues] = useState<LoginFormValues>(EMPTY_VALUES)
  const [errors, setErrors] = useState<LoginErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const updateField = (field: LoginField, value: string) => {
    setValues((current) => ({ ...current, [field]: value }))
    setErrors((current) => {
      if (!current[field]) {
        return current
      }
      const next = { ...current }
      delete next[field]
      return next
    })
    setFormError(null)
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    clientLogger.info('auth.login_submitted')
    const nextErrors = validateLogin(values)
    setErrors(nextErrors)
    setFormError(null)
    if (Object.keys(nextErrors).length > 0) {
      clientLogger.warn('auth.login_validation_failed', {
        fields: Object.keys(nextErrors).join(','),
      })
      return
    }

    setSubmitting(true)
    try {
      await login({
        login: values.login.trim(),
        password: values.password,
      })
    } catch (error) {
      const mapped = mapLoginError(error)
      setErrors(mapped.fieldErrors)
      setFormError(mapped.message ?? null)
    } finally {
      setSubmitting(false)
    }
  }

  const validateField = (field: LoginField) => {
    const next = validateLogin(values)
    if (next[field]) {
      clientLogger.warn('auth.login_field_invalid', { field })
    }
    setErrors((current) => {
      const updated = { ...current }
      if (next[field]) {
        updated[field] = next[field]
      } else {
        delete updated[field]
      }
      return updated
    })
  }

  return (
    <form className="auth-form" onSubmit={handleSubmit} noValidate aria-busy={submitting}>
      <div className="auth-form-heading">
        <h2>С возвращением</h2>
        <p>Войдите, чтобы продолжить работу с событиями и тренировками.</p>
      </div>

      {formError ? (
        <div className="form-error" role="alert">
          {formError}
        </div>
      ) : null}

      <FormField
        name="login"
        label="Логин или email"
        value={values.login}
        onChange={(value) => updateField('login', value)}
        onBlur={() => validateField('login')}
        error={errors.login}
        autoComplete="username"
        autoCapitalize="none"
        placeholder="username или name@example.com"
        spellCheck={false}
        autoFocus
        disabled={submitting}
        maxLength={254}
      />

      <PasswordField
        name="password"
        label="Пароль"
        value={values.password}
        onChange={(value) => updateField('password', value)}
        onBlur={() => validateField('password')}
        error={errors.password}
        autoComplete="current-password"
        disabled={submitting}
        maxLength={72}
      />

      <button className="auth-submit" type="submit" disabled={submitting}>
        {submitting ? 'Входим…' : 'Войти'}
      </button>
    </form>
  )
}
