import { useEffect } from 'react'
import { clientLogger } from '../../shared/logging/clientLogger'
import { useForm } from '../../shared/forms/useForm'
import { useAuth } from './auth-context'
import { mapLoginError } from './authErrors'
import { FormField } from '../../shared/components/FormField'
import { PasswordField } from './components/PasswordField'
import type { LoginField, LoginFormValues } from './types'
import { validateLogin } from './validation'

const EMPTY_VALUES: LoginFormValues = {
  login: '',
  password: '',
}

export function LoginForm() {
  const { login } = useAuth()
  const {
    values,
    errors,
    formError,
    submitting,
    updateField,
    validateField,
    handleSubmit,
  } = useForm<LoginFormValues, LoginField>({
    initialValues: EMPTY_VALUES,
    validate: validateLogin,
    onSubmit: async (current) => {
      await login({
        login: current.login.trim(),
        password: current.password,
      })
    },
    mapError: mapLoginError,
    events: {
      submitted: 'auth.login_submitted',
      validationFailed: 'auth.login_validation_failed',
      fieldInvalid: 'auth.login_field_invalid',
      failed: 'auth.login_failed',
    },
  })

  useEffect(() => {
    clientLogger.info('auth.login_opened')
  }, [])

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
        onBlur={() => validateField(['login'])}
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
        onBlur={() => validateField(['password'])}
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
