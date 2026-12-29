import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../features/auth/auth-context'
import { DefaultAvatar } from '../features/profile/components/DefaultAvatar'
import { LoadingScreen } from '../shared/components/LoadingScreen'
import { clientLogger } from '../shared/logging/clientLogger'
import './app-shell.css'

export function AppShell() {
  const { status, user, isAdmin, logout } = useAuth()
  const location = useLocation()
  const [loggingOut, setLoggingOut] = useState(false)
  const isMap = location.pathname === '/map'
  const isCreate = location.pathname === '/events/new'
  const isRankingsTheme =
    location.pathname === '/ratings' ||
    location.pathname === '/profile' ||
    location.pathname === '/profile/edit' ||
    location.pathname.startsWith('/users/')
  const isWorkoutsTheme =
    location.pathname === '/workouts' || location.pathname === '/workouts/'
  const shellClassName = [
    'app-shell',
    isMap ? 'app-shell--map' : null,
    isCreate ? 'app-shell--create' : null,
    isRankingsTheme ? 'theme-rankings' : null,
    isWorkoutsTheme ? 'theme-workouts' : null,
  ]
    .filter(Boolean)
    .join(' ')

  if (status === 'loading') {
    return <LoadingScreen />
  }

  const handleLogout = async () => {
    clientLogger.info('auth.logout_clicked')
    setLoggingOut(true)
    try {
      await logout()
    } finally {
      setLoggingOut(false)
    }
  }

  const navClassName = ({ isActive }: { isActive: boolean }) =>
    isActive ? 'app-nav-link app-nav-link--active' : 'app-nav-link'

  return (
    <div className={shellClassName}>
      <header className="app-header">
        <div className="app-header-inner">
          <Link to="/map" className="brand" aria-label="WayToRest — карта событий">
            <span className="brand-mark" aria-hidden="true">
              W
            </span>
            <span>WayToRest</span>
          </Link>

          <nav className="app-nav" aria-label="Основная навигация">
            <NavLink to="/map" className={navClassName}>
              Карта
            </NavLink>
            <NavLink to="/ratings" className={navClassName}>
              Рейтинг
            </NavLink>
            <NavLink
              to="/events/new"
              className={({ isActive }) =>
                isActive
                  ? 'app-nav-link app-nav-link--create app-nav-link--active'
                  : 'app-nav-link app-nav-link--create'
              }
            >
              Создать событие
            </NavLink>
            {user ? (
              <NavLink to="/workouts" className={navClassName}>
                Тренировки
              </NavLink>
            ) : null}
            {user ? (
              <NavLink to="/profile" className={navClassName}>
                Профиль
              </NavLink>
            ) : null}
            {isAdmin ? (
              <NavLink to="/admin" className={navClassName}>
                Админка
              </NavLink>
            ) : null}
          </nav>

          {user ? (
            <div className="app-account">
              <span className="avatar avatar--small">
                <DefaultAvatar />
              </span>
              <span className="app-account-name">{user.username}</span>
              <button
                className="app-logout"
                type="button"
                onClick={handleLogout}
                disabled={loggingOut}
              >
                {loggingOut ? 'Выходим…' : 'Выйти'}
              </button>
            </div>
          ) : (
            <div className="app-account">
              <Link to="/login" className="app-login-link">
                Войти
              </Link>
            </div>
          )}
        </div>
      </header>

      <main className={isMap ? 'app-main app-main--map' : 'app-main'}>
        <Outlet />
      </main>
    </div>
  )
}
