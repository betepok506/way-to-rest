import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'

const fixtureGpx = fileURLToPath(
  new URL('../../tests/fixtures/workouts/run.gpx', import.meta.url),
)

const user = {
  id: '00000000-0000-0000-0000-000000000001',
  username: 'runner_ivan',
  email: 'ivan@example.com',
  is_active: true,
  created_at: '2026-12-22T00:00:00Z',
  updated_at: '2026-12-22T00:00:00Z',
}

const profile = {
  user_id: user.id,
  country: 'Россия',
  region: null,
  republic: null,
  city: null,
  time_zone: 'Europe/Moscow',
  updated_at: '2026-12-22T00:00:00Z',
}

const tokens = {
  access_token: 'e2e-access',
  refresh_token: 'e2e-refresh',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

const runningWorkout = {
  id: '44444444-4444-4444-4444-444444444441',
  user_id: user.id,
  kind: 'RUNNING',
  title: 'Утренняя пробежка',
  source: 'GPX',
  imported_at: '2026-12-28T09:10:00Z',
  started_at: '2026-12-28T07:00:00Z',
  duration_minutes: 10,
  moving_time_seconds: 600,
  calories: 95,
  distance_km: 1.5,
  total_volume_kg: null,
  elevation_gain_m: 30,
  average_heart_rate: 144,
  max_heart_rate: 149,
  average_speed_kmh: 9,
  max_speed_kmh: 9.5,
  details: {},
  notes: null,
  created_at: '2026-12-28T09:10:00Z',
  updated_at: '2026-12-28T09:10:00Z',
}

const cyclingWorkout = {
  id: '44444444-4444-4444-4444-444444444442',
  user_id: user.id,
  kind: 'CYCLING',
  title: 'Велопрогулка',
  source: 'TCX',
  imported_at: '2026-12-27T12:10:00Z',
  started_at: '2026-12-27T11:00:00Z',
  duration_minutes: 60,
  moving_time_seconds: 3600,
  calories: 480,
  distance_km: 25,
  total_volume_kg: null,
  elevation_gain_m: 120,
  average_heart_rate: null,
  max_heart_rate: null,
  average_speed_kmh: 25,
  max_speed_kmh: 32,
  details: {},
  notes: null,
  created_at: '2026-12-27T12:10:00Z',
  updated_at: '2026-12-27T12:10:00Z',
}

const importedWorkout = {
  ...runningWorkout,
  id: '44444444-4444-4444-4444-444444444443',
  title: 'Тестовый импорт',
  imported_at: '2026-12-29T12:00:00Z',
  created_at: '2026-12-29T12:00:00Z',
  updated_at: '2026-12-29T12:00:00Z',
  track: {
    route: [
      [54.1876, 45.1778],
      [54.1881, 45.1792],
      [54.1872, 45.18],
    ],
    samples: {
      time_s: [0, 300, 600],
      distance_m: [0, 750, 1500],
      elevation_m: [150, 156, 164],
      heart_rate: [135, 145, 150],
    },
    splits: [
      {
        index: 1,
        distance_km: 1,
        duration_seconds: 400,
        pace_seconds_per_km: 400,
        average_heart_rate: 142,
      },
    ],
    has_gps: true,
    point_count: 3,
    file_name: 'run.gpx',
  },
}

const workoutSummary = {
  totals: {
    workouts_count: 2,
    duration_minutes: 70,
    distance_km: 26.5,
    calories: 575,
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
      duration_minutes: 10,
      distance_km: 1.5,
      calories: 95,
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
      duration_minutes: 10,
      distance_km: 1.5,
      calories: 95,
    },
  ],
}

const tilePng = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUB' +
    'AScY42YAAAAASUVORK5CYII=',
  'base64',
)

interface WorkoutCalls {
  listUrls: string[]
  importBody: string | null
}

async function mockWorkoutApi(page: Page): Promise<WorkoutCalls> {
  const calls: WorkoutCalls = { listUrls: [], importBody: null }
  await page.addInitScript((stored: string) => {
    window.sessionStorage.setItem('waytorest.auth.tokens', stored)
  }, JSON.stringify(tokens))

  await page.route(/tile\.openstreetmap\.org/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'image/png',
      body: tilePng,
    })
  })

  await page.route('**/api/v2/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())

    if (url.pathname === '/api/v2/user/me') {
      await route.fulfill({ json: { user, profile } })
      return
    }

    if (url.pathname === '/api/v2/workouts' && request.method() === 'GET') {
      calls.listUrls.push(url.toString())
      const kind = url.searchParams.get('kind')
      const source = url.searchParams.get('source')
      const items = [runningWorkout, cyclingWorkout].filter(
        (workout) =>
          (!kind || workout.kind === kind) &&
          (!source || workout.source === source),
      )
      await route.fulfill({
        json: { items, next_cursor: null, has_more: false },
      })
      return
    }

    if (
      url.pathname === '/api/v2/workouts/summary' &&
      request.method() === 'GET'
    ) {
      await route.fulfill({ json: workoutSummary })
      return
    }

    if (
      url.pathname === '/api/v2/workouts/import' &&
      request.method() === 'POST'
    ) {
      calls.importBody = request.postDataBuffer()?.toString('utf8') ?? null
      await route.fulfill({
        status: 201,
        json: {
          workout: importedWorkout,
          already_imported: false,
          warnings: [],
        },
      })
      return
    }

    if (
      url.pathname === `/api/v2/workouts/${importedWorkout.id}` &&
      request.method() === 'GET'
    ) {
      await route.fulfill({ json: importedWorkout })
      return
    }

    await route.abort()
  })

  return calls
}

