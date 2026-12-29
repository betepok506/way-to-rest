import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { clientLogger } from '../shared/logging/clientLogger'

const KNOWN_ROUTES = new Set([
  '/',
  '/login',
  '/register',
  '/map',
  '/ratings',
  '/admin',
  '/events/new',
  '/profile',
  '/profile/edit',
  '/workouts',
  '/workouts/import',
])

function safePath(pathname: string): string {
  if (KNOWN_ROUTES.has(pathname)) {
    return pathname
  }
  if (/^\/users\/[^/]+$/.test(pathname)) {
    return '/users/:username'
  }
  if (/^\/workouts\/[^/]+$/.test(pathname)) {
    return '/workouts/:workoutId'
  }
  return 'unknown'
}

export function RouteLogger() {
  const location = useLocation()

  useEffect(() => {
    const path = safePath(location.pathname)
    clientLogger.info('navigation.route_viewed', { path })
  }, [location.pathname])

  return null
}
