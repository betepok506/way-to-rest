import { expect, test, type Locator, type Page } from '@playwright/test'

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
  updated_at: '2026-12-22T00:00:00Z',
}

const tokens = {
  access_token: 'e2e-access',
  refresh_token: 'e2e-refresh',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

interface AuthCalls {
  loginBody: unknown
  authHeaders: Array<string | undefined>
}

async function mockAuthApi(page: Page): Promise<AuthCalls> {
  const calls: AuthCalls = { loginBody: null, authHeaders: [] }
  await page.route('**/api/v2/**', async (route) => {
    const request = route.request()
    if (
      request.method() === 'POST' &&
      request.url().endsWith('/api/v2/auth/login')
    ) {
      calls.loginBody = request.postDataJSON()
      await route.fulfill({ json: tokens })
      return
    }
    if (
      request.method() === 'GET' &&
      request.url().endsWith('/api/v2/user/me')
    ) {
      calls.authHeaders.push(request.headers().authorization)
      await route.fulfill({ json: { user, profile } })
      return
    }
    await route.abort()
  })
  return calls
}

async function expectVisibleFocus(locator: Locator) {
  await expect(locator).toBeFocused()
  const outline = await locator.evaluate((element) => {
    const style = window.getComputedStyle(element)
    return { style: style.outlineStyle, width: style.outlineWidth }
  })
  expect(outline.style).not.toBe('none')
  expect(outline.width).not.toBe('0px')
}

async function expectNoHorizontalOverflow(page: Page) {
  const widths = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    viewport: window.innerWidth,
  }))
  expect(widths.scroll).toBeLessThanOrEqual(widths.viewport)
}

test('вход с клавиатуры на 320 px возвращает на защищённый маршрут и сохраняет сессию', async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 720 })
  const calls = await mockAuthApi(page)

  await page.goto('/profile')
  await expect(page).toHaveURL(/\/login$/)
  await expectNoHorizontalOverflow(page)

  const loginInput = page.getByLabel('Логин или email')
  await expect(loginInput).toBeFocused()
  await page.keyboard.type('runner_ivan')
  await page.keyboard.press('Tab')

  const password = page.getByLabel('Пароль', { exact: true })
  await expect(password).toBeFocused()
  await expectVisibleFocus(password)
  await page.keyboard.type('Secret123')
  await page.keyboard.press('Tab')

  const toggle = page.getByRole('button', { name: 'Показать пароль' })
  await expect(toggle).toBeFocused()
  await expectVisibleFocus(toggle)
  await page.keyboard.press('Tab')

  const submit = page.getByRole('button', { name: 'Войти' })
  await expect(submit).toBeFocused()
  await expectVisibleFocus(submit)
  await page.keyboard.press('Enter')

  await expect(page).toHaveURL(/\/profile$/)
  await expect(
    page.getByRole('heading', { name: 'runner_ivan' }),
  ).toBeVisible()
  await expectNoHorizontalOverflow(page)
  expect(calls.loginBody).toEqual({
    login: 'runner_ivan',
    password: 'Secret123',
  })
  expect(calls.authHeaders).toEqual(['Bearer e2e-access'])

  const stored = await page.evaluate(() => ({
    session: window.sessionStorage.getItem('waytorest.auth.tokens'),
    local: window.localStorage.getItem('waytorest.auth.tokens'),
    href: window.location.href,
  }))
  expect(stored.session).toContain('e2e-access')
  expect(stored.local).toBeNull()
  expect(stored.href).not.toContain('e2e-access')

  await page.reload()
  await expect(
    page.getByRole('heading', { name: 'runner_ivan' }),
  ).toBeVisible()
  expect(calls.authHeaders.length).toBeGreaterThanOrEqual(2)

  await page.getByRole('link', { name: 'Редактировать профиль' }).click()
  await expect(
    page.getByRole('heading', { name: 'Редактирование профиля' }),
  ).toBeVisible()
  await expectNoHorizontalOverflow(page)
})

test('регистрация доступна с клавиатуры на 320 px', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 })
  await mockAuthApi(page)

  await page.goto('/register')
  await expect(page).toHaveURL(/\/register$/)
  await expectNoHorizontalOverflow(page)

  const username = page.getByLabel('Имя пользователя')
  await expect(username).toBeFocused()
  await page.keyboard.type('new_runner')
  await page.keyboard.press('Tab')

  const email = page.getByLabel('Email')
  await expect(email).toBeFocused()
  await expectVisibleFocus(email)
  await page.keyboard.type('new@example.com')
  await page.keyboard.press('Tab')

  const password = page.getByLabel('Пароль', { exact: true })
  await expect(password).toBeFocused()
  await expectVisibleFocus(password)
  await page.keyboard.type('Secret123')
  await page.keyboard.press('Tab')

  const passwordToggle = page
    .getByLabel('Пароль', { exact: true })
    .locator('..')
    .getByRole('button', { name: 'Показать пароль' })
  await expect(passwordToggle).toBeFocused()
  await page.keyboard.press('Tab')

  const confirm = page.getByLabel('Повторите пароль')
  await expect(confirm).toBeFocused()
  await expectVisibleFocus(confirm)
  await page.keyboard.type('Secret123')
  await page.keyboard.press('Tab')

  const confirmToggle = page
    .getByLabel('Повторите пароль')
    .locator('..')
    .getByRole('button', { name: 'Показать пароль' })
  await expect(confirmToggle).toBeFocused()
  await page.keyboard.press('Tab')

  const submit = page.getByRole('button', { name: 'Зарегистрироваться' })
  await expect(submit).toBeFocused()
  await expectVisibleFocus(submit)
  await expectNoHorizontalOverflow(page)
})
