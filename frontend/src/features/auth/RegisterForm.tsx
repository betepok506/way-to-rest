import { useEffect } from 'react'
import { clientLogger } from '../../shared/logging/clientLogger'
import { useForm } from '../../shared/forms/useForm'
import { useAuth } from './auth-context'
import { mapRegisterError } from './authErrors'
import { FormField } from '../../shared/components/FormField'
import { PasswordField } from './components/PasswordField'
import type { RegisterField, RegisterFormValues } from './types'
import { validateRegister } from './validation'

const EMPTY_VALUES: RegisterFormValues = {
  username: '',
  email: '',
  password: '',
  confirmPassword: '',
}

export function RegisterForm() {
  const { register } = useAuth()
  const {
    values,
    errors,
    formError,
    submitting,
    updateField,
    validateField,
    handleSubmit,
  } = useForm<RegisterFormValues, RegisterField>({
    initialValues: EMPTY_VALUES,
    validate: validateRegister,
    onSubmit: async (current) => {
      await register({
        username: current.username.trim(),
        email: current.email.trim(),
        password: current.password,
      })
    },
    mapError: mapRegisterError,
    events: {
      submitted: 'auth.register_submitted',
      validationFailed: 'auth.register_validation_failed',
      fieldInvalid: 'auth.register_field_invalid',
      failed: 'auth.register_failed',
    },
  })

  useEffect(() => {
    clientLogger.info('auth.register_opened')
  }, [])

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
        onBlur={() => validateField(['username'])}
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
        onBlur={() => validateField(['email'])}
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
        onChange={(value) => updateField('password', value, ['confirmPassword'])}
        onBlur={() => validateField(['password'])}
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
        onBlur={() => validateField(['confirmPassword'])}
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
