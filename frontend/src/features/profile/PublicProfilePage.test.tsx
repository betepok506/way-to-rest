import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { makeAuthValue, makeUser } from '../../test/authFixtures'
import { AuthContext } from '../auth/auth-context'
import { PublicProfilePage } from './PublicProfilePage'
import { getPublicProfile, type PublicProfile } from './publicProfileApi'

vi.mock('./publicProfileApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./publicProfileApi')>()
  return {
    ...actual,
    getPublicProfile: vi.fn(),
  }
})

vi.mock('../rankings/RatingPanel', () => ({
  RatingPanel: () => <div data-testid="rating-panel" />,
}))

const mockedGet = vi.mocked(getPublicProfile)

const profile: PublicProfile = {
  id: 'user-1',
  username: 'runner_ivan',
  country: 'Россия',
  region: 'Московская область',
  republic: null,
  city: 'Москва',
  first_name: 'Иван',
  last_name: 'Иванов',
  middle_name: 'Иванович',
  full_name: 'Иванов Иван Иванович',
  category: { code: 'KMS', name: 'КМС' },
}

function renderPage(username = 'runner_ivan', own = false) {
  const value = makeAuthValue({
    user: own ? makeUser({ username: 'runner_ivan' }) : null,
    status: own ? 'authenticated' : 'unauthenticated',
  })
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[`/users/${username}`]}>
        <Routes>
          <Route path="/users/:username" element={<PublicProfilePage />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('PublicProfilePage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedGet.mockResolvedValue(profile)
  })

  it('показывает публичный профиль и ссылку редактирования для себя', async () => {
    renderPage('runner_ivan', true)

    expect(
      await screen.findByRole('heading', { name: 'Иванов Иван Иванович' }),
    ).toBeVisible()
    expect(screen.getByText('@runner_ivan')).toBeVisible()
    expect(screen.getByText('КМС · Москва, Московская область')).toBeVisible()
    expect(screen.getByTestId('rating-panel')).toBeVisible()
    expect(
      screen.getByRole('link', { name: 'Редактировать профиль' }),
    ).toHaveAttribute('href', '/profile/edit')
    expect(mockedGet).toHaveBeenCalledWith(
      'runner_ivan',
      expect.any(AbortSignal),
    )
  })

  it('не показывает редактирование чужого профиля', async () => {
    renderPage()

    await screen.findByRole('heading', { name: 'Иванов Иван Иванович' })
    expect(
      screen.queryByRole('link', { name: 'Редактировать профиль' }),
    ).not.toBeInTheDocument()
    expect(screen.getByTestId('rating-panel')).toBeVisible()
  })

  it('показывает безопасную ошибку для неизвестного профиля', async () => {
    mockedGet.mockRejectedValue(
      new ApiError({
        status: 404,
        code: 'USER_NOT_FOUND',
        message: 'raw-user-detail',
      }),
    )
    renderPage('missing')

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Профиль участника не найден.')
    expect(screen.queryByText(/raw-user-detail/)).not.toBeInTheDocument()
  })
})
