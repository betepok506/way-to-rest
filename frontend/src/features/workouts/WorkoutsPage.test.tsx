import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { WorkoutsPage } from './WorkoutsPage'
import { getWorkoutSummary, listWorkouts } from './workoutsApi'
import type { Workout, WorkoutPage, WorkoutSummary } from './types'

vi.mock('./workoutsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./workoutsApi')>()
  return {
    ...actual,
    listWorkouts: vi.fn(),
    getWorkoutSummary: vi.fn(),
  }
})

const mockedListWorkouts = vi.mocked(listWorkouts)
const mockedGetSummary = vi.mocked(getWorkoutSummary)

function makeWorkout(overrides: Partial<Workout> = {}): Workout {
  return {
    id: 'workout-1',
    user_id: 'user-1',
    kind: 'RUNNING',
    title: 'Утренняя пробежка',
    source: 'GPX',
    imported_at: '2024-05-02T07:10:00Z',
    started_at: '2024-05-02T07:00:00Z',
    duration_minutes: 30,
    moving_time_seconds: 1800,
    calories: 350,
    distance_km: 5,
    total_volume_kg: null,
    elevation_gain_m: 20,
    average_heart_rate: 150,
    max_heart_rate: 165,
    average_speed_kmh: 10,
    max_speed_kmh: 12,
    details: {},
    notes: null,
    created_at: '2024-05-02T07:30:00Z',
    updated_at: '2024-05-02T07:30:00Z',
    ...overrides,
  }
}

function makePage(
  items: Workout[],
  nextCursor: string | null = null,
): WorkoutPage {
  return { items, next_cursor: nextCursor, has_more: nextCursor !== null }
}

function makeSummary(): WorkoutSummary {
  return {
    totals: {
      workouts_count: 2,
      duration_minutes: 90,
      distance_km: 30,
      calories: 830,
    },
    monthly: [
      {
        month: '2026-07',
        workouts_count: 0,
        duration_minutes: 0,
        distance_km: 0,
        calories: 0,
      },
      {
        month: '2026-08',
        workouts_count: 0,
        duration_minutes: 0,
        distance_km: 0,
        calories: 0,
      },
      {
        month: '2026-09',
        workouts_count: 0,
        duration_minutes: 0,
        distance_km: 0,
        calories: 0,
      },
      {
        month: '2026-10',
        workouts_count: 0,
        duration_minutes: 0,
        distance_km: 0,
        calories: 0,
      },
      {
        month: '2026-11',
        workouts_count: 1,
        duration_minutes: 60,
        distance_km: 25,
        calories: 480,
      },
      {
        month: '2026-12',
        workouts_count: 1,
        duration_minutes: 30,
        distance_km: 5,
        calories: 350,
      },
    ],
    kinds: [
      {
        kind: 'CYCLING',
        workouts_count: 1,
        duration_minutes: 60,
        distance_km: 25,
        calories: 480,
      },
      {
        kind: 'RUNNING',
        workouts_count: 1,
        duration_minutes: 30,
        distance_km: 5,
        calories: 350,
      },
    ],
  }
}

function makeEmptySummary(): WorkoutSummary {
  return {
    totals: {
      workouts_count: 0,
      duration_minutes: 0,
      distance_km: 0,
      calories: 0,
    },
    monthly: [
      '2026-07',
      '2026-08',
      '2026-09',
      '2026-10',
      '2026-11',
      '2026-12',
    ].map((month) => ({
      month,
      workouts_count: 0,
      duration_minutes: 0,
      distance_km: 0,
      calories: 0,
    })),
    kinds: [],
  }
}

function renderPage() {
  return render(
    <MemoryRouter>
      <WorkoutsPage />
    </MemoryRouter>,
  )
}

