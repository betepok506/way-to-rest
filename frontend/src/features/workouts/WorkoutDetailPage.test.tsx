import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { WorkoutDetailPage } from './WorkoutDetailPage'
import { getWorkout } from './workoutsApi'
import type { WorkoutDetail } from './types'

vi.mock('./workoutsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./workoutsApi')>()
  return { ...actual, getWorkout: vi.fn() }
})

vi.mock('./WorkoutRouteMap', () => ({
  WorkoutRouteMap: () => <div data-testid="route-map" />,
}))

const mockedGetWorkout = vi.mocked(getWorkout)

function makeDetail(overrides: Partial<WorkoutDetail> = {}): WorkoutDetail {
  return {
    id: 'workout-1',
    user_id: 'user-1',
    kind: 'RUNNING',
    title: 'Утренняя пробежка',
    source: 'GPX',
    imported_at: '2024-05-02T07:10:00Z',
    started_at: '2024-05-02T07:00:00Z',
    duration_minutes: 10,
    moving_time_seconds: 600,
    calories: null,
    distance_km: 1.5,
    total_volume_kg: null,
    elevation_gain_m: 30,
    average_heart_rate: 144,
    max_heart_rate: 149,
    average_speed_kmh: 9,
    max_speed_kmh: 9,
    details: {},
    notes: 'Лёгкий бег',
    created_at: '2024-05-02T07:10:00Z',
    updated_at: '2024-05-02T07:10:00Z',
    track: {
      route: [
        [55.75, 37.61],
        [55.76, 37.62],
      ],
      samples: {
        time_s: [0, 10, 20],
        distance_m: [0, 500, 1000],
        elevation_m: [100, 110, 120],
        heart_rate: [140, 150, 160],
      },
      splits: [
        {
          index: 1,
          distance_km: 1,
          duration_seconds: 400,
          pace_seconds_per_km: 400,
          average_heart_rate: 144,
        },
        {
          index: 2,
          distance_km: 0.5,
          duration_seconds: 200,
          pace_seconds_per_km: 400,
          average_heart_rate: 146,
        },
      ],
      has_gps: true,
      point_count: 61,
      file_name: 'run.gpx',
    },
    ...overrides,
  }
}

function renderDetail(
  workoutId = 'workout-1',
  state?: unknown,
) {
  return render(
    <MemoryRouter
      initialEntries={[{ pathname: `/workouts/${workoutId}`, state }]}
    >
      <Routes>
        <Route path="/workouts/:workoutId" element={<WorkoutDetailPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('WorkoutDetailPage', () => {
  beforeEach(() => {
    mockedGetWorkout.mockReset()
  })

  it('показывает метрики, маршрут, графики и сплиты', async () => {
    mockedGetWorkout.mockResolvedValue(makeDetail())
    renderDetail(undefined, {
      importNotice: { alreadyImported: false, warnings: [] },
    })

    expect(
      await screen.findByRole('heading', { name: 'Утренняя пробежка' }),
    ).toBeVisible()
    expect(screen.getByText('Тренировка импортирована.')).toBeVisible()
    expect(screen.getByText(/Файл GPX · run\.gpx/)).toBeVisible()
    expect(screen.getByText('1,5 км')).toBeVisible()
    expect(screen.getByText('10 мин')).toBeVisible()
    expect(screen.getAllByText('6:40 /км').length).toBeGreaterThan(0)
    expect(screen.getAllByText('144 уд/мин').length).toBeGreaterThan(0)
    expect(screen.getByTestId('route-map')).toBeVisible()
    expect(screen.getByText('Высота профиля')).toBeVisible()
    expect(screen.getAllByText('Пульс').length).toBeGreaterThan(0)
    expect(screen.getByRole('table')).toBeVisible()
    expect(screen.getByText('Лёгкий бег')).toBeVisible()
  })

  it('показывает заглушку без GPS и предупреждение импорта', async () => {
    mockedGetWorkout.mockResolvedValue(
      makeDetail({
        track: {
          route: [],
          samples: { time_s: [0, 10], distance_m: [0, 100] },
          splits: [],
          has_gps: false,
          point_count: 2,
          file_name: 'treadmill.tcx',
        },
      }),
    )
    renderDetail(undefined, {
      importNotice: { alreadyImported: false, warnings: ['NO_GPS'] },
    })

    expect(
      await screen.findByText(
        'Маршрут не записан: в файле нет GPS-данных.',
      ),
    ).toBeVisible()
    expect(screen.getByText(/В файле нет GPS-данных/)).toBeVisible()
    expect(screen.queryByTestId('route-map')).not.toBeInTheDocument()
  })

  it('показывает упражнения ручной силовой тренировки', async () => {
    mockedGetWorkout.mockResolvedValue(
      makeDetail({
        kind: 'GYM',
        title: 'Силовая',
        source: 'MANUAL',
        distance_km: null,
        total_volume_kg: 1120,
        average_heart_rate: null,
        track: null,
        details: {
          rpe: 7,
          exercises: [
            {
              name: 'Жим лёжа',
              sets: [
                { reps: 10, weight_kg: 60 },
                { reps: 8, weight_kg: 65 },
              ],
            },
          ],
        },
      }),
    )
    renderDetail()

    expect(
      await screen.findByRole('heading', { name: 'Силовая' }),
    ).toBeVisible()
    expect(screen.getByText('Жим лёжа')).toBeVisible()
    expect(screen.getByText('10 × 60 кг, 8 × 65 кг')).toBeVisible()
    expect(screen.getByText('RPE')).toBeVisible()
  })

  it('показывает ошибку для недоступной тренировки', async () => {
    mockedGetWorkout.mockRejectedValue(
      new ApiError({
        status: 404,
        code: 'WORKOUT_NOT_FOUND',
        message: 'raw',
      }),
    )
    renderDetail()

    expect(
      await screen.findByText('Тренировка не найдена или недоступна.'),
    ).toBeVisible()
    expect(screen.getByRole('button', { name: 'Повторить' })).toBeVisible()
  })
})
