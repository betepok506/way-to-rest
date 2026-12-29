import type { Event, EventMapFocus } from './types'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function buildEventMapFocus(
  event: Pick<Event, 'id' | 'latitude' | 'longitude'>,
): EventMapFocus {
  return {
    eventId: event.id,
    latitude: event.latitude,
    longitude: event.longitude,
  }
}

export function readEventMapFocus(state: unknown): EventMapFocus | null {
  if (!isRecord(state) || !isRecord(state.eventFocus)) {
    return null
  }
  const focus = state.eventFocus
  if (
    typeof focus.eventId !== 'string' ||
    focus.eventId.length === 0 ||
    typeof focus.latitude !== 'number' ||
    typeof focus.longitude !== 'number' ||
    !Number.isFinite(focus.latitude) ||
    !Number.isFinite(focus.longitude) ||
    focus.latitude < -90 ||
    focus.latitude > 90 ||
    focus.longitude < -180 ||
    focus.longitude > 180
  ) {
    return null
  }
  return {
    eventId: focus.eventId,
    latitude: focus.latitude,
    longitude: focus.longitude,
  }
}