describe('WorkoutsPage', () => {
  beforeEach(() => {
    mockedListWorkouts.mockReset()
    mockedGetSummary.mockReset()
    mockedGetSummary.mockResolvedValue(makeSummary())
  })

  it('показывает сводку, диаграммы и таблицу и догружает страницу', async () => {
    mockedListWorkouts
      .mockResolvedValueOnce(makePage([makeWorkout()], 'next-1'))
      .mockResolvedValueOnce(
        makePage([
          makeWorkout({
            id: 'workout-2',
            title: 'Велопрогулка',
            kind: 'CYCLING',
            source: 'TCX',
            distance_km: 20,
          }),
        ]),
      )
    renderPage()

    expect(
      screen.getByRole('heading', { name: 'Тренировки', level: 1 }),
    ).toBeVisible()

    const summary = await screen.findByRole('region', {
      name: 'Сводка тренировок',
    })
    expect(within(summary).getByText('Тренировок')).toBeVisible()
    expect(within(summary).getByText('2')).toBeVisible()
    expect(within(summary).getByText('Дистанция')).toBeVisible()
    expect(within(summary).getByText('30')).toBeVisible()
    expect(within(summary).getByText('Калории')).toBeVisible()
    expect(within(summary).getByText('830')).toBeVisible()
    expect(within(summary).getByText('Время')).toBeVisible()
    expect(within(summary).getByText('1,5')).toBeVisible()
    expect(within(summary).getByText('ч')).toBeVisible()

    const kinds = screen.getByRole('region', {
      name: 'Активность по видам',
    })
    expect(within(kinds).getByText('Велосипед')).toBeVisible()
    expect(within(kinds).getByText('Бег')).toBeVisible()
    expect(within(kinds).getAllByText('50%')).toHaveLength(2)

    const monthly = screen.getByRole('region', {
      name: 'Тренировки по месяцам',
    })
    expect(within(monthly).getByText('2 тренировки')).toBeVisible()
    expect(within(monthly).getByText('ноя 26')).toBeVisible()
    expect(within(monthly).getByText('дек 26')).toBeVisible()

    const breakdown = screen.getByRole('region', {
      name: 'Время по видам',
    })
    expect(within(breakdown).getByText('1 ч')).toBeVisible()
    expect(within(breakdown).getByText('30 мин')).toBeVisible()

    const table = screen.getByRole('table', {
      name: 'Список тренировок',
    })
    expect(
      await within(table).findByRole('link', {
        name: 'Утренняя пробежка',
      }),
    ).toHaveAttribute('href', '/workouts/workout-1')
    expect(within(table).getByText('Файл GPX')).toBeVisible()
    expect(within(table).getByText('5 км')).toBeVisible()
    expect(within(table).getByText('30 мин')).toBeVisible()
    expect(mockedListWorkouts).toHaveBeenCalledWith(
      { limit: 20 },
      expect.any(AbortSignal),
    )
    expect(mockedGetSummary).toHaveBeenCalledWith(expect.any(AbortSignal))

    await userEvent.click(
      screen.getByRole('button', { name: 'Показать ещё' }),
    )
    expect(
      await screen.findByRole('link', { name: 'Велопрогулка' }),
    ).toBeVisible()
    expect(mockedListWorkouts).toHaveBeenLastCalledWith(
      { limit: 20, cursor: 'next-1' },
    )
  })

  it('применяет фильтр вида к таблице', async () => {
    mockedListWorkouts.mockResolvedValue(makePage([]))
    renderPage()
    await screen.findByText('У вас пока нет тренировок.')

    await userEvent.selectOptions(screen.getByLabelText('Вид'), 'CYCLING')
    await userEvent.click(screen.getByRole('button', { name: 'Применить' }))
    await waitFor(() =>
      expect(mockedListWorkouts).toHaveBeenLastCalledWith(
        { kind: 'CYCLING', source: null, limit: 20 },
        expect.any(AbortSignal),
      ),
    )
  })

  it('показывает ошибку загрузки списка и позволяет повторить', async () => {
    mockedListWorkouts
      .mockRejectedValueOnce(
        new ApiError({
          status: 500,
          code: 'INTERNAL_ERROR',
          message: 'raw',
        }),
      )
      .mockResolvedValueOnce(makePage([makeWorkout()]))
    renderPage()

    expect(
      await screen.findByText('Сервер временно недоступен. Попробуйте позже.'),
    ).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Повторить' }))
    expect(
      await screen.findByRole('link', { name: 'Утренняя пробежка' }),
    ).toBeVisible()
  })

  it('показывает ошибку сводки, не скрывая таблицу, и повторяет запрос', async () => {
    mockedGetSummary
      .mockRejectedValueOnce(
        new ApiError({
          status: 500,
          code: 'INTERNAL_ERROR',
          message: 'raw-summary',
        }),
      )
      .mockResolvedValueOnce(makeSummary())
    mockedListWorkouts.mockResolvedValue(makePage([makeWorkout()]))
    renderPage()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent('Сервер временно недоступен. Попробуйте позже.')
    expect(
      await screen.findByRole('link', { name: 'Утренняя пробежка' }),
    ).toBeVisible()
    expect(
      screen.queryByRole('region', { name: 'Сводка тренировок' }),
    ).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Повторить' }))
    expect(
      await screen.findByRole('region', { name: 'Сводка тренировок' }),
    ).toBeVisible()
    expect(mockedGetSummary).toHaveBeenCalledTimes(2)
  })

  it('предлагает импорт при пустом списке', async () => {
    mockedListWorkouts.mockResolvedValue(makePage([]))
    mockedGetSummary.mockResolvedValue(makeEmptySummary())
    renderPage()

    expect(await screen.findByText('У вас пока нет тренировок.')).toBeVisible()
    expect(
      screen.getByRole('link', { name: 'Импортировать первую тренировку' }),
    ).toHaveAttribute('href', '/workouts/import')
    expect(
      screen.queryByRole('region', { name: 'Сводка тренировок' }),
    ).not.toBeInTheDocument()
  })
})
