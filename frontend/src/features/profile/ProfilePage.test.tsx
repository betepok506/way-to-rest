import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { AuthContextValue } from '../auth/auth-context'
import { AuthContext } from '../auth/auth-context'
import { makeAuthValue, makeProfile } from '../../test/authFixtures'
import { ProfilePage } from './ProfilePage'

vi.mock('../rankings/RatingPanel', () => ({
  RatingPanel: () => <div data-testid="rating-panel" />,
}))

vi.mock('../rankings/LeaderboardPage', () => ({
  LeaderboardPage: ({ embedded }: { embedded?: boolean }) => (
    <div
      data-testid="leaderboard"
      data-embedded={String(Boolean(embedded))}
    />
  ),
}))

vi.mock('./RecentWorkoutsCard', () => ({
  RecentWorkoutsCard: () => <div data-testid="recent-workouts" />,
}))

function renderProfile(
  overrides: Partial<AuthContextValue> = {},
  state?: Record<string, unknown>,
) {
  const value = makeAuthValue(overrides)
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter
        initialEntries={[{ pathname: '/profile', state }]}
      >
        <ProfilePage />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('ProfilePage', () => {
  it('показывает username, email и заполненные поля профиля', () => {
    renderProfile({
      profile: makeProfile({
        country: 'Россия',
        region: 'Калининградская область',
        republic: null,
        city: 'Советск',
        time_zone: 'Europe/Moscow',
        first_name: 'Иван',
        last_name: 'Иванов',
        middle_name: 'Иванович',
      }),
    })

    expect(
      screen.getByRole('heading', { name: 'runner_ivan' }),
    ).toBeInTheDocument()
    const info = screen.getByRole('region', { name: 'Личная информация' })
    expect(within(info).getByText('Иванов Иван Иванович')).toBeInTheDocument()
    expect(within(info).getByText('Россия')).toBeInTheDocument()
    expect(
      within(info).getByText('Калининградская область'),
    ).toBeInTheDocument()
    expect(within(info).getByText('Советск')).toBeInTheDocument()
    expect(within(info).getByText('Europe/Moscow')).toBeInTheDocument()
    expect(within(info).queryByText('Не указано')).not.toBeInTheDocument()
    expect(within(info).getByText('Любитель')).toBeInTheDocument()

    const account = screen.getByRole('region', { name: 'Аккаунт' })
    expect(within(account).getByText('runner_ivan')).toBeInTheDocument()
    expect(within(account).getByText('ivan@example.com')).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Редактировать профиль' }),
    ).toHaveAttribute('href', '/profile/edit')
  })

  it('показывает «Не указано» для пустых полей профиля', () => {
    renderProfile({
      profile: makeProfile({
        country: null,
        region: null,
        republic: null,
        city: null,
        time_zone: null,
      }),
    })

    const info = screen.getByRole('region', { name: 'Личная информация' })
    expect(within(info).getAllByText('Не указано')).toHaveLength(5)
    expect(within(info).queryByText('null')).not.toBeInTheDocument()
    expect(within(info).queryByText('undefined')).not.toBeInTheDocument()
    expect(
      screen.getByText(/Профиль пока не заполнен/),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'runner_ivan' }),
    ).toBeInTheDocument()
  })

  it('форматирует республику в регионе', () => {
    renderProfile({
      profile: makeProfile({
        region: null,
        republic: 'Татарстан',
        city: 'Казань',
      }),
    })

    const info = screen.getByRole('region', { name: 'Личная информация' })
    expect(
      within(info).getByText('Республика Татарстан'),
    ).toBeInTheDocument()
    expect(within(info).getByText('Казань')).toBeInTheDocument()
  })

  it('показывает уведомление об успешном сохранении', () => {
    renderProfile({}, { saved: true })

    expect(screen.getByRole('status')).toHaveTextContent('Профиль обновлён.')
  })

  it('переключает блок рейтинга на таблицу рейтинга', async () => {
    const user = userEvent.setup()
    renderProfile()

    expect(
      screen.getByRole('tab', { name: 'Рейтинг' }),
    ).toHaveAttribute('aria-selected', 'true')

    await user.click(
      screen.getByRole('tab', { name: 'Таблица рейтинга' }),
    )

    expect(
      screen.getByRole('tab', { name: 'Таблица рейтинга' }),
    ).toHaveAttribute('aria-selected', 'true')
    const leaderboard = await screen.findByTestId('leaderboard')
    expect(leaderboard).toBeVisible()
    expect(leaderboard).toHaveAttribute('data-embedded', 'true')
  })
})
