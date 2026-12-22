import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from '../features/auth/AuthProvider'
import { AuthPage } from '../features/auth/AuthPage'
import { GuestOnly } from '../features/auth/GuestOnly'
import { RequireAuth } from '../features/auth/RequireAuth'
import { ProfilePage } from '../features/profile/ProfilePage'
import { LoadingScreen } from '../shared/components/LoadingScreen'
import { ErrorBoundary } from '../shared/components/ErrorBoundary'
import { AppShell } from './AppShell'
import { RouteLogger } from './RouteLogger'

const ProfileEditPage = lazy(() =>
  import('../features/profile/ProfileEditPage').then((module) => ({
    default: module.ProfileEditPage,
  })),
)

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <BrowserRouter>
          <RouteLogger />
          <Routes>
          <Route element={<GuestOnly />}>
            <Route path="/login" element={<AuthPage mode="login" />} />
            <Route path="/register" element={<AuthPage mode="register" />} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route element={<AppShell />}>
              <Route path="/" element={<Navigate to="/profile" replace />} />
              <Route path="/profile" element={<ProfilePage />} />
              <Route
                path="/profile/edit"
                element={
                  <Suspense fallback={<LoadingScreen compact />}>
                    <ProfileEditPage />
                  </Suspense>
                }
              />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ErrorBoundary>
  )
}
