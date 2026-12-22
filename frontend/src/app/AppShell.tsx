import { useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../features/auth/auth-context'
import { DefaultAvatar } from '../features/profile/components/DefaultAvatar'
import { clientLogger } from '../shared/logging/clientLogger'
import './app-shell.css'

export function AppShell() {
  const { user, logout } = useAuth()
  const [loggingOut, setLoggingOut] = useState(false)

  if (!user) {
    return null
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
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header-inner">
          <Link to="/profile" className="brand" aria-label="WayToRest — профиль">
            <span className="brand-mark" aria-hidden="true">
              W
            </span>
            <span>WayToRest</span>
          </Link>

          <nav className="app-nav" aria-label="Основная навигация">
            <NavLink to="/profile" className={navClassName}>
              Профиль
            </NavLink>
          </nav>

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
        </div>
      </header>

      <main className="app-main">
        <Outlet />
      </main>
    </div>
  )
}
