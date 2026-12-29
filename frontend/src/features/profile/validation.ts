import type { ProfileErrors, ProfileFormValues } from './types'

const LIMITS: Record<keyof ProfileFormValues, number> = {
  country: 100,
  region: 100,
  republic: 100,
  city: 100,
  timeZone: 64,
  lastName: 100,
  firstName: 100,
  middleName: 100,
  category: 32,
}

function isValidTimeZone(value: string): boolean {
  try {
    new Intl.DateTimeFormat('ru-RU', { timeZone: value }).format()
    return true
  } catch {
    return false
  }
}

export function validateProfile(values: ProfileFormValues): ProfileErrors {
  const errors: ProfileErrors = {}

  for (const field of Object.keys(LIMITS) as Array<keyof ProfileFormValues>) {
    if (values[field].trim().length > LIMITS[field]) {
      errors[field] = 'Слишком длинное значение.'
    }
  }

  const timeZone = values.timeZone.trim()
  if (timeZone && !isValidTimeZone(timeZone) && !errors.timeZone) {
    errors.timeZone = 'Проверьте часовой пояс. Например, Europe/Moscow.'
  }

  return errors
}
