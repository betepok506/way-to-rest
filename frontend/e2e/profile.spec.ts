import { expect, test } from '@playwright/test'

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
  region: 'Калининградская область',
  republic: null,
  city: 'Советск',
  time_zone: 'Europe/Moscow',
  first_name: 'Иван',
  last_name: 'Иванов',
  middle_name: 'Иванович',
  category: { code: 'AMATEUR', name: 'Любитель' },
  updated_at: '2026-12-22T00:00:00Z',
}

const ranking = {
  username: user.username,
  kind: 'ALL',
  rating: 120,
  position: 1,
  title: { name: 'Любитель', color: '#0369A1' },
  window_days: 90,
  history_days: 180,
  history: [
    { date: '2026-10-01', rating: 0 },
    { date: '2026-12-29', rating: 120 },
  ],
  achievements: [],
}

test('редактирование региона не отправляет устаревший город', async ({ page }) => {
  let submitted: Record<string, unknown> | null = null

  await page.route('**/api/v2/**', async (route) => {
    const request = route.request()
    if (request.method() === 'GET' && request.url().endsWith('/api/v2/user/me')) {
      await route.fulfill({ json: { user, profile, is_admin: false } })
      return
    }
    if (
      request.method() === 'GET' &&
      request.url().endsWith('/api/v2/rankings/meta')
    ) {
      await route.fulfill({
        json: {
          categories: [
            { code: 'AMATEUR', name: 'Любитель' },
            { code: 'KMS', name: 'КМС' },
          ],
          cities: ['Советск'],
          window_days: 90,
          history_days: 180,
        },
      })
      return
    }
    if (
      request.method() === 'GET' &&
      request.url().endsWith(`/api/v2/rankings/users/${user.username}`)
    ) {
      await route.fulfill({ json: ranking })
      return
    }
    if (
      request.method() === 'PATCH' &&
      request.url().endsWith('/api/v2/user/profile')
    ) {
      submitted = request.postDataJSON() as Record<string, unknown>
      await route.fulfill({
        json: {
          ...profile,
          region: null,
          republic: 'Татарстан',
          city: 'Казань',
          updated_at: '2026-12-23T00:00:00Z',
        },
      })
      return
    }
    await route.abort()
  })

  await page.addInitScript(() => {
    window.sessionStorage.setItem(
      'waytorest.auth.tokens',
      JSON.stringify({
        access_token: 'e2e-access',
        refresh_token: 'e2e-refresh',
        token_type: 'Bearer',
        access_expires_at: '2099-01-01T00:00:00Z',
        refresh_expires_at: '2099-01-02T00:00:00Z',
      }),
    )
  })

  await page.goto('/profile')
  await page.getByRole('link', { name: 'Редактировать профиль' }).click()
  await expect(page.getByRole('heading', { name: 'Редактирование профиля' })).toBeVisible()

  await page.getByRole('combobox', { name: 'Регион' }).selectOption(
    'republic:Татарстан',
  )
  await expect(page.getByRole('combobox', { name: 'Город' })).toHaveValue('')
  await expect(page.getByRole('status')).toContainText(
    'Город очищен: он не относится к выбранному региону.',
  )

  await page.getByRole('combobox', { name: 'Город' }).selectOption('Казань')
  await page.getByRole('button', { name: 'Сохранить изменения' }).click()

  await expect(page.getByText('Профиль обновлён.')).toBeVisible()
  expect(submitted).toMatchObject({
    republic: 'Татарстан',
    city: 'Казань',
    clear_fields: ['region'],
  })
  expect(submitted).not.toHaveProperty('region')
  await expect(page.getByText('Республика Татарстан')).toBeVisible()
  await expect(page.getByText('Казань')).toBeVisible()
})
