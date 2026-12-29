import type { LeafletLatLng } from './leaflet'

export const MAP_INITIAL_CENTER: LeafletLatLng = {
  lat: 54.187558,
  lng: 45.177761,
}
export const MAP_DEFAULT_ZOOM = 14
export const MAP_MIN_ZOOM = 9
export const MAP_MAX_ZOOM = 18
export const MAP_MARKER_ICON_URL = '/vendor/leaflet/marker-red.png'
export const MAP_TILE_URL =
  import.meta.env.VITE_MAP_TILE_URL ??
  'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'
export const MAP_MARKER_ICON_OPTIONS = {
  iconUrl: MAP_MARKER_ICON_URL,
  iconSize: [48, 48] as [number, number],
  iconAnchor: [24, 48] as [number, number],
  popupAnchor: [0, -44] as [number, number],
}
