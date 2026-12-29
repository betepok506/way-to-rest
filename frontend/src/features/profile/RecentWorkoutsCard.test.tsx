import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { listWorkouts } from '../workouts/workoutsApi'
import type { Workout } from '../workouts/types'
import { RecentWorkoutsCard } from './RecentWorkoutsCard'

vi.mock('../workouts/workoutsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../workouts/workoutsApi')>()
  return {
    ...actual,
    listWorkouts: vi.fn(),
  }
})

const mockedList = vi.mocked(listWorkouts)

function makeWorkout(overrides: Partial<Workout> = {}): Workout {
  return {
    id: 'workout-1',
    user_id: 'user-1',
    kind: 'RUNNING',
    title: 'Утренняя пробежка',
    source: 'MANUAL',
    imported_at: null,
    started_at: '2026-12-28T07:30:00Z',
    duration_minutes: 30,
    moving_time_seconds: null,
    calories: 320,
    distance_km: 5.2,
    total_volume_kg: null,
    elevation_gain_m: null,
    average_heart_rate: null,
    max_heart_rate: null,
    average_speed_kmh: null,
    max_speed_kmh: null,
    details: {},
    notes: null,
    created_at: '2026-12-28T07:30:00Z',
    updated_at: '2026-12-28T07:30:00Z',
    ...overrides,
  }
}

function renderCard() {
  render(
    <MemoryRouter>
      <RecentWorkoutsCard />
    </MemoryRouter>,
  )
}

describe('RecentWorkoutsCard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('показывает последние тренировки с мини-описанием для бега', async () => {
    mockedList.mockResolvedValue({
      items: [
        makeWorkout(),
        makeWorkout({
          id: 'workout-2',
          kind: 'GYM',
          title: null,
          duration_minutes: 45,
          calories: 250,
          distance_km: null,
          total_volume_kg: 500,
        }),
      ],
      next_cursor: null,
      has_more: false,
    })
    renderCard()

    expect(
      await screen.findByRole('heading', { name: 'Последние тренировки' }),
    ).toBeVisible()
    expect(screen.getByRole('link', { name: 'Все тренировки' })).toHaveAttribute(
      'href',
      '/workouts',
    )
    expect(await screen.findByText('Утренняя пробежка')).toBeVisible()
    expect(screen.getByText('Бег')).toBeVisible()
    expect(screen.getByText('5,2 км')).toBeVisible()
    expect(screen.getByText('320 ккал')).toBeVisible()
    expect(screen.getByText('30 мин')).toBeVisible()
    expect(screen.getByText('Зал')).toBeVisible()
    expect(screen.getByText('500 кг')).toBeVisible()
    expect(screen.getByText('45 мин')).toBeVisible()
    expect(
      screen.getByText('Утренняя пробежка').closest('a'),
    ).toHaveAttribute('href', '/workouts/workout-1')
    expect(mockedList).toHaveBeenCalledWith(
      { limit: 8 },
      expect.any(AbortSignal),
    )
  })

  it('показывает пустое состояние без тренировок', async () => {
    mockedList.mockResolvedValue({
      items: [],
      next_cursor: null,
      has_more: false,
    })
    renderCard()

    expect(
      await screen.findByText(/Пока нет тренировок/),
    ).toBeVisible()
  })

  it('показывает безопасную ошибку и повторяет запрос', async () => {
    const user = userEvent.setup()
    mockedList
      .mockRejectedValueOnce(
        new ApiError({
          status: 500,
          code: 'INTERNAL_ERROR',
          message: 'raw-workout-detail',
        }),
      )
      .mockResolvedValueOnce({
        items: [makeWorkout()],
        next_cursor: null,
        has_more: false,
      })
    renderCard()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Сервер временно недоступен. Попробуйте позже.')
    expect(screen.queryByText(/raw-workout-detail/)).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Повторить' }))
    expect(await screen.findByText('Утренняя пробежка')).toBeVisible()
    await waitFor(() => expect(mockedList).toHaveBeenCalledTimes(2))
  })
})
