import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { getUserRanking } from './rankingsApi'
import { RatingPanel } from './RatingPanel'
import type { UserRanking } from './types'

vi.mock('./rankingsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./rankingsApi')>()
  return {
    ...actual,
    getUserRanking: vi.fn(),
  }
})

const mockedGet = vi.mocked(getUserRanking)

const ranking: UserRanking = {
  username: 'runner_ivan',
  kind: 'ALL',
  rating: 133,
  position: 2,
  title: { name: 'Любитель', color: '#0369A1' },
  window_days: 90,
  history_days: 180,
  history: [
    { date: '2026-07-03', rating: 0 },
    { date: '2026-10-01', rating: 80 },
    { date: '2026-12-29', rating: 133 },
  ],
  achievements: [
    {
      code: 'FIRST_WORKOUT',
      title: 'Первая тренировка',
      description: 'Завершите первую тренировку',
      color: '#0369A1',
      unlocked: true,
      progress: 1,
      target: 1,
    },
    {
      code: 'WORKOUTS_10',
      title: '10 тренировок',
      description: 'Завершите 10 тренировок',
      color: '#2563EB',
      unlocked: false,
      progress: 4,
      target: 10,
    },
  ],
}

describe('RatingPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedGet.mockResolvedValue(ranking)
  })

  it('показывает баллы, место, титул, график и достижения', async () => {
    render(<RatingPanel username="runner_ivan" />)

    const pointsCell = (await screen.findByText('Баллы')).closest('div')
    expect(pointsCell).not.toBeNull()
    expect(within(pointsCell as HTMLElement).getByText('133')).toBeVisible()
    expect(screen.getByText('#2')).toBeVisible()
    expect(screen.getByText('Любитель')).toBeVisible()
    expect(
      screen.getByRole('img', { name: 'График рейтинга за 180 дней' }),
    ).toBeVisible()
    expect(screen.getByText('Достижения')).toBeVisible()
    expect(screen.getByText('Первая тренировка')).toBeVisible()
    expect(screen.getByText('Получено: 1 / 1')).toBeVisible()
    expect(screen.getByText('Прогресс: 4 / 10')).toBeVisible()
    expect(mockedGet.mock.calls[0]?.[0]).toBe('runner_ivan')
    expect(mockedGet.mock.calls[0]?.[1]).toBeNull()
  })

  it('сообщает родителю загруженный рейтинг и его титул', async () => {
    const onRankingChange = vi.fn()
    render(
      <RatingPanel
        username="runner_ivan"
        onRankingChange={onRankingChange}
      />,
    )

    await waitFor(() =>
      expect(onRankingChange).toHaveBeenCalledWith(ranking),
    )
  })

  it('переключает вид рейтинга и запрашивает его у API', async () => {
    const user = userEvent.setup()
    render(<RatingPanel username="runner_ivan" />)

    const select = await screen.findByRole('combobox', {
      name: 'Вид рейтинга',
    })
    await waitFor(() => expect(select).toBeEnabled())
    await user.selectOptions(select, 'RUNNING')

    await waitFor(() =>
      expect(mockedGet).toHaveBeenLastCalledWith(
        'runner_ivan',
        'RUNNING',
        expect.any(AbortSignal),
      ),
    )
  })

  it('показывает безопасную ошибку и позволяет повторить', async () => {
    const user = userEvent.setup()
    mockedGet
      .mockRejectedValueOnce(
        new ApiError({
          status: 500,
          code: 'INTERNAL_ERROR',
          message: 'raw-server-detail',
        }),
      )
      .mockResolvedValueOnce(ranking)
    render(<RatingPanel username="runner_ivan" />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(
      'Сервер временно недоступен. Попробуйте позже.',
    )
    expect(screen.queryByText(/raw-server-detail/)).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Повторить' }))
    await waitFor(() => {
      const pointsCell = screen.getByText('Баллы').closest('div')
      expect(
        within(pointsCell as HTMLElement).getByText('133'),
      ).toBeVisible()
    })
  })
})
