import { describe, expect, it } from 'vitest'
import {
  accessTypeLabel,
  formatDistance,
  formatEventDateRange,
  formatParticipants,
  formatShortEventAddress,
  getEventPlaceName,
} from './eventFormat'
import type { Event } from './types'

function makeEvent(overrides: Partial<Event> = {}): Event {
  return {
    id: 'event-1',
    author_id: 'author-1',
    author_username: 'runner_ivan',
    name: 'Утренняя пробежка',
    description: 'Лёгкий бег в парке',
    sport_type_id: 'sport-1',
    sport_type_code: 'ATHLETICS',
    sport_type_name: 'Лёгкая атлетика и бег',
    access_type: 'OPEN',
    starts_at: '2026-12-26T09:00:00Z',
    ends_at: '2026-12-26T11:00:00Z',
    time_zone: 'Europe/Moscow',
    place_name: 'Парк Горького',
    address: 'Москва, Крымский Вал, 9',
    latitude: 55.7296,
    longitude: 37.601,
    equipment: null,
    restrictions: null,
    max_participants: 10,
    participants_count: 4,
    distance_km: 2.35,
    created_at: '2026-12-20T09:00:00Z',
    updated_at: '2026-12-20T09:00:00Z',
    community_id: null,
    community_name: null,
    ...overrides,
  }
}

describe('eventFormat', () => {
  it('показывает время события в его часовом поясе', () => {
    const text = formatEventDateRange(makeEvent())
    expect(text).toContain('26 декабря')
    expect(text).toContain('12:00–14:00')
  })

  it('показывает даты окончания для события через полночь', () => {
    const text = formatEventDateRange(
      makeEvent({
        starts_at: '2026-12-26T20:00:00Z',
        ends_at: '2026-12-27T01:00:00Z',
      }),
    )
    expect(text).toContain('26 декабря')
    expect(text).toContain('27 декабря')
  })

  it('нормализует название места и участников', () => {
    expect(getEventPlaceName(makeEvent())).toBe('Парк Горького')
    expect(
      getEventPlaceName(makeEvent({ place_name: '  Парк Горького  ' })),
    ).toBe('Парк Горького')
    expect(getEventPlaceName(makeEvent({ place_name: '   ' }))).toBeNull()
    expect(formatParticipants(makeEvent())).toBe('4 / 10 участников')
    expect(
      formatParticipants(makeEvent({ max_participants: null })),
    ).toBe('4 участников')
  })

  it('сокращает адрес без города и региона', () => {
    const fullAddress =
      '23, улица Льва Толстого, Ленинский район, Саранск, ' +
      'городской округ Саранск, Мордовия, ' +
      'Приволжский федеральный округ, ' +
      '430005, Россия'
    expect(
      formatShortEventAddress(makeEvent({ address: fullAddress })),
    ).toBe('23, улица Льва Толстого, Ленинский район')
    expect(
      formatShortEventAddress(
        makeEvent({
          address:
            'улица Богдана Хмельницкого, Саранск, ' +
            'Мордовия, Россия',
        }),
      ),
    ).toBe('улица Богдана Хмельницкого')
    expect(
      formatShortEventAddress(
        makeEvent({ address: 'Саранск, Советская улица, 1' }),
      ),
    ).toBe('Советская улица, 1')
    expect(
      formatShortEventAddress(
        makeEvent({ address: 'Москва, Крымский Вал, 9' }),
      ),
    ).toBe('Крымский Вал, 9')
    expect(
      formatShortEventAddress(
        makeEvent({ address: 'Ленинский район, Саранск' }),
      ),
    ).toBe('Ленинский район')
    expect(
      formatShortEventAddress(
        makeEvent({
          address: 'улица Ленина, Саранск, Мордовия, Россия',
        }),
      ),
    ).toBe('улица Ленина')
    expect(formatShortEventAddress(makeEvent({ address: '   ' }))).toBe(
      'Адрес не указан',
    )
  })

  it('форматирует расстояние и тип доступности', () => {
    expect(formatDistance(makeEvent())).toBe('2.4 км')
    expect(formatDistance(makeEvent({ distance_km: null }))).toBeNull()
    expect(accessTypeLabel(makeEvent())).toBe('Открыто')
    expect(accessTypeLabel(makeEvent({ access_type: 'COMPETITION' }))).toBe(
      'Соревнование',
    )
  })
})
