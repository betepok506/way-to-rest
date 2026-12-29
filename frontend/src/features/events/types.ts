export type AccessType =
  | 'OPEN'
  | 'REGISTRATION'
  | 'COMPETITION'
  | 'PARTNER_SEARCH'

export const ACCESS_TYPE_LABELS: Record<AccessType, string> = {
  OPEN: 'Открыто',
  REGISTRATION: 'По записи',
  COMPETITION: 'Соревнование',
  PARTNER_SEARCH: 'Поиск партнёра',
}

export interface SportType {
  id: string
  code: string
  name: string
  sort_order: number
}

export interface SportTypePage {
  items: SportType[]
  next_cursor: string | null
  has_more: boolean
}

export interface Event {
  id: string
  author_id: string
  author_username: string
  name: string
  description: string
  sport_type_id: string
  sport_type_code: string
  sport_type_name: string
  access_type: AccessType
  starts_at: string
  ends_at: string
  time_zone: string | null
  place_name: string | null
  address: string
  latitude: number
  longitude: number
  equipment: string | null
  restrictions: string | null
  max_participants: number | null
  participants_count: number
  distance_km: number | null
  created_at: string
  updated_at: string
  community_id: string | null
  community_name: string | null
}

export interface EventPage {
  items: Event[]
  next_cursor: string | null
  has_more: boolean
}

export interface ReverseGeocodeResponse {
  address: string
}

export interface CreateEventInput {
  name: string
  description: string
  sport_type_id: string
  access_type: AccessType
  starts_at: string
  ends_at: string
  time_zone: string | null
  place_name: string | null
  address: string
  latitude: number
  longitude: number
  equipment: string | null
  restrictions: string | null
  max_participants: number | null
}

export interface EventFiltersValues {
  q: string
  sportTypeId: string
  accessType: '' | AccessType
  timeFrom: string
  timeTo: string
}

export type EventFiltersErrors = Partial<Record<keyof EventFiltersValues, string>>

export interface MapBounds {
  minLatitude: number
  minLongitude: number
  maxLatitude: number
  maxLongitude: number
}

export interface EventMapFocus {
  eventId: string
  latitude: number
  longitude: number
}
