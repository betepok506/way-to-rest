import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { ImportWorkoutPage } from './ImportWorkoutPage'
import { importWorkout } from './workoutsApi'
import type { WorkoutImportResponse } from './types'

vi.mock('./workoutsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./workoutsApi')>()
  return { ...actual, importWorkout: vi.fn() }
})

const mockedImportWorkout = vi.mocked(importWorkout)

function makeResponse(): WorkoutImportResponse {
  return {
    already_imported: false,
    warnings: [],
    workout: {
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
      notes: null,
      created_at: '2024-05-02T07:10:00Z',
      updated_at: '2024-05-02T07:10:00Z',
      track: null,
    },
  }
}

function renderImportPage() {
  return render(
    <MemoryRouter initialEntries={['/workouts/import']}>
      <Routes>
        <Route path="/workouts/import" element={<ImportWorkoutPage />} />
        <Route path="/workouts/:workoutId" element={<div>Страница тренировки</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ImportWorkoutPage', () => {
  beforeEach(() => {
    mockedImportWorkout.mockReset()
  })

  it('требует файл и показывает ошибку', async () => {
    renderImportPage()
    await userEvent.click(screen.getByRole('button', { name: 'Импортировать' }))
    expect(
      await screen.findByText('Выберите файл тренировки.'),
    ).toBeVisible()
    expect(mockedImportWorkout).not.toHaveBeenCalled()
  })

  it('проверяет расширение файла', async () => {
    renderImportPage()
    fireEvent.change(screen.getByLabelText('Файл тренировки'), {
      target: { files: [new File(['x'], 'run.txt')] },
    })
    await userEvent.click(screen.getByRole('button', { name: 'Импортировать' }))
    expect(
      await screen.findByText('Поддерживаются только файлы GPX, TCX и FIT.'),
    ).toBeVisible()
    expect(mockedImportWorkout).not.toHaveBeenCalled()
  })

  it('отправляет multipart и переходит на страницу тренировки', async () => {
    mockedImportWorkout.mockResolvedValue(makeResponse())
    renderImportPage()
    const file = new File(['gpx'], 'run.gpx', { type: 'application/gpx+xml' })
    fireEvent.change(screen.getByLabelText('Файл тренировки'), {
      target: { files: [file] },
    })
    await userEvent.type(
      screen.getByLabelText('Название (необязательно)'),
      'Утренняя пробежка',
    )
    await userEvent.selectOptions(
      screen.getByLabelText('Вид тренировки'),
      'RUNNING',
    )
    expect(
      screen.getByLabelText('Название (необязательно)'),
    ).toHaveAttribute('maxlength', '150')
    await userEvent.click(screen.getByRole('button', { name: 'Импортировать' }))

    expect(await screen.findByText('Страница тренировки')).toBeVisible()
    expect(mockedImportWorkout).toHaveBeenCalledWith({
      file,
      title: 'Утренняя пробежка',
      kind: 'RUNNING',
    })
  })

  it('показывает понятную ошибку сервера', async () => {
    mockedImportWorkout.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'WORKOUT_IMPORT_INVALID_FILE',
        message: 'raw server text',
      }),
    )
    renderImportPage()
    fireEvent.change(screen.getByLabelText('Файл тренировки'), {
      target: { files: [new File(['x'], 'run.gpx')] },
    })
    await userEvent.click(screen.getByRole('button', { name: 'Импортировать' }))

    expect(
      await screen.findByText(
        'Не удалось прочитать файл. Проверьте, что он не повреждён.',
      ),
    ).toBeVisible()
    expect(screen.queryByText('raw server text')).not.toBeInTheDocument()
  })
})
