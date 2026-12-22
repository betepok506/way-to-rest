import { useState, type FormEvent } from 'react'
import { clientLogger } from '../../shared/logging/clientLogger'
import { useAuth } from './auth-context'
import { mapRegisterError } from './authErrors'
import { FormField } from '../../shared/components/FormField'
import { PasswordField } from './components/PasswordField'
import type { RegisterErrors, RegisterField, RegisterFormValues } from './types'
import { validateRegister } from './validation'

const EMPTY_VALUES: RegisterFormValues = {
  username: '',
  email: '',
  password: '',
  confirmPassword: '',
}

export function RegisterForm() {
  const { register } = useAuth()
  const [values, setValues] = useState<RegisterFormValues>(EMPTY_VALUES)
  const [errors, setErrors] = useState<RegisterErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const updateField = (field: RegisterField, value: string) => {
    setValues((current) => ({ ...current, [field]: value }))
    setErrors((current) => {
      const next = { ...current }
      let changed = false
      if (next[field]) {
        delete next[field]
        changed = true
      }
      if (field === 'password' && next.confirmPassword) {
        delete next.confirmPassword
        changed = true
      }
      if (!changed) {
        return current
      }
      return next
    })
    setFormError(null)
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    clientLogger.info('auth.register_submitted')
    const nextErrors = validateRegister(values)
    setErrors(nextErrors)
    setFormError(null)
    if (Object.keys(nextErrors).length > 0) {
      clientLogger.warn('auth.register_validation_failed', {
        fields: Object.keys(nextErrors).join(','),
      })
      return
    }

    setSubmitting(true)
    try {
      await register({
        username: values.username.trim(),
        email: values.email.trim(),
        password: values.password,
      })
    } catch (error) {
      const mapped = mapRegisterError(error)
      setErrors(mapped.fieldErrors)
      setFormError(mapped.message ?? null)
    } finally {
      setSubmitting(false)
    }
  }

  const validateField = (field: RegisterField) => {
    const next = validateRegister(values)
    if (next[field]) {
      clientLogger.warn('auth.register_field_invalid', { field })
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
        <h2>Создайте аккаунт</h2>
        <p>Несколько полей — и можно присоединяться к сообществу.</p>
      </div>

      {formError ? (
        <div className="form-error" role="alert">
          {formError}
        </div>
      ) : null}

      <FormField
        name="username"
        label="Имя пользователя"
        value={values.username}
        onChange={(value) => updateField('username', value)}
        onBlur={() => validateField('username')}
        error={errors.username}
        autoComplete="username"
        autoCapitalize="none"
        placeholder="например, runner_ivan"
        spellCheck={false}
        hint="3–150 символов: латиница, цифры, точка, дефис, подчёркивание."
        autoFocus
        disabled={submitting}
        maxLength={150}
      />

      <FormField
        name="email"
        label="Email"
        type="email"
        inputMode="email"
        value={values.email}
        onChange={(value) => updateField('email', value)}
        onBlur={() => validateField('email')}
        error={errors.email}
        autoComplete="email"
        autoCapitalize="none"
        placeholder="name@example.com"
        spellCheck={false}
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
        hint="Минимум 8 символов."
        autoComplete="new-password"
        disabled={submitting}
        maxLength={72}
      />

      <PasswordField
        name="confirmPassword"
        label="Повторите пароль"
        value={values.confirmPassword}
        onChange={(value) => updateField('confirmPassword', value)}
        onBlur={() => validateField('confirmPassword')}
        error={errors.confirmPassword}
        autoComplete="new-password"
        disabled={submitting}
        maxLength={72}
      />

      <button className="auth-submit" type="submit" disabled={submitting}>
        {submitting ? 'Создаём аккаунт…' : 'Зарегистрироваться'}
      </button>
    </form>
  )
}
