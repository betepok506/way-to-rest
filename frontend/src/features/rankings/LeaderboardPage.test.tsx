import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { makeAuthValue, makeUser } from '../../test/authFixtures'
import { AuthContext } from '../auth/auth-context'
import { LeaderboardPage } from './LeaderboardPage'
import { getRankingMeta, listRankings } from './rankingsApi'
import type { RankingListQuery, RankingMeta, RankingRow } from './types'

vi.mock('./rankingsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./rankingsApi')>()
  return {
    ...actual,
    getRankingMeta: vi.fn(),
    listRankings: vi.fn(),
  }
})

const mockedList = vi.mocked(listRankings)
const mockedMeta = vi.mocked(getRankingMeta)

const meta: RankingMeta = {
  categories: [
    { code: 'AMATEUR', name: 'Любитель' },
    { code: 'KMS', name: 'КМС' },
  ],
  cities: ['Москва', 'Казань'],
  window_days: 90,
  history_days: 180,
}

function makeRow(overrides: Partial<RankingRow> = {}): RankingRow {
  return {
    user_id: 'user-1',
    username: 'runner_ivan',
    full_name: 'Иванов Иван Иванович',
    city: 'Москва',
    category: { code: 'KMS', name: 'КМС' },
    rating: 150,
    position: 1,
    title: { name: 'Продвинутый', color: '#0369A1' },
    ...overrides,
  }
}

function makePage(items: RankingRow[], cursor: string | null = null) {
  return {
    items,
    next_cursor: cursor,
    has_more: cursor !== null,
    window_days: 90,
  }
}

function renderPage(userId = 'user-2', embedded = false) {
  render(
    <AuthContext.Provider
      value={makeAuthValue({
        user: makeUser({ id: userId, username: 'bob' }),
      })}
    >
      <MemoryRouter initialEntries={['/ratings']}>
        <LeaderboardPage embedded={embedded} />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('LeaderboardPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedMeta.mockResolvedValue(meta)
  })

  it('показывает таблицу, окраску титула, ссылку и подсветку своей строки', async () => {
    const carol = makeRow({
      user_id: 'user-1',
      username: 'carol',
      full_name: 'Сидорова Анна',
      city: 'Казань',
      rating: 200,
      position: 1,
      title: { name: 'Продвинутый', color: '#0369A1' },
    })
    const bob = makeRow({
      user_id: 'user-2',
      username: 'bob',
      full_name: 'Петров Пётр',
      rating: 100,
      position: 2,
      title: { name: 'Эксперт', color: '#7C3AED' },
    })
    mockedList.mockResolvedValue(makePage([carol, bob], 'next-1'))

    renderPage()

    expect(
      await screen.findByRole('heading', { name: 'Таблица лидеров' }),
    ).toBeVisible()
    expect(await screen.findByText('carol')).toBeVisible()
    expect(
      mockedList.mock.calls[0][0] satisfies RankingListQuery,
    ).toEqual({ limit: 20 })

    const bobLink = screen.getByText('bob').closest('a')
    expect(bobLink).toHaveAttribute('href', '/users/bob')
    expect(bobLink).toHaveClass('leaderboard-row--me')
    expect(bobLink).toHaveAttribute('aria-current', 'true')
    expect(screen.getByText('вы')).toBeVisible()
    expect(screen.getByText('bob')).toHaveStyle({ color: 'rgb(124, 58, 237)' })

    const carolLink = screen.getByText('carol').closest('a')
    expect(carolLink).toHaveAttribute('href', '/users/carol')
    expect(carolLink).not.toHaveClass('leaderboard-row--me')

    expect(
      await screen.findByRole('button', { name: 'Показать ещё' }),
    ).toBeVisible()
  })

  it('применяет вид, категорию, город и поиск', async () => {
    const user = userEvent.setup()
    mockedList.mockResolvedValue(makePage([makeRow()]))
    renderPage()

    await screen.findByText('runner_ivan')
    await screen.findByRole('option', { name: 'КМС' })
    await user.selectOptions(screen.getByLabelText('Вид'), 'RUNNING')
    await user.selectOptions(screen.getByLabelText('Категория'), 'KMS')
    await user.selectOptions(screen.getByLabelText('Город'), 'Казань')
    await user.type(
      screen.getByLabelText('Поиск по ФИО и нику'),
      'Иван',
    )
    await user.click(screen.getByRole('button', { name: 'Применить' }))

    await waitFor(() =>
      expect(mockedList.mock.calls.at(-1)?.[0]).toEqual({
        kind: 'RUNNING',
        category: 'KMS',
        city: 'Казань',
        q: 'Иван',
        limit: 20,
      }),
    )
  })

  it('догружает следующую страницу по cursor', async () => {
    const user = userEvent.setup()
    const first = makeRow({ username: 'first', user_id: 'user-10' })
    const second = makeRow({ username: 'second', user_id: 'user-11' })
    mockedList
      .mockResolvedValueOnce(makePage([first], 'next-1'))
      .mockResolvedValueOnce(makePage([second]))
    renderPage()

    await screen.findByText('first')
    await user.click(
      await screen.findByRole('button', { name: 'Показать ещё' }),
    )

    expect(await screen.findByText('second')).toBeVisible()
    expect(mockedList.mock.calls.at(-1)?.[0]).toEqual({
      limit: 20,
      cursor: 'next-1',
    })
    expect(
      screen.queryByRole('button', { name: 'Показать ещё' }),
    ).not.toBeInTheDocument()
  })

  it('показывает безопасную ошибку списка и не раскрывает сырой текст', async () => {
    mockedList.mockRejectedValue(
      new ApiError({
        status: 500,
        code: 'INTERNAL_ERROR',
        message: 'raw-server-detail',
      }),
    )
    renderPage()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(
      'Сервер временно недоступен. Попробуйте позже.',
    )
    expect(screen.queryByText(/raw-server-detail/)).not.toBeInTheDocument()
  })

  it('во встроенном режиме скрывает заголовок и фильтры', async () => {
    mockedList.mockResolvedValue(makePage([makeRow()]))
    renderPage('user-2', true)

    expect(await screen.findByText('runner_ivan')).toBeVisible()
    expect(
      screen.queryByRole('heading', { name: 'Таблица лидеров' }),
    ).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Вид')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Поиск по ФИО и нику')).not.toBeInTheDocument()
    expect(mockedMeta).not.toHaveBeenCalled()
  })
})
