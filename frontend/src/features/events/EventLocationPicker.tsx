import { useEffect, useRef, useState } from 'react'
import { coordinatesFromFields, type Coordinates } from './eventCreateForm'
import {
  getLeaflet,
  type LeafletLatLng,
  type LeafletLayerGroup,
  type LeafletMap,
  type LeafletMouseEvent,
} from './leaflet'
import {
  MAP_INITIAL_CENTER,
  MAP_MARKER_ICON_OPTIONS,
} from './mapConfig'
import { createEventMap } from './mapFactory'

const PICKER_MIN_ZOOM = 4

interface EventLocationPickerProps {
  latitude: string
  longitude: string
  disabled?: boolean
  describedBy?: string
  onSelect: (coordinates: Coordinates) => void
}

export function EventLocationPicker({
  latitude,
  longitude,
  disabled = false,
  describedBy,
  onSelect,
}: EventLocationPickerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<LeafletMap | null>(null)
  const markerLayerRef = useRef<LeafletLayerGroup | null>(null)
  const onSelectRef = useRef(onSelect)
  const disabledRef = useRef(disabled)
  const [initialCenter] = useState<LeafletLatLng>(() => {
    const initial = coordinatesFromFields(latitude, longitude)
    return initial
      ? { lat: initial.latitude, lng: initial.longitude }
      : { lat: MAP_INITIAL_CENTER.lat, lng: MAP_INITIAL_CENTER.lng }
  })

  useEffect(() => {
    onSelectRef.current = onSelect
  }, [onSelect])

  useEffect(() => {
    disabledRef.current = disabled
  }, [disabled])

  useEffect(() => {
    const container = containerRef.current
    if (!container) {
      return
    }
    const map = createEventMap({
      container,
      center: initialCenter,
      minZoom: PICKER_MIN_ZOOM,
    })
    const L = getLeaflet()

    const markerLayer = L.layerGroup().addTo(map)
    const handleMapDoubleClick = (event: LeafletMouseEvent) => {
      if (disabledRef.current) {
        return
      }
      onSelectRef.current({
        latitude: event.latlng.lat,
        longitude: event.latlng.lng,
      })
    }
    map.on('dblclick', handleMapDoubleClick)
    mapRef.current = map
    markerLayerRef.current = markerLayer

    const resizeFrame = window.requestAnimationFrame(() => {
      map.invalidateSize()
    })

    return () => {
      window.cancelAnimationFrame(resizeFrame)
      map.off('dblclick', handleMapDoubleClick)
      map.remove()
      mapRef.current = null
      markerLayerRef.current = null
    }
  }, [initialCenter])

  useEffect(() => {
    const map = mapRef.current
    const markerLayer = markerLayerRef.current
    if (!map || !markerLayer) {
      return
    }
    const coordinates = coordinatesFromFields(latitude, longitude)
    if (!coordinates) {
      // Неполные и невалидные значения не двигают и не убирают маркер.
      return
    }
    const L = getLeaflet()
    markerLayer.clearLayers()
    const center = {
      lat: coordinates.latitude,
      lng: coordinates.longitude,
    }
    const marker = L.marker(center, {
      icon: L.icon(MAP_MARKER_ICON_OPTIONS),
      title: 'Выбранная точка',
      keyboard: true,
    })
    marker.addTo(markerLayer)
    map.setView(center, map.getZoom())
  }, [latitude, longitude])

  return (
    <div
      ref={containerRef}
      className={
        disabled
          ? 'event-location-picker event-location-picker--disabled'
          : 'event-location-picker'
      }
      role="region"
      aria-label="Карта выбора места"
      aria-describedby={describedBy}
      aria-disabled={disabled || undefined}
    />
  )
}
