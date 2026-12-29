import { describe, expect, it } from 'vitest'
import {
  buildEventListParams,
  EMPTY_EVENT_FILTERS,
  localDateEndIso,
  localDateStartIso,
  normalizeEventFilters,
  validateEventFilters,
} from './eventFilters'
import type { EventFiltersValues } from './types'

const bounds = {
  minLatitude: 55.5,
  minLongitude: 37.3,
  maxLatitude: 56,
  maxLongitude: 37.9,
}
const sportTypeId = '11111111-1111-1111-1111-111111111111'
const otherSportTypeId = '22222222-2222-2222-2222-222222222222'

describe('eventFilters', () => {
  it('преобразует дату в начало и конец локального дня', () => {
    expect(localDateStartIso('2026-12-26')).toBe(
      new Date(2026, 11, 26, 0, 0, 0, 0).toISOString(),
    )
    expect(localDateEndIso('2026-12-26')).toBe(
      new Date(2026, 11, 26, 23, 59, 59, 999).toISOString(),
    )
    expect(localDateStartIso('2026-02-30')).toBeUndefined()
    expect(localDateEndIso('not-a-date')).toBeUndefined()
  })

  it('валидирует диапазон и длину поиска', () => {
    const errors = validateEventFilters({
      ...EMPTY_EVENT_FILTERS,
      q: 'я'.repeat(101),
      timeFrom: '2026-12-27',
      timeTo: '2026-12-26',
    })
    expect(errors.q).toBeDefined()
    expect(errors.timeTo).toBe(
      'Дата окончания должна быть не раньше даты начала.',
    )
  })

  it('не считает пустой запрос ошибкой и нормализует пробелы', () => {
    expect(validateEventFilters(EMPTY_EVENT_FILTERS)).toEqual({})
    expect(
      normalizeEventFilters({ ...EMPTY_EVENT_FILTERS, q: '  пробежка  ' }).q,
    ).toBe('пробежка')
  })

  it('отклоняет sportTypeId не в форме UUID', () => {
    const errors = validateEventFilters({
      ...EMPTY_EVENT_FILTERS,
      sportTypeId: 'sport-1',
    })
    expect(errors.sportTypeId).toBe('Выберите вид спорта из списка.')
  })

  it('отклоняет sportTypeId не из допустимого набора', () => {
    expect(
      validateEventFilters(
        { ...EMPTY_EVENT_FILTERS, sportTypeId: otherSportTypeId },
        [sportTypeId],
      ).sportTypeId,
    ).toBe('Выберите вид спорта из списка.')
    expect(
      validateEventFilters(
        { ...EMPTY_EVENT_FILTERS, sportTypeId },
        [sportTypeId],
      ),
    ).toEqual({})
  })

  it('отклоняет accessType вне перечисления и принимает допустимые', () => {
    expect(
      validateEventFilters({
        ...EMPTY_EVENT_FILTERS,
        accessType: 'BOGUS' as EventFiltersValues['accessType'],
      }).accessType,
    ).toBe('Выберите тип доступности из списка.')

    for (const accessType of [
      'OPEN',
      'REGISTRATION',
      'COMPETITION',
      'PARTNER_SEARCH',
    ] as const) {
      expect(
        validateEventFilters({ ...EMPTY_EVENT_FILTERS, accessType }),
      ).toEqual({})
    }
  })

  it('собирает bbox, фильтры, сортировку и курсор', () => {
    const params = buildEventListParams(
      {
        q: '  бег  ',
        sportTypeId,
        accessType: 'COMPETITION',
        timeFrom: '2026-12-26',
        timeTo: '2026-12-27',
      },
      bounds,
      'next-page',
    )
    expect(params.get('limit')).toBe('100')
    expect(params.get('sort')).toBe('starts_at')
    expect(params.get('order')).toBe('asc')
    expect(params.get('min_latitude')).toBe('55.5')
    expect(params.get('max_longitude')).toBe('37.9')
    expect(params.get('q')).toBe('бег')
    expect(params.get('sport_type_id')).toBe(sportTypeId)
    expect(params.get('access_type')).toBe('COMPETITION')
    expect(params.get('time_from')).toBe(localDateStartIso('2026-12-26'))
    expect(params.get('time_to')).toBe(localDateEndIso('2026-12-27'))
    expect(params.get('cursor')).toBe('next-page')
  })

  it('не передаёт пустые фильтры', () => {
    const params = buildEventListParams(EMPTY_EVENT_FILTERS, bounds)
    expect(params.has('q')).toBe(false)
    expect(params.has('sport_type_id')).toBe(false)
    expect(params.has('access_type')).toBe(false)
    expect(params.has('time_from')).toBe(false)
    expect(params.has('cursor')).toBe(false)
  })
})
