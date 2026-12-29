import { useEffect, useRef, useState } from 'react'
import {
  accessTypeLabel,
  formatEventDateRange,
  formatParticipants,
  formatShortEventAddress,
  getEventPlaceName,
} from './eventFormat'
import {
  getLeaflet,
  type LeafletLayerGroup,
  type LeafletLatLng,
  type LeafletMap,
  type LeafletMarker,
  type LeafletMouseEvent,
} from './leaflet'
import {
  MAP_INITIAL_CENTER,
  MAP_MARKER_ICON_OPTIONS,
  MAP_MIN_ZOOM,
} from './mapConfig'
import { createEventMap } from './mapFactory'
import type { Event, MapBounds } from './types'

function popupContent(event: Event): HTMLElement {
  const root = document.createElement('article')
  root.className = 'map-popup'

  const title = document.createElement('strong')
  title.textContent = event.name
  root.append(title)

  const meta = document.createElement('span')
  meta.textContent = `${event.sport_type_name} · ${accessTypeLabel(event)}`
  root.append(meta)

  const time = document.createElement('span')
  time.textContent = formatEventDateRange(event)
  root.append(time)

  const placeName = getEventPlaceName(event)
  if (placeName) {
    const place = document.createElement('span')
    place.textContent = placeName
    root.append(place)
  }

  const address = document.createElement('span')
  address.textContent = formatShortEventAddress(event)
  root.append(address)

  const participants = document.createElement('span')
  participants.textContent = formatParticipants(event)
  root.append(participants)

  return root
}

function draftPopupContent(createAt: () => void): HTMLElement {
  const root = document.createElement('div')
  root.className = 'map-draft-popup'

  const title = document.createElement('strong')
  title.textContent = 'Новое событие'
  root.append(title)

  const hint = document.createElement('span')
  hint.textContent = 'Точка выбрана на карте.'
  root.append(hint)

  const button = document.createElement('button')
  button.type = 'button'
  button.textContent = 'Создать событие здесь'
  button.addEventListener('click', (clickEvent) => {
    clickEvent.preventDefault()
    clickEvent.stopPropagation()
    createAt()
  })
  root.append(button)

  root.addEventListener('click', (clickEvent) => clickEvent.stopPropagation())
  return root
}

interface EventMapProps {
  events: Event[]
  selectedEventId: string | null
  initialCenter?: LeafletLatLng | null
  onSelect: (eventId: string) => void
  onBoundsChange: (bounds: MapBounds) => void
  onCreateAt: (point: LeafletLatLng) => void
}

export function EventMap({
  events,
  selectedEventId,
  initialCenter = null,
  onSelect,
  onBoundsChange,
  onCreateAt,
}: EventMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<LeafletMap | null>(null)
  const markerLayerRef = useRef<LeafletLayerGroup | null>(null)
  const draftLayerRef = useRef<LeafletLayerGroup | null>(null)
  const markersRef = useRef<Map<string, LeafletMarker>>(new Map())
  const eventsRef = useRef(events)
  const onSelectRef = useRef(onSelect)
  const onBoundsChangeRef = useRef(onBoundsChange)
  const onCreateAtRef = useRef(onCreateAt)
  const initialCenterRef = useRef<LeafletLatLng>(
    initialCenter ?? MAP_INITIAL_CENTER,
  )
  const [draftPoint, setDraftPoint] = useState<LeafletLatLng | null>(null)

  useEffect(() => {
    onSelectRef.current = onSelect
    onBoundsChangeRef.current = onBoundsChange
    onCreateAtRef.current = onCreateAt
  }, [onSelect, onBoundsChange, onCreateAt])

  useEffect(() => {
    eventsRef.current = events
  }, [events])

  useEffect(() => {
    const container = containerRef.current
    if (!container) {
      return
    }

    const map = createEventMap({
      container,
      center: initialCenterRef.current,
      minZoom: MAP_MIN_ZOOM,
    })
    const L = getLeaflet()

    const markerLayer = L.layerGroup().addTo(map)
    const draftLayer = L.layerGroup().addTo(map)
    const markers = markersRef.current
    mapRef.current = map
    markerLayerRef.current = markerLayer
    draftLayerRef.current = draftLayer

    const emitBounds = () => {
      const bounds = map.getBounds()
      onBoundsChangeRef.current({
        minLatitude: bounds.getSouth(),
        minLongitude: bounds.getWest(),
        maxLatitude: bounds.getNorth(),
        maxLongitude: bounds.getEast(),
      })
    }
    map.on('moveend', emitBounds)
    const handleMapDoubleClick = (event: LeafletMouseEvent) => {
      setDraftPoint({ lat: event.latlng.lat, lng: event.latlng.lng })
    }
    map.on('dblclick', handleMapDoubleClick)

    const resizeFrame = window.requestAnimationFrame(() => {
      map.invalidateSize()
      emitBounds()
    })

    return () => {
      window.cancelAnimationFrame(resizeFrame)
      map.off('moveend', emitBounds)
      map.off('dblclick', handleMapDoubleClick)
      map.remove()
      mapRef.current = null
      markerLayerRef.current = null
      draftLayerRef.current = null
      markers.clear()
    }
  }, [])

  useEffect(() => {
    const markerLayer = markerLayerRef.current
    if (!markerLayer) {
      return
    }
    const L = getLeaflet()
    const icon = L.icon(MAP_MARKER_ICON_OPTIONS)
    markerLayer.clearLayers()
    markersRef.current.clear()

    for (const event of events) {
      const marker = L.marker(
        { lat: event.latitude, lng: event.longitude },
        {
          icon,
          title: event.name,
          keyboard: true,
        },
      )
      marker.bindPopup(popupContent(event))
      marker.on('click', () => {
        setDraftPoint(null)
        onSelectRef.current(event.id)
      })
      marker.addTo(markerLayer)
      markersRef.current.set(event.id, marker)
      if (event.id === selectedEventId) {
        marker.openPopup()
      }
    }
  }, [events, selectedEventId])

  useEffect(() => {
    const map = mapRef.current
    const draftLayer = draftLayerRef.current
    if (!map || !draftLayer) {
      return
    }
    draftLayer.clearLayers()
    if (!draftPoint) {
      return
    }
    const L = getLeaflet()
    const marker = L.marker(draftPoint, {
      icon: L.icon(MAP_MARKER_ICON_OPTIONS),
      title: 'Новая точка события',
      keyboard: true,
    })
    marker.bindPopup(draftPopupContent(() => onCreateAtRef.current(draftPoint)))
    marker.addTo(draftLayer)
    marker.openPopup()
  }, [draftPoint])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !selectedEventId) {
      return
    }
    const event = eventsRef.current.find((item) => item.id === selectedEventId)
    const marker = markersRef.current.get(selectedEventId)
    if (!event || !marker) {
      return
    }
    if (map.getZoom() < 12) {
      map.setView({ lat: event.latitude, lng: event.longitude }, 14)
    } else {
      map.panTo({ lat: event.latitude, lng: event.longitude })
    }
    marker.openPopup()
  }, [selectedEventId])

  return (
    <div
      ref={containerRef}
      className="event-map"
      role="region"
      aria-label="Карта событий"
    />
  )
}
