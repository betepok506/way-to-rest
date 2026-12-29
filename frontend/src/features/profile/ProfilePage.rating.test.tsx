import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { makeAuthValue, makeProfile } from '../../test/authFixtures'
import { AuthContext } from '../auth/auth-context'
import { getUserRanking } from '../rankings/rankingsApi'
import { ProfilePage } from './ProfilePage'

vi.mock('../rankings/rankingsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../rankings/rankingsApi')>()
  return {
    ...actual,
    getUserRanking: vi.fn(),
  }
})

const mockedGet = vi.mocked(getUserRanking)

vi.mock('./RecentWorkoutsCard', () => ({
  RecentWorkoutsCard: () => <div data-testid="recent-workouts" />,
}))

describe('ProfilePage и рейтинг', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedGet.mockResolvedValue({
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

  it('окрашивает ник цветом титула из рейтинга', async () => {
    render(
      <AuthContext.Provider
        value={makeAuthValue({ profile: makeProfile() })}
      >
        <MemoryRouter initialEntries={['/profile']}>
          <ProfilePage />
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    const heading = screen.getByRole('heading', { name: 'runner_ivan' })
    await waitFor(() =>
      expect(heading).toHaveStyle({ color: '#0369A1' }),
    )
    const summary = screen.getByRole('region', { name: 'Мой рейтинг' })
    expect(within(summary).getByText('Любитель')).toBeVisible()
    expect(within(summary).getByText('133')).toBeVisible()
    expect(within(summary).getByText('#2')).toBeVisible()
    expect(mockedGet).toHaveBeenCalledWith(
      'runner_ivan',
      null,
      expect.any(AbortSignal),
    )
  })
})
