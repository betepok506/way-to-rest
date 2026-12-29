import { describe, expect, it } from 'vitest'
import type { ProfileFormValues } from './types'
import { validateProfile } from './validation'

const EMPTY_VALUES: ProfileFormValues = {
  country: '',
  region: '',
  republic: '',
  city: '',
  timeZone: '',
  lastName: '',
  firstName: '',
  middleName: '',
  category: '',
}

describe('validateProfile', () => {
  it('разрешает пустые необязательные поля', () => {
    expect(validateProfile(EMPTY_VALUES)).toEqual({})
  })

  it('принимает заполненный профиль', () => {
    expect(
      validateProfile({
        country: 'Россия',
        region: 'Московская область',
        republic: '',
        city: 'Москва',
        timeZone: 'Europe/Moscow',
        lastName: 'Иванов',
        firstName: 'Иван',
        middleName: 'Иванович',
        category: 'AMATEUR',
      }),
    ).toEqual({})
  })

  it('проверяет длину значения', () => {
    const errors = validateProfile({ ...EMPTY_VALUES, country: 'а'.repeat(101) })
    expect(errors.country).toBeDefined()
  })

  it('проверяет границы всех текстовых полей', () => {
    for (const field of [
      'country',
      'region',
      'republic',
      'city',
      'lastName',
      'firstName',
      'middleName',
    ] as const) {
      expect(
        validateProfile({ ...EMPTY_VALUES, [field]: 'я'.repeat(100) }),
      ).toEqual({})
      expect(
        validateProfile({ ...EMPTY_VALUES, [field]: 'я'.repeat(101) })[field],
      ).toBe('Слишком длинное значение.')
    }
    expect(
      validateProfile({ ...EMPTY_VALUES, timeZone: 'x'.repeat(65) }).timeZone,
    ).toBe('Слишком длинное значение.')
  })

  it('отклоняет неизвестный часовой пояс', () => {
    const errors = validateProfile({
      ...EMPTY_VALUES,
      timeZone: 'Mars/Olympus',
    })
    expect(errors.timeZone).toBeDefined()
  })
})
