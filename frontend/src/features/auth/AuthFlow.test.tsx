import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
} from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { tokenStorage, type TokenPair } from '../../shared/auth/tokenStorage'
import { makeProfile, makeUser } from '../../test/authFixtures'
import { ProfilePage } from '../profile/ProfilePage'
import { AuthProvider } from './AuthProvider'
import { GuestOnly } from './GuestOnly'
import { LoginForm } from './LoginForm'
import { RequireAuth } from './RequireAuth'
import { authApi } from './authApi'

vi.mock('./authApi', () => ({
  authApi: {
    register: vi.fn(),
    login: vi.fn(),
    me: vi.fn(),
    logout: vi.fn(),
    updateProfile: vi.fn(),
  },
}))

const mockedApi = vi.mocked(authApi)

const tokens: TokenPair = {
  access_token: 'access-1',
  refresh_token: 'refresh-1',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

function LocationProbe({ label }: { label: string }) {
  const location = useLocation()
  return (
    <div>
      {label}:{location.pathname}
      {location.search}
    </div>
  )
}

function renderFlow(initialEntry: string) {
  render(
    <AuthProvider>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route element={<GuestOnly />}>
            <Route path="/login" element={<LoginForm />} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route path="/profile" element={<ProfilePage />} />
            <Route
              path="/events/new"
              element={<LocationProbe label="event" />}
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

describe('возврат на защищённый маршрут после входа', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    tokenStorage.clear()
    window.sessionStorage.clear()
    window.localStorage.clear()
  })

  it('гость входит с клавиатуры и возвращается на исходный путь с query', async () => {
    const user = userEvent.setup()
    mockedApi.login.mockResolvedValue(tokens)
    mockedApi.me.mockResolvedValue({
      user: makeUser(),
      profile: makeProfile(),
      is_admin: false,
    })

    renderFlow('/events/new?from=menu')

    const loginInput = screen.getByLabelText('Логин или email')
    await waitFor(() => expect(loginInput).toHaveFocus())
    await user.keyboard('runner_ivan')
    await user.tab()
    expect(screen.getByLabelText('Пароль')).toHaveFocus()
    await user.keyboard('Secret123{Enter}')

    await waitFor(() =>
      expect(
        screen.getByText('event:/events/new?from=menu'),
      ).toBeInTheDocument(),
    )
    expect(screen.queryByLabelText('Логин или email')).not.toBeInTheDocument()
    expect(mockedApi.login).toHaveBeenCalledWith({
      login: 'runner_ivan',
      password: 'Secret123',
    })
    expect(mockedApi.me).toHaveBeenCalledTimes(1)
    expect(tokenStorage.get()).toEqual(tokens)
    expect(window.localStorage.length).toBe(0)
  })
})
