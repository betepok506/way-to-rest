import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from '../features/auth/AuthProvider'
import { AuthPage } from '../features/auth/AuthPage'
import { GuestOnly } from '../features/auth/GuestOnly'
import { RequireAuth } from '../features/auth/RequireAuth'
import { EventMapPage } from '../features/events/EventMapPage'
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

const EventCreatePage = lazy(() =>
  import('../features/events/EventCreatePage').then((module) => ({
    default: module.EventCreatePage,
  })),
)

const WorkoutsPage = lazy(() =>
  import('../features/workouts/WorkoutsPage').then((module) => ({
    default: module.WorkoutsPage,
  })),
)

const ImportWorkoutPage = lazy(() =>
  import('../features/workouts/ImportWorkoutPage').then((module) => ({
    default: module.ImportWorkoutPage,
  })),
)

const WorkoutDetailPage = lazy(() =>
  import('../features/workouts/WorkoutDetailPage').then((module) => ({
    default: module.WorkoutDetailPage,
  })),
)

const LeaderboardPage = lazy(() =>
  import('../features/rankings/LeaderboardPage').then((module) => ({
    default: module.LeaderboardPage,
  })),
)

const PublicProfilePage = lazy(() =>
  import('../features/profile/PublicProfilePage').then((module) => ({
    default: module.PublicProfilePage,
  })),
)

const AdminPage = lazy(() =>
  import('../features/admin/AdminPage').then((module) => ({
    default: module.AdminPage,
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
            <Route element={<AppShell />}>
              <Route path="/map" element={<EventMapPage />} />
              <Route
                path="/ratings"
                element={
                  <Suspense fallback={<LoadingScreen compact />}>
                    <LeaderboardPage />
                  </Suspense>
                }
              />
              <Route
                path="/users/:username"
                element={
                  <Suspense fallback={<LoadingScreen compact />}>
                    <PublicProfilePage />
                  </Suspense>
                }
              />
              <Route element={<RequireAuth />}>
                <Route path="/" element={<Navigate to="/profile" replace />} />
                <Route
                  path="/events/new"
                  element={
                    <Suspense fallback={<LoadingScreen compact />}>
                      <EventCreatePage />
                    </Suspense>
                  }
                />
                <Route
                  path="/workouts"
                  element={
                    <Suspense fallback={<LoadingScreen compact />}>
                      <WorkoutsPage />
                    </Suspense>
                  }
                />
                <Route
                  path="/workouts/import"
                  element={
                    <Suspense fallback={<LoadingScreen compact />}>
                      <ImportWorkoutPage />
                    </Suspense>
                  }
                />
                <Route
                  path="/workouts/:workoutId"
                  element={
                    <Suspense fallback={<LoadingScreen compact />}>
                      <WorkoutDetailPage />
                    </Suspense>
                  }
                />
                <Route path="/profile" element={<ProfilePage />} />
                <Route
                  path="/admin"
                  element={
                    <Suspense fallback={<LoadingScreen compact />}>
                      <AdminPage />
                    </Suspense>
                  }
                />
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
            <Route path="*" element={<Navigate to="/map" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ErrorBoundary>
  )
}
