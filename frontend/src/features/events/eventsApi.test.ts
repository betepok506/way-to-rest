import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiRequest } from '../../shared/api/client'
import { EMPTY_EVENT_FILTERS } from './eventFilters'
import {
  createEvent,
  eventLoadMessage,
  isAbortError,
  listSportTypes,
  reverseGeocode,
  streamEventsInBounds,
} from './eventsApi'
import type { Event } from './types'

vi.mock('../../shared/api/client', async (importOriginal) => {
  const actual =
    await importOriginal<typeof import('../../shared/api/client')>()
  return { ...actual, apiRequest: vi.fn() }
})

const mockedApiRequest = vi.mocked(apiRequest)

const bounds = {
  minLatitude: 55.5,
  minLongitude: 37.3,
  maxLatitude: 56,
  maxLongitude: 37.9,
}

function makeEvent(id: string): Event {
  return {
    id,
    author_id: 'author',
    author_username: 'runner',
    name: `Событие ${id}`,
    description: 'Описание',
    sport_type_id: 'sport',
    sport_type_code: 'ATHLETICS',
    sport_type_name: 'Бег',
    access_type: 'OPEN',
    starts_at: '2026-12-26T09:00:00Z',
    ends_at: '2026-12-26T10:00:00Z',
    time_zone: 'Europe/Moscow',
    place_name: 'Парк',
    address: 'Адрес',
    latitude: 55.75,
    longitude: 37.61,
    equipment: null,
    restrictions: null,
    max_participants: null,
    participants_count: 0,
    distance_km: null,
    created_at: '2026-12-20T09:00:00Z',
    updated_at: '2026-12-20T09:00:00Z',
    community_id: null,
    community_name: null,
  }
}

function requestParams(callIndex = 0): URLSearchParams {
  const path = String(mockedApiRequest.mock.calls[callIndex][0])
  return new URL(path, 'http://localhost').searchParams
}

describe('eventsApi', () => {
  beforeEach(() => {
    mockedApiRequest.mockReset()
  })

  it('загружает все страницы bbox постранично', async () => {
    mockedApiRequest
      .mockResolvedValueOnce({
        items: [makeEvent('1')],
        next_cursor: 'page-2',
        has_more: true,
      })
      .mockResolvedValueOnce({
        items: [makeEvent('2')],
        next_cursor: null,
        has_more: false,
      })
    const controller = new AbortController()
    const pages: string[][] = []

    await streamEventsInBounds(
      { ...EMPTY_EVENT_FILTERS, q: 'бег' },
      bounds,
      controller.signal,
      (items) => pages.push(items.map((event) => event.id)),
    )

    expect(pages).toEqual([['1'], ['2']])
    expect(mockedApiRequest).toHaveBeenCalledTimes(2)
    expect(requestParams(0).get('q')).toBe('бег')
    expect(requestParams(0).get('limit')).toBe('100')
    expect(requestParams(0).get('min_latitude')).toBe('55.5')
    expect(requestParams(1).get('cursor')).toBe('page-2')
    expect(mockedApiRequest.mock.calls[0][1]).toMatchObject({
      auth: false,
      signal: controller.signal,
    })
  })

  it('останавливается, если has_more без next_cursor', async () => {
    mockedApiRequest.mockResolvedValueOnce({
      items: [makeEvent('1')],
      next_cursor: null,
      has_more: true,
    })
    const pages: string[][] = []

    await streamEventsInBounds(
      EMPTY_EVENT_FILTERS,
      bounds,
      undefined,
      (items) => pages.push(items.map((event) => event.id)),
    )
    expect(pages).toEqual([['1']])
    expect(mockedApiRequest).toHaveBeenCalledTimes(1)
  })

  it('загружает все страницы справочника видов спорта', async () => {
    mockedApiRequest
      .mockResolvedValueOnce({
        items: [{ id: '1', code: 'RUN', name: 'Бег', sort_order: 1 }],
        next_cursor: 'next',
        has_more: true,
      })
      .mockResolvedValueOnce({
        items: [{ id: '2', code: 'GYM', name: 'Зал', sort_order: 2 }],
        next_cursor: null,
        has_more: false,
      })

    const items = await listSportTypes()
    expect(items.map((item) => item.id)).toEqual(['1', '2'])
    expect(requestParams(0).get('limit')).toBe('100')
    expect(requestParams(1).get('cursor')).toBe('next')
    expect(mockedApiRequest.mock.calls[0][1]).toMatchObject({ auth: false })
  })

  it('создаёт событие через POST', async () => {
    const created = makeEvent('created')
    mockedApiRequest.mockResolvedValueOnce(created)
    const input = {
      name: 'Пробежка',
      description: 'Описание',
      sport_type_id: 'sport',
      access_type: 'OPEN' as const,
      starts_at: '2026-12-26T09:00:00.000Z',
      ends_at: '2026-12-26T10:00:00.000Z',
      time_zone: 'Europe/Moscow',
      place_name: null,
      address: 'Адрес',
      latitude: 54.187558,
      longitude: 45.177761,
      equipment: null,
      restrictions: null,
      max_participants: null,
    }

    await expect(createEvent(input)).resolves.toBe(created)
    expect(mockedApiRequest).toHaveBeenCalledWith('/api/v2/events', {
      method: 'POST',
      body: input,
    })
  })

  it('запрашивает адрес по координатам', async () => {
    mockedApiRequest.mockResolvedValueOnce({ address: 'Саранск, Мордовия' })
    const controller = new AbortController()

    await expect(
      reverseGeocode(54.187558, 45.177761, controller.signal),
    ).resolves.toEqual({ address: 'Саранск, Мордовия' })
    expect(mockedApiRequest).toHaveBeenCalledWith(
      '/api/v2/geocoding/reverse?latitude=54.187558&longitude=45.177761',
      { signal: controller.signal },
    )
  })

  it('распознаёт отмену запроса и не раскрывает сырые ошибки', () => {
    expect(isAbortError({ name: 'AbortError' })).toBe(true)
    expect(isAbortError(new Error('other'))).toBe(false)
    expect(
      eventLoadMessage(
        new ApiError({ status: 429, code: 'RATE_LIMIT_EXCEEDED', message: 'raw' }),
      ),
    ).toContain('Слишком много запросов')
    expect(
      eventLoadMessage(
        new ApiError({ status: 500, code: 'INTERNAL_ERROR', message: 'SQL' }),
      ),
    ).not.toContain('SQL')
  })
})
