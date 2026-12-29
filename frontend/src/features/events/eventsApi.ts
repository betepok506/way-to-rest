import { ApiError, apiRequest } from '../../shared/api/client'
import { buildEventListParams } from './eventFilters'
import type {
  CreateEventInput,
  Event,
  EventFiltersValues,
  EventPage,
  MapBounds,
  ReverseGeocodeResponse,
  SportType,
  SportTypePage,
} from './types'

function withQuery(path: string, params: URLSearchParams): string {
  const query = params.toString()
  return query ? `${path}?${query}` : path
}

export async function listSportTypes(signal?: AbortSignal): Promise<SportType[]> {
  const items: SportType[] = []
  const seenCursors = new Set<string>()
  let cursor: string | null = null

  for (;;) {
    const params = new URLSearchParams({ limit: '100' })
    if (cursor) {
      params.set('cursor', cursor)
    }
    const page = await apiRequest<SportTypePage>(
      withQuery('/api/v2/sport-types', params),
      { auth: false, signal },
    )
    items.push(...page.items)
    if (!page.has_more || !page.next_cursor || seenCursors.has(page.next_cursor)) {
      return items
    }
    seenCursors.add(page.next_cursor)
    cursor = page.next_cursor
  }
}

export async function streamEventsInBounds(
  filters: EventFiltersValues,
  bounds: MapBounds,
  signal: AbortSignal | undefined,
  onPage: (items: Event[]) => void,
): Promise<void> {
  const seenCursors = new Set<string>()
  let cursor: string | null = null

  for (;;) {
    const params = buildEventListParams(filters, bounds, cursor)
    const page = await apiRequest<EventPage>(
      withQuery('/api/v2/events', params),
      { auth: false, signal },
    )
    onPage(page.items)
    if (!page.has_more || !page.next_cursor || seenCursors.has(page.next_cursor)) {
      return
    }
    seenCursors.add(page.next_cursor)
    cursor = page.next_cursor
  }
}

export function createEvent(input: CreateEventInput): Promise<Event> {
  return apiRequest<Event>('/api/v2/events', {
    method: 'POST',
    body: input,
  })
}

export function reverseGeocode(
  latitude: number,
  longitude: number,
  signal?: AbortSignal,
): Promise<ReverseGeocodeResponse> {
  const params = new URLSearchParams({
    latitude: String(latitude),
    longitude: String(longitude),
  })
  return apiRequest<ReverseGeocodeResponse>(
    `/api/v2/geocoding/reverse?${params.toString()}`,
    { signal },
  )
}

export function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}

export function eventLoadMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'NETWORK_ERROR' || error.status === 0) {
      return 'Не удалось подключиться к серверу. Проверьте соединение.'
    }
    if (error.status === 429) {
      return 'Слишком много запросов. Попробуйте немного позже.'
    }
    if (error.status >= 500) {
      return 'Сервер временно недоступен. Попробуйте позже.'
    }
  }
  return 'Не удалось загрузить события. Попробуйте ещё раз.'
}