test('авторизованный пользователь видит список и фильтрует тренировки', async ({
  page,
}) => {
  const calls = await mockWorkoutApi(page)
  await page.goto('/workouts')

  await expect(
    page.getByRole('heading', { name: 'Тренировки', exact: true }),
  ).toBeVisible()
  await expect(page.getByRole('link', { name: 'Тренировки' })).toBeVisible()
  await expect(
    page.locator('.app-shell.theme-workouts'),
  ).toHaveClass(/theme-workouts/)
  await expect(
    page.getByRole('region', { name: 'Сводка тренировок' }),
  ).toBeVisible()
  await expect(
    page.getByRole('region', { name: 'Сводка тренировок' }),
  ).toContainText('2')
  await expect(
    page.getByRole('heading', { name: 'Активность по видам' }),
  ).toBeVisible()
  await expect(page.getByRole('link', { name: 'Утренняя пробежка' })).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Велопрогулка' }),
  ).toBeVisible()
  await expect(
    page.getByRole('table', { name: 'Список тренировок' }),
  ).toBeVisible()
  expect(calls.listUrls[0]).toContain('limit=20')

  await page.getByLabel('Вид', { exact: true }).selectOption('CYCLING')
  await page.getByLabel('Источник', { exact: true }).selectOption('TCX')
  await page.getByRole('button', { name: 'Применить' }).click()

  await expect(
    page.getByRole('link', { name: 'Велопрогулка' }),
  ).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Утренняя пробежка' }),
  ).toHaveCount(0)
  await expect.poll(() => calls.listUrls.length).toBeGreaterThanOrEqual(2)
  const filtered = new URL(calls.listUrls[calls.listUrls.length - 1])
  expect(filtered.searchParams.get('kind')).toBe('CYCLING')
  expect(filtered.searchParams.get('source')).toBe('TCX')
  expect(filtered.searchParams.get('limit')).toBe('20')
})

test('импорт GPX открывает деталь с маршрутом, графиками и сплитами', async ({
  page,
}) => {
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  const calls = await mockWorkoutApi(page)

  await page.goto('/workouts/import')
  await expect(
    page.getByRole('heading', { name: 'Загрузите файл активности' }),
  ).toBeVisible()

  await page.getByLabel('Файл тренировки').setInputFiles(fixtureGpx)
  await page.getByLabel('Название (необязательно)').fill('Тестовый импорт')
  await page.getByLabel('Вид тренировки').selectOption('RUNNING')
  await page.getByRole('button', { name: 'Импортировать' }).click()

  await expect(page).toHaveURL(
    `/workouts/${importedWorkout.id}`,
  )
  await expect(page.getByText('Тренировка импортирована.')).toBeVisible()
  await expect(
    page.getByRole('heading', { name: 'Тестовый импорт' }),
  ).toBeVisible()
  await expect(page.getByText('Файл GPX · run.gpx')).toBeVisible()
  await expect(page.getByText('1,5 км')).toBeVisible()
  await expect(page.getByText('10 мин')).toBeVisible()

  const map = page.getByRole('region', { name: 'Маршрут тренировки' })
  await expect(map).toBeVisible()
  await expect(map.locator('.leaflet-overlay-pane path')).toHaveCount(1)
  await expect(map.locator('.leaflet-tile-loaded').first()).toBeVisible()
  await expect(map.locator('.leaflet-control-scale')).toBeVisible()

  await expect(
    page.getByRole('img', { name: 'График высоты по дистанции' }),
  ).toBeVisible()
  await expect(
    page.getByRole('img', { name: 'График пульса по дистанции' }),
  ).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Сплиты' })).toBeVisible()
  await expect(page.locator('table.workout-table tbody tr')).toHaveCount(1)

  expect(calls.importBody).not.toBeNull()
  expect(calls.importBody).toContain('filename="run.gpx"')
  expect(calls.importBody).toContain('name="title"')
  expect(calls.importBody).toContain('Тестовый импорт')
  expect(calls.importBody).toContain('RUNNING')
  expect(pageErrors).toEqual([])
})

test('гость перенаправляется со списка тренировок на вход', async ({ page }) => {
  await page.goto('/workouts')
  await expect(page).toHaveURL(/\/login$/)
})
