import { ApiError } from '../../shared/api/client'
import type { LoginField, LoginErrors, RegisterField, RegisterErrors } from './types'

const LOGIN_FIELDS: readonly LoginField[] = ['login', 'password']
const REGISTER_FIELDS: readonly RegisterField[] = [
  'username',
  'email',
  'password',
  'confirmPassword',
]

const LOGIN_FIELD_MESSAGES: Partial<Record<LoginField, string>> = {
  login: 'Логин должен содержать не менее 3 символов.',
  password: 'Проверьте пароль.',
}

const REGISTER_FIELD_MESSAGES: Partial<Record<RegisterField, string>> = {
  username:
    'Имя пользователя: 3–150 латинских букв, цифр, точки, дефиса или подчёркивания.',
  email: 'Укажите корректный email.',
  password: 'Пароль должен содержать минимум 8 символов.',
  confirmPassword: 'Пароли не совпадают.',
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isKnownField<Field extends string>(
  value: unknown,
  knownFields: readonly Field[],
): value is Field {
  return typeof value === 'string' && knownFields.includes(value as Field)
}

function setFieldMessage<Field extends string>(
  fieldErrors: Partial<Record<Field, string>>,
  field: string,
  message: string,
  knownFields: readonly Field[],
): void {
  if (isKnownField(field, knownFields)) {
    fieldErrors[field] = message
  }
}

function fieldFromLoc<Field extends string>(
  loc: unknown,
  knownFields: readonly Field[],
): Field | null {
  if (!Array.isArray(loc)) {
    return null
  }
  for (const part of [...loc].reverse()) {
    if (isKnownField(part, knownFields)) {
      return part
    }
  }
  return null
}

function mapAuthError<Field extends string>(
  error: unknown,
  knownFields: readonly Field[],
  fieldMessages: Partial<Record<Field, string>>,
): { fieldErrors: Partial<Record<Field, string>>; message?: string } {
  if (!(error instanceof ApiError)) {
    return {
      fieldErrors: {},
      message: 'Не удалось выполнить запрос. Попробуйте ещё раз.',
    }
  }

  const fieldErrors: Partial<Record<Field, string>> = {}

  if (error.code === 'USERNAME_TAKEN') {
    setFieldMessage(
      fieldErrors,
      'username',
      'Это имя пользователя уже занято.',
      knownFields,
    )
    return { fieldErrors }
  }
  if (error.code === 'EMAIL_TAKEN') {
    setFieldMessage(
      fieldErrors,
      'email',
      'Этот email уже зарегистрирован.',
      knownFields,
    )
    return { fieldErrors }
  }

  if (error.code === 'VALIDATION_ERROR' && error.details) {
    const rawErrors = error.details.errors
    if (Array.isArray(rawErrors)) {
      for (const item of rawErrors) {
        if (!isRecord(item)) {
          continue
        }
        const field = fieldFromLoc(item.loc, knownFields)
        if (field && !fieldErrors[field]) {
          fieldErrors[field] = fieldMessages[field] ?? 'Проверьте значение поля.'
        }
      }
    }
    if (Object.keys(fieldErrors).length > 0) {
      return { fieldErrors }
    }
    return { fieldErrors, message: 'Проверьте правильность заполнения полей.' }
  }

  const messageByCode: Record<string, string> = {
    INVALID_CREDENTIALS: 'Неверный логин или пароль.',
    USER_INACTIVE: 'Аккаунт деактивирован. Обратитесь к администратору.',
    RATE_LIMIT_EXCEEDED: 'Слишком много попыток. Попробуйте немного позже.',
    NETWORK_ERROR: 'Не удалось подключиться к серверу. Проверьте соединение.',
    TOKEN_EXPIRED: 'Сессия истекла. Войдите снова.',
    TOKEN_INVALID: 'Сессия недействительна. Войдите снова.',
    NOT_AUTHENTICATED: 'Требуется вход в аккаунт.',
    AUTO_LOGIN_FAILED:
      'Аккаунт создан, но автоматический вход не удался. Попробуйте войти вручную.',
  }

  return {
    fieldErrors,
    message:
      messageByCode[error.code] ??
      (error.status >= 500 || error.status === 0
        ? 'Сервер временно недоступен. Попробуйте позже.'
        : 'Не удалось выполнить запрос. Попробуйте ещё раз.'),
  }
}

export function mapLoginError(error: unknown): {
  fieldErrors: LoginErrors
  message?: string
} {
  return mapAuthError(error, LOGIN_FIELDS, LOGIN_FIELD_MESSAGES)
}

export function mapRegisterError(error: unknown): {
  fieldErrors: RegisterErrors
  message?: string
} {
  return mapAuthError(error, REGISTER_FIELDS, REGISTER_FIELD_MESSAGES)
}
