import { getLeaflet, type LeafletLatLng, type LeafletMap } from './leaflet'
import {
  MAP_DEFAULT_ZOOM,
  MAP_MAX_ZOOM,
  MAP_TILE_URL,
} from './mapConfig'

interface CreateEventMapOptions {
  container: HTMLElement
  center: LeafletLatLng
  minZoom: number
}

export function createEventMap({
  container,
  center,
  minZoom,
}: CreateEventMapOptions): LeafletMap {
  const L = getLeaflet()
  const map = L.map(container, {
    center,
    zoom: MAP_DEFAULT_ZOOM,
    minZoom,
    maxZoom: MAP_MAX_ZOOM,
    zoomControl: false,
    doubleClickZoom: false,
    attributionControl: false,
  })
  L.tileLayer(MAP_TILE_URL, {
    maxZoom: MAP_MAX_ZOOM,
  }).addTo(map)
  L.control.zoom({ position: 'topright' }).addTo(map)
  L.control.scale({ imperial: false, position: 'bottomright' }).addTo(map)
  return map
}
