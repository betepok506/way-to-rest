import { describe, expect, it } from 'vitest'
import {
  getCityOptions,
  getRegionOptions,
  getRepublicOptions,
  isRussianCountry,
  RUSSIA_COUNTRY,
} from './geography'

describe('geography', () => {
  it('разделяет регионы и республики', () => {
    const regions = getRegionOptions('')
    const republics = getRepublicOptions('')

    expect(regions.some((option) => option.value === 'Московская область')).toBe(true)
    expect(regions.some((option) => option.value === 'Татарстан')).toBe(false)
    expect(republics.some((option) => option.value === 'Татарстан')).toBe(true)
    expect(republics.find((option) => option.value === 'Татарстан')?.label).toBe(
      'Республика Татарстан',
    )
  })

  it('фильтрует города по выбранному региону', () => {
    const cities = getCityOptions('Московская область', '', '')
    expect(cities.some((option) => option.value === 'Химки')).toBe(true)
    expect(cities.some((option) => option.value === 'Казань')).toBe(false)
  })

  it('фильтрует города по выбранной республике', () => {
    const cities = getCityOptions('', 'Татарстан', '')
    expect(cities.some((option) => option.value === 'Казань')).toBe(true)
    expect(cities.some((option) => option.value === 'Химки')).toBe(false)
  })

  it('сохраняет текущее значение вне справочника', () => {
    expect(getCityOptions('', '', 'Небольшой город')).toContainEqual({
      value: 'Небольшой город',
      label: 'Небольшой город',
    })
  })

  it('распознаёт Россию и пустое значение', () => {
    expect(isRussianCountry(RUSSIA_COUNTRY)).toBe(true)
    expect(isRussianCountry('')).toBe(true)
    expect(isRussianCountry('Казахстан')).toBe(false)
  })
})
