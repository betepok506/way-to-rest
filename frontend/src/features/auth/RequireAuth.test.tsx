import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { makeAuthValue } from '../../test/authFixtures'
import { AuthContext, type AuthStatus } from './auth-context'
import { RequireAuth } from './RequireAuth'

function LoginProbe() {
  const location = useLocation()
  return <div>login:{JSON.stringify(location.state)}</div>
}

function renderRequireAuth(
  status: AuthStatus,
  initialEntry = '/profile?tab=time',
) {
  const value = makeAuthValue(
    status === 'authenticated'
      ? { status }
      : { status, user: null, profile: null },
  )
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/login" element={<LoginProbe />} />
          <Route element={<RequireAuth />}>
            <Route
              path="/profile"
              element={<div>защищённый профиль</div>}
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('RequireAuth', () => {
  it('перенаправляет гостя на /login, сохраняя путь и query в from', () => {
    renderRequireAuth('unauthenticated')

    expect(screen.getByText(/login:/)).toHaveTextContent(
      JSON.stringify({ from: '/profile?tab=time' }),
    )
    expect(screen.queryByText('защищённый профиль')).not.toBeInTheDocument()
  })

  it('во время loading показывает экран загрузки и не рендерит защищённый экран', () => {
    renderRequireAuth('loading')

    expect(screen.getByText('Загрузка…')).toBeInTheDocument()
    expect(screen.queryByText(/login:/)).not.toBeInTheDocument()
    expect(screen.queryByText('защищённый профиль')).not.toBeInTheDocument()
  })

  it('рендерит защищённый экран для authenticated', () => {
    renderRequireAuth('authenticated')

    expect(screen.getByText('защищённый профиль')).toBeInTheDocument()
  })
})
