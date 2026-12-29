export interface LeafletLatLng {
  lat: number
  lng: number
}

export interface LeafletMouseEvent {
  latlng: LeafletLatLng
}

export interface LeafletBounds {
  getSouth(): number
  getWest(): number
  getNorth(): number
  getEast(): number
}

export interface LeafletLatLngBounds {
  getSouth(): number
  getWest(): number
  getNorth(): number
  getEast(): number
}

export interface LeafletMap {
  getBounds(): LeafletBounds
  getZoom(): number
  setView(center: LeafletLatLng, zoom: number): LeafletMap
  panTo(center: LeafletLatLng): LeafletMap
  fitBounds(
    bounds: LeafletLatLngBounds,
    options?: { padding?: [number, number] },
  ): LeafletMap
  invalidateSize(): void
  on(event: 'moveend', handler: () => void): void
  on(event: 'click', handler: (event: LeafletMouseEvent) => void): void
  on(event: 'dblclick', handler: (event: LeafletMouseEvent) => void): void
  off(event: 'moveend', handler: () => void): void
  off(event: 'click', handler: (event: LeafletMouseEvent) => void): void
  off(event: 'dblclick', handler: (event: LeafletMouseEvent) => void): void
  remove(): void
}

export interface LeafletLayerGroup {
  addTo(map: LeafletMap): LeafletLayerGroup
  clearLayers(): void
}

export interface LeafletMarker {
  addTo(layer: LeafletLayerGroup): LeafletMarker
  bindPopup(content: HTMLElement): LeafletMarker
  on(event: 'click', handler: () => void): LeafletMarker
  openPopup(): LeafletMarker
}

export interface LeafletPolyline {
  addTo(target: LeafletMap | LeafletLayerGroup): LeafletPolyline
  getBounds(): LeafletLatLngBounds
  remove(): LeafletPolyline
}

interface LeafletTileLayer {
  addTo(map: LeafletMap): unknown
}

interface LeafletControl {
  addTo(map: LeafletMap): unknown
}

type LeafletControlPosition =
  | 'topleft'
  | 'topright'
  | 'bottomleft'
  | 'bottomright'

interface LeafletIcon {
  readonly __leafletIcon: true
}

export interface LeafletNamespace {
  map(
    element: HTMLElement,
    options: {
      center: LeafletLatLng
      zoom: number
      minZoom: number
      maxZoom: number
      zoomControl: boolean
      doubleClickZoom: boolean
      attributionControl: boolean
    },
  ): LeafletMap
  marker(
    latlng: LeafletLatLng,
    options: {
      icon: LeafletIcon
      title: string
      keyboard: boolean
    },
  ): LeafletMarker
  tileLayer(
    url: string,
    options: { maxZoom: number },
  ): LeafletTileLayer
  icon(options: {
    iconUrl: string
    iconSize: [number, number]
    iconAnchor: [number, number]
    popupAnchor: [number, number]
  }): LeafletIcon
  layerGroup(): LeafletLayerGroup
  polyline(
    latlngs: [number, number][],
    options: { color: string; weight: number; opacity: number },
  ): LeafletPolyline
  control: {
    scale(options: {
      imperial: boolean
      position?: LeafletControlPosition
    }): LeafletControl
    zoom(options: { position?: LeafletControlPosition }): LeafletControl
  }
}

declare global {
  interface Window {
    L?: LeafletNamespace
  }
}

export function getLeaflet(): LeafletNamespace {
  const leaflet = window.L
  if (!leaflet) {
    throw new Error('Leaflet не загружен. Проверьте /vendor/leaflet/leaflet-src.js')
  }
  return leaflet
}
