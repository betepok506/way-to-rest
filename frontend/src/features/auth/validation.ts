import type {
  LoginErrors,
  LoginFormValues,
  RegisterErrors,
  RegisterFormValues,
} from './types'

const USERNAME_PATTERN = /^[a-zA-Z0-9_.-]{3,150}$/
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const encoder = new TextEncoder()

function byteLength(value: string): number {
  return encoder.encode(value).length
}

export function validateLogin(values: LoginFormValues): LoginErrors {
  const errors: LoginErrors = {}
  const login = values.login.trim()

  if (!login) {
    errors.login = 'Введите логин или email.'
  } else if (login.length < 3) {
    errors.login = 'Логин должен содержать минимум 3 символа.'
  } else if (login.length > 254) {
    errors.login = 'Логин слишком длинный.'
  }

  if (!values.password) {
    errors.password = 'Введите пароль.'
  } else if (byteLength(values.password) > 72) {
    errors.password = 'Пароль слишком длинный. Попробуйте более короткий пароль.'
  }

  return errors
}

export function validateRegister(values: RegisterFormValues): RegisterErrors {
  const errors: RegisterErrors = {}
  const username = values.username.trim()
  const email = values.email.trim()

  if (!username) {
    errors.username = 'Придумайте имя пользователя.'
  } else if (!USERNAME_PATTERN.test(username)) {
    errors.username =
      '3–150 символов: латиница, цифры, точка, дефис, подчёркивание.'
  }

  if (!email) {
    errors.email = 'Укажите email.'
  } else if (email.length > 254 || !EMAIL_PATTERN.test(email)) {
    errors.email = 'Укажите корректный email.'
  }

  if (!values.password) {
    errors.password = 'Придумайте пароль.'
  } else if (values.password.length < 8) {
    errors.password = 'Пароль должен содержать минимум 8 символов.'
  } else if (byteLength(values.password) > 72) {
    errors.password = 'Пароль слишком длинный. Попробуйте более короткий пароль.'
  }

  if (!values.confirmPassword) {
    errors.confirmPassword = 'Повторите пароль.'
  } else if (values.confirmPassword !== values.password) {
    errors.confirmPassword = 'Пароли не совпадают.'
  }

  return errors
}
