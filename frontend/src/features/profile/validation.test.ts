import { describe, expect, it } from 'vitest'
import type { ProfileFormValues } from './types'
import { validateProfile } from './validation'

const EMPTY_VALUES: ProfileFormValues = {
  country: '',
  region: '',
  republic: '',
  city: '',
  timeZone: '',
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
      }),
    ).toEqual({})
  })

  it('проверяет длину значения', () => {
    const errors = validateProfile({ ...EMPTY_VALUES, country: 'а'.repeat(101) })
    expect(errors.country).toBeDefined()
  })

  it('отклоняет неизвестный часовой пояс', () => {
    const errors = validateProfile({
      ...EMPTY_VALUES,
      timeZone: 'Mars/Olympus',
    })
    expect(errors.timeZone).toBeDefined()
  })
})
