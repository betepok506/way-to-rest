import { describe, expect, it } from 'vitest'
import {
  findSubjectSelection,
  getCityOptions,
  getSubjectOptions,
  isCityValidForSubject,
  isRussianCountry,
  parseSubjectValue,
  RUSSIA_COUNTRY,
  subjectValue,
} from './geography'
import { republicLabel } from './regionFormat'

describe('geography', () => {
  it('объединяет регионы и республики в один список субъектов', () => {
    const subjects = getSubjectOptions('', '')

    expect(subjects.some((option) => option.value === 'region:Московская область')).toBe(
      true,
    )
    expect(subjects.some((option) => option.value === 'republic:Татарстан')).toBe(true)
    expect(subjects.find((option) => option.value === 'republic:Татарстан')?.label).toBe(
      'Республика Татарстан',
    )
  })

  it('кодирует и разбирает выбранный субъект', () => {
    expect(subjectValue('Московская область', '')).toBe(
      'region:Московская область',
    )
    expect(subjectValue('', 'Татарстан')).toBe('republic:Татарстан')
    expect(subjectValue('Татарстан', '')).toBe('republic:Татарстан')
    expect(parseSubjectValue('republic:Татарстан')).toEqual({
      kind: 'republic',
      value: 'Татарстан',
    })
    expect(republicLabel('Татарстан')).toBe('Республика Татарстан')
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

  it('проверяет город относительно выбранного субъекта', () => {
    expect(isCityValidForSubject('Кировская область', '', 'Советск')).toBe(true)
    expect(isCityValidForSubject('Кировская область', '', 'Казань')).toBe(false)
    expect(isCityValidForSubject('', 'Татарстан', 'Казань')).toBe(true)
  })

  it('находит ручной регион как республику из справочника', () => {
    expect(findSubjectSelection('Татарстан', '')).toEqual({
      kind: 'republic',
      value: 'Татарстан',
    })
    expect(findSubjectSelection('Неизвестный регион', '')).toBeNull()
  })
})
