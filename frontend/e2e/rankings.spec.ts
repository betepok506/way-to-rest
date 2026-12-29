import { expect, test, type Page } from '@playwright/test'

const user = {
  id: '00000000-0000-0000-0000-000000000002',
  username: 'bob_run',
  email: 'bob@example.com',
  is_active: true,
  created_at: '2026-12-22T00:00:00Z',
  updated_at: '2026-12-22T00:00:00Z',
}

const profile = {
  user_id: user.id,
  country: 'Россия',
  region: 'Московская область',
  republic: null,
  city: 'Москва',
  time_zone: 'Europe/Moscow',
  first_name: 'Иван',
  last_name: 'Петров',
  middle_name: 'Петрович',
  category: { code: 'KMS', name: 'КМС' },
  updated_at: '2026-12-22T00:00:00Z',
}

const tokens = {
  access_token: 'e2e-access',
  refresh_token: 'e2e-refresh',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

const meta = {
  categories: [
    { code: 'AMATEUR', name: 'Любитель' },
    { code: 'KMS', name: 'КМС' },
  ],
  cities: ['Москва', 'Казань'],
  window_days: 90,
  history_days: 180,
}

const rows = [
  {
    user_id: 'user-1',
    username: 'carol',
    full_name: 'Сидорова Анна',
    city: 'Казань',
    category: { code: 'AMATEUR', name: 'Любитель' },
    rating: 275,
    position: 1,
    title: { name: 'Любитель', color: '#0369A1' },
  },
  {
    user_id: user.id,
    username: user.username,
    full_name: 'Петров Иван Петрович',
    city: 'Москва',
    category: { code: 'KMS', name: 'КМС' },
    rating: 133,
    position: 2,
    title: { name: 'Любитель', color: '#0369A1' },
  },
]

const workouts = [
  {
    id: 'workout-1',
    user_id: user.id,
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
  },
]

const publicProfile = {
  id: user.id,
  username: user.username,
  country: 'Россия',
  region: 'Московская область',
  republic: null,
  city: 'Москва',
  first_name: 'Иван',
  last_name: 'Петров',
  middle_name: 'Петрович',
  full_name: 'Петров Иван Петрович',
  category: { code: 'KMS', name: 'КМС' },
}

const userRanking = {
  username: user.username,
  kind: 'ALL',
  rating: 133,
  position: 2,
  title: { name: 'Любитель', color: '#0369A1' },
  window_days: 90,
  history_days: 180,
  history: [
    { date: '2026-10-01', rating: 0 },
    { date: '2026-11-01', rating: 80 },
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

const exerciseFields = [
  {
    id: 'field-1',
    sport: 'RUNNING',
    metric: 'distance_km',
    coefficient: 10,
    created_at: '2026-12-29T12:00:00Z',
    updated_at: '2026-12-29T12:00:00Z',
  },
  {
    id: 'field-2',
    sport: 'RUNNING',
    metric: 'duration_minutes',
    coefficient: 0.5,
    created_at: '2026-12-29T12:00:00Z',
    updated_at: '2026-12-29T12:00:00Z',
  },
]

interface MockCalls {
  patchedCoefficients: number[]
  deletedFields: string[]
  deletedCategories: string[]
  deletedTitles: string[]
}

async function mockApi(page: Page, isAdmin = false): Promise<MockCalls> {
  const calls: MockCalls = {
    patchedCoefficients: [],
    deletedFields: [],
    deletedCategories: [],
    deletedTitles: [],
  }
  let fields = [...exerciseFields]
  await page.addInitScript((stored: string) => {
    window.sessionStorage.setItem('waytorest.auth.tokens', stored)
  }, JSON.stringify(tokens))
  await page.route('**/api/v2/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const method = request.method()

    if (url.pathname === '/api/v2/user/me') {
      await route.fulfill({
        json: { user, profile, is_admin: isAdmin },
      })
      return
    }
    if (url.pathname === '/api/v2/rankings/meta') {
      await route.fulfill({ json: meta })
      return
    }
    if (url.pathname === '/api/v2/rankings/leaderboard') {
      await route.fulfill({
        json: {
          items: rows,
          next_cursor: null,
          has_more: false,
          window_days: 90,
        },
      })
      return
    }
    if (url.pathname === `/api/v2/users/${user.username}`) {
      await route.fulfill({ json: publicProfile })
      return
    }
    if (url.pathname === `/api/v2/rankings/users/${user.username}`) {
      await route.fulfill({
        json: {
          ...userRanking,
          kind: url.searchParams.get('kind') ?? 'ALL',
        },
      })
      return
    }
    if (url.pathname === '/api/v2/workouts' && method === 'GET') {
      await route.fulfill({
        json: { items: workouts, next_cursor: null, has_more: false },
      })
      return
    }
    if (url.pathname === '/api/v2/admin/overview') {
      await route.fulfill({
        json: { users_count: 42, active_users_count: 40 },
      })
      return
    }
    if (url.pathname === '/api/v2/admin/sport-fields' && method === 'GET') {
      const sport = url.searchParams.get('sport')
      await route.fulfill({
        json: {
          items: fields.filter((field) => field.sport === sport),
          next_cursor: null,
          has_more: false,
        },
      })
      return
    }
    if (url.pathname === '/api/v2/admin/sport-fields' && method === 'POST') {
      const body = request.postDataJSON() as {
        sport: string
        metric: string
        coefficient: number
      }
      const created = {
        id: `field-${fields.length + 1}`,
        sport: body.sport,
        metric: body.metric,
        coefficient: body.coefficient,
        created_at: '2026-12-29T12:00:00Z',
        updated_at: '2026-12-29T12:00:00Z',
      }
      fields = [...fields, created]
      await route.fulfill({ status: 201, json: created })
      return
    }
    if (url.pathname.startsWith('/api/v2/admin/sport-fields/')) {
      const id = url.pathname.split('/').at(-1) ?? ''
      if (method === 'PATCH') {
        const body = request.postDataJSON() as { coefficient: number }
        calls.patchedCoefficients.push(body.coefficient)
        const existing = fields.find((field) => field.id === id)
        const updated = {
          ...(existing ?? exerciseFields[0]),
          coefficient: body.coefficient,
        }
        fields = fields.map((field) => (field.id === id ? updated : field))
        await route.fulfill({ json: updated })
        return
      }
      if (method === 'DELETE') {
        calls.deletedFields.push(id)
        fields = fields.filter((field) => field.id !== id)
        await route.fulfill({ json: { message: 'Поле коэффициента удалено' } })
        return
      }
    }
    if (url.pathname === '/api/v2/admin/categories' && method === 'GET') {
      await route.fulfill({
        json: {
          items: [
            {
              id: 'category-1',
              code: 'AMATEUR',
              name: 'Любитель',
              coefficient: 1,
              sort_order: 1,
              created_at: '2026-12-29T12:00:00Z',
              updated_at: '2026-12-29T12:00:00Z',
            },
          ],
          next_cursor: null,
          has_more: false,
        },
      })
      return
    }
    if (url.pathname.startsWith('/api/v2/admin/categories/') && method === 'DELETE') {
      calls.deletedCategories.push(url.pathname.split('/').at(-1) ?? '')
      await route.fulfill({ json: { message: 'Категория удалена' } })
      return
    }
    if (url.pathname === '/api/v2/admin/rating-titles' && method === 'GET') {
      await route.fulfill({
        json: {
          items: [
            {
              id: 'title-1',
              sport: 'ALL',
              title: 'Новичок',
              color: '#6B7280',
              min_points: 0,
              created_at: '2026-12-29T12:00:00Z',
              updated_at: '2026-12-29T12:00:00Z',
            },
          ],
          next_cursor: null,
          has_more: false,
        },
      })
      return
    }
    if (url.pathname.startsWith('/api/v2/admin/rating-titles/') && method === 'DELETE') {
      calls.deletedTitles.push(url.pathname.split('/').at(-1) ?? '')
      await route.fulfill({ json: { message: 'Титул удалён' } })
      return
    }
    await route.abort()
  })
  return calls
}

test('пользователь видит таблицу лидеров, подсветку и профиль с графиком', async ({
  page,
}) => {
  await mockApi(page)
  await page.goto('/ratings')

  await expect(
    page.getByRole('heading', { name: 'Таблица лидеров' }),
  ).toBeVisible()
  await expect(page.getByText('carol')).toBeVisible()

  const ownRow = page.getByRole('link', { name: /bob_run/ })
  await expect(ownRow).toBeVisible()
  await expect(ownRow).toHaveClass(/leaderboard-row--me/)
  await expect(ownRow).toHaveAttribute('aria-current', 'true')
  await expect(ownRow).toContainText('вы')
  await expect(ownRow).toHaveAttribute('href', '/users/bob_run')

  await ownRow.click()
  await expect(page).toHaveURL(/\/users\/bob_run$/)
  await expect(
    page.getByRole('heading', { name: 'Петров Иван Петрович' }),
  ).toBeVisible()
  await expect(
    page.getByRole('img', { name: 'График рейтинга за 180 дней' }),
  ).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Достижения' })).toBeVisible()
  await expect(page.getByText('Первая тренировка')).toBeVisible()
})

test('профиль показывает компоновку с тренировками и переключает таблицу рейтинга', async ({
  page,
}) => {
  await mockApi(page)
  await page.goto('/profile')

  await expect(
    page.getByRole('heading', { name: 'bob_run' }),
  ).toBeVisible()
  await expect(
    page.getByRole('region', { name: 'Личная информация' }),
  ).toBeVisible()
  await expect(
    page.getByRole('heading', { name: 'Последние тренировки' }),
  ).toBeVisible()
  await expect(page.getByText('Утренняя пробежка')).toBeVisible()
  await expect(page.getByText('5,2 км')).toBeVisible()
  await expect(page.getByText('320 ккал')).toBeVisible()
  await expect(page.getByText('30 мин')).toBeVisible()
  await expect(
    page.getByRole('region', { name: 'Мой рейтинг' }),
  ).toContainText('Любитель')

  await page.getByRole('tab', { name: 'Таблица рейтинга' }).click()
  await expect(page.getByText('carol')).toBeVisible()
  await expect(
    page.getByRole('heading', { name: 'Таблица лидеров' }),
  ).toHaveCount(0)
})

test('администратор видит «Общее» и управляет коэффициентами', async ({
  page,
}) => {
  const calls = await mockApi(page, true)
  await page.goto('/admin')

  await expect(
    page.getByRole('heading', { name: 'Администрирование' }),
  ).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Общее' })).toBeVisible()
  await expect(page.locator('.admin-overview')).toContainText('42')
  await expect(page.getByRole('link', { name: 'Админка' })).toBeVisible()

  const coefficient = page.getByLabel('Коэффициент · Дистанция, км')
  await expect(coefficient).toBeVisible()
  await coefficient.fill('20')
  await page
    .getByRole('button', { name: 'Сохранить коэффициент: Дистанция, км' })
    .click()
  await expect.poll(() => calls.patchedCoefficients).toContain(20)

  await page.getByLabel('Метрика').selectOption('calories')
  await page.getByLabel('Коэффициент нового поля').fill('0.02')
  await page.getByRole('button', { name: 'Добавить поле' }).click()
  const deleteAdded = page.getByRole('button', {
    name: 'Удалить поле Калории, ккал',
  })
  await expect(deleteAdded).toBeVisible()
  await deleteAdded.click()
  await expect(deleteAdded).toHaveCount(0)
  await expect.poll(() => calls.deletedFields.length).toBeGreaterThan(0)

  await page.getByRole('tab', { name: 'Категории' }).click()
  await expect(page.getByRole('heading', { name: 'Категории' })).toBeVisible()
  await page.getByRole('tab', { name: 'Титулы' }).click()
  await expect(page.getByRole('heading', { name: 'Титулы' })).toBeVisible()
})
