import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { LoadingScreen } from '../../shared/components/LoadingScreen'
import { useAuth } from './auth-context'

interface LocationState {
  from?: unknown
}

function redirectTarget(state: unknown): string {
  if (typeof state === 'object' && state !== null) {
    const from = (state as LocationState).from
    if (typeof from === 'string' && from.startsWith('/') && !from.startsWith('//')) {
      return from
    }
  }
  return '/profile'
}

export function GuestOnly() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <LoadingScreen />
  }
  if (status === 'authenticated') {
    return <Navigate to={redirectTarget(location.state)} replace />
  }
  return <Outlet />
}
