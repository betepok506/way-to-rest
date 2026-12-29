import { describe, expect, it } from 'vitest'
import type { UserProfile } from '../auth/types'
import {
  applyRegionSelection,
  applyRepublicSelection,
  buildProfileUpdate,
  hasProfileChanges,
  profileToFormValues,
  reconcileCountryGeography,
} from './profileForm'

const profile: UserProfile = {
  user_id: '00000000-0000-0000-0000-000000000001',
  country: 'Россия',
  region: 'Московская область',
  republic: null,
  city: 'Москва',
  time_zone: 'Europe/Moscow',
  first_name: null,
  last_name: null,
  middle_name: null,
  category: { code: 'AMATEUR', name: 'Любитель' },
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
      lastName: '',
      firstName: '',
      middleName: '',
      category: 'AMATEUR',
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

  it('отправляет ФИО и категорию, а также очищает ФИО', () => {
    const values = {
      ...profileToFormValues(profile),
      lastName: 'Иванов',
      firstName: 'Иван',
      middleName: 'Иванович',
      category: 'KMS',
    }
    expect(buildProfileUpdate(values, profile)).toEqual({
      last_name: 'Иванов',
      first_name: 'Иван',
      middle_name: 'Иванович',
      category: 'KMS',
    })

    const withNames = {
      ...profile,
      last_name: 'Иванов',
      first_name: 'Иван',
      middle_name: 'Иванович',
    }
    const cleared = { ...values, lastName: '', firstName: '', middleName: '' }
    expect(buildProfileUpdate(cleared, withNames)).toMatchObject({
      category: 'KMS',
      clear_fields: ['last_name', 'first_name', 'middle_name'],
    })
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

  it('сохраняет город, если он есть в выбранном регионе', () => {
    const values = {
      ...profileToFormValues(profile),
      region: 'Калининградская область',
      city: 'Советск',
    }
    const next = applyRegionSelection(values, 'Кировская область')
    expect(next.city).toBe('Советск')
  })

  it('очищает российскую географию при смене страны на другую', () => {
    const result = reconcileCountryGeography(
      { ...profileToFormValues(profile), country: 'Казахстан' },
      'Россия',
    )
    expect(result.changed).toBe(true)
    expect(result.values).toMatchObject({
      country: 'Казахстан',
      region: '',
      republic: '',
      city: '',
    })
    expect(result.message).toContain('очищены')
  })

  it('приводит ручной регион к республике России', () => {
    const result = reconcileCountryGeography(
      {
        ...profileToFormValues(profile),
        country: 'Россия',
        region: 'Татарстан',
        republic: '',
        city: 'Казань',
      },
      'Казахстан',
    )
    expect(result.values).toMatchObject({
      region: '',
      republic: 'Татарстан',
      city: 'Казань',
    })
    expect(result.changed).toBe(true)
    expect(result.message).toContain('справочнику России')
  })

  it('очищает иностранный город при возврате в Россию', () => {
    const result = reconcileCountryGeography(
      {
        ...profileToFormValues(profile),
        country: 'Россия',
        region: '',
        republic: '',
        city: 'Алматы',
      },
      'Казахстан',
    )
    expect(result.values.city).toBe('')
    expect(result.message).toContain('очищены')
  })

  it('не меняет ручную географию другой страны', () => {
    const values = {
      ...profileToFormValues(profile),
      country: 'Казахстан',
      region: 'Алматинская область',
      republic: '',
      city: 'Алматы',
    }
    const result = reconcileCountryGeography(values, 'Казахстан')
    expect(result.values).toEqual(values)
    expect(result.changed).toBe(false)
    expect(result.message).toBeNull()
  })
})
