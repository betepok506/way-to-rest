import { useEffect, useRef, useState } from 'react'
import {
  getLeaflet,
  type LeafletMap,
} from '../events/leaflet'
import { MAP_MAX_ZOOM, MAP_TILE_URL } from '../events/mapConfig'

interface WorkoutRouteMapProps {
  route: [number, number][]
}

export function WorkoutRouteMap({ route }: WorkoutRouteMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (route.length < 2 || !containerRef.current) {
      return
    }
    let map: LeafletMap | null = null
    try {
      const L = getLeaflet()
      map = L.map(containerRef.current, {
        center: { lat: route[0][0], lng: route[0][1] },
        zoom: 13,
        minZoom: 2,
        maxZoom: MAP_MAX_ZOOM,
        zoomControl: true,
        doubleClickZoom: true,
        attributionControl: false,
      })
      L.tileLayer(MAP_TILE_URL, { maxZoom: MAP_MAX_ZOOM }).addTo(map)
      const line = L.polyline(route, {
        color: '#157a55',
        weight: 4,
        opacity: 0.9,
      }).addTo(map)
      map.fitBounds(line.getBounds(), { padding: [24, 24] })
      L.control.scale({ imperial: false, position: 'bottomright' }).addTo(map)
    } catch {
      setFailed(true)
    }
    return () => {
      map?.remove()
    }
  }, [route])

  if (route.length < 2) {
    return (
      <div className="workout-map-empty" role="status">
        Маршрут не записан: в файле нет GPS-данных.
      </div>
    )
  }
  if (failed) {
    return (
      <div className="workout-map-empty" role="status">
        Не удалось показать карту маршрута.
      </div>
    )
  }
  return (
    <div
      ref={containerRef}
      className="workout-map"
      role="region"
      aria-label="Маршрут тренировки"
    />
  )
}
