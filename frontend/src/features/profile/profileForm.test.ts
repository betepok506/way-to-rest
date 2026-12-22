import { describe, expect, it } from 'vitest'
import type { UserProfile } from '../auth/types'
import {
  applyRegionSelection,
  applyRepublicSelection,
  buildProfileUpdate,
  hasProfileChanges,
  profileToFormValues,
} from './profileForm'

const profile: UserProfile = {
  user_id: '00000000-0000-0000-0000-000000000001',
  country: 'Россия',
  region: 'Московская область',
  republic: null,
  city: 'Москва',
  time_zone: 'Europe/Moscow',
  updated_at: '2026-12-22T00:00:00Z',
}

describe('profileForm', () => {
  it('преобразует профиль в значения формы', () => {
    expect(profileToFormValues(profile)).toEqual({
      country: 'Россия',
      region: 'Московская область',
      republic: '',
      city: 'Москва',
      timeZone: 'Europe/Moscow',
    })
  })

  it('собирает только изменённые поля', () => {
    const values = profileToFormValues(profile)
    values.country = 'Казахстан'
    values.city = 'Алматы'
    expect(buildProfileUpdate(values, profile)).toEqual({
      country: 'Казахстан',
      city: 'Алматы',
    })
  })

  it('передаёт clear_fields для очищенных полей', () => {
    const values = profileToFormValues(profile)
    values.city = ''
    values.timeZone = ''
    expect(buildProfileUpdate(values, profile)).toEqual({
      clear_fields: ['city', 'time_zone'],
    })
  })

  it('определяет отсутствие изменений', () => {
    const unchanged = buildProfileUpdate(profileToFormValues(profile), profile)
    expect(unchanged).toEqual({})
    expect(hasProfileChanges(unchanged)).toBe(false)
  })

  it('синхронизирует регион, республику и город', () => {
    const base = profileToFormValues(profile)
    const withRegion = applyRegionSelection(
      { ...base, republic: 'Татарстан', city: 'Казань' },
      'Московская область',
    )
    expect(withRegion).toMatchObject({
      country: 'Россия',
      region: 'Московская область',
      republic: '',
      city: '',
    })

    const withRepublic = applyRepublicSelection(withRegion, 'Татарстан')
    expect(withRepublic).toMatchObject({
      country: 'Россия',
      region: '',
      republic: 'Татарстан',
      city: '',
    })
  })
})
