import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { makeAuthValue } from '../../test/authFixtures'
import { AuthContext } from '../auth/auth-context'
import { getUserRanking } from '../rankings/rankingsApi'
import { PublicProfilePage } from './PublicProfilePage'
import { getPublicProfile, type PublicProfile } from './publicProfileApi'

vi.mock('./publicProfileApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./publicProfileApi')>()
  return {
    ...actual,
    getPublicProfile: vi.fn(),
  }
})

vi.mock('../rankings/rankingsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../rankings/rankingsApi')>()
  return {
    ...actual,
    getUserRanking: vi.fn(),
  }
})

const mockedProfile = vi.mocked(getPublicProfile)
const mockedRanking = vi.mocked(getUserRanking)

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

describe('PublicProfilePage и рейтинг', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedProfile.mockResolvedValue(profile)
    mockedRanking.mockResolvedValue({
      username: 'runner_ivan',
      kind: 'ALL',
      rating: 133,
      position: 2,
      title: { name: 'Любитель', color: '#0369A1' },
      window_days: 90,
      history_days: 180,
      history: [{ date: '2026-12-29', rating: 133 }],
      achievements: [],
    })
  })

  it('окрашивает ник участника цветом титула из рейтинга', async () => {
    render(
      <AuthContext.Provider value={makeAuthValue()}>
        <MemoryRouter initialEntries={['/users/runner_ivan']}>
          <Routes>
            <Route path="/users/:username" element={<PublicProfilePage />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    const nickname = await screen.findByText('@runner_ivan')
    await waitFor(() =>
      expect(nickname).toHaveStyle({ color: '#0369A1' }),
    )
  })
})
