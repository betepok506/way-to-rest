import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { makeAuthValue } from '../../test/authFixtures'
import { AuthContext, type AuthStatus } from './auth-context'
import { GuestOnly } from './GuestOnly'

function LocationProbe({ label }: { label: string }) {
  const location = useLocation()
  return (
    <div>
      {label}:{location.pathname}
      {location.search}
    </div>
  )
}

function renderGuestOnly(
  status: AuthStatus,
  state?: Record<string, unknown>,
) {
  const entry = state
    ? { pathname: '/login', state }
    : { pathname: '/login' }
  const value = makeAuthValue(
    status === 'authenticated'
      ? { status }
      : { status, user: null, profile: null },
  )
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route element={<GuestOnly />}>
            <Route path="/login" element={<div>форма входа</div>} />
          </Route>
          <Route path="/profile" element={<LocationProbe label="profile" />} />
          <Route
            path="/events/new"
            element={<LocationProbe label="event" />}
          />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('GuestOnly', () => {
  it('перенаправляет вошедшего пользователя на безопасный from', () => {
    renderGuestOnly('authenticated', { from: '/events/new?from=menu' })

    expect(screen.getByText('event:/events/new?from=menu')).toBeInTheDocument()
    expect(screen.queryByText('форма входа')).not.toBeInTheDocument()
  })

  it('перенаправляет вошедшего пользователя на /profile без from', () => {
    renderGuestOnly('authenticated')

    expect(screen.getByText('profile:/profile')).toBeInTheDocument()
    expect(screen.queryByText('форма входа')).not.toBeInTheDocument()
  })

  it.each(['//evil.example/x', 'https://evil.example', 'javascript:alert(1)'])(
    'игнорирует небезопасный from %s',
    (from) => {
      renderGuestOnly('authenticated', { from })

      expect(screen.getByText('profile:/profile')).toBeInTheDocument()
      expect(screen.queryByText(/evil/)).not.toBeInTheDocument()
    },
  )

  it('показывает форму гостю', () => {
    renderGuestOnly('unauthenticated')

    expect(screen.getByText('форма входа')).toBeInTheDocument()
    expect(screen.queryByText(/profile:/)).not.toBeInTheDocument()
  })

  it('во время loading показывает экран загрузки', () => {
    renderGuestOnly('loading')

    expect(screen.getByText('Загрузка…')).toBeInTheDocument()
    expect(screen.queryByText('форма входа')).not.toBeInTheDocument()
  })
})
