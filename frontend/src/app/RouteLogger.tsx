import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { clientLogger } from '../shared/logging/clientLogger'

const KNOWN_ROUTES = new Set([
  '/',
  '/login',
  '/register',
  '/profile',
  '/profile/edit',
])

export function RouteLogger() {
  const location = useLocation()

  useEffect(() => {
    const path = KNOWN_ROUTES.has(location.pathname) ? location.pathname : 'unknown'
    clientLogger.info('navigation.route_viewed', { path })
  }, [location.pathname])

  return null
}
