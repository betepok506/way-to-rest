import { expect, test, type Page } from '@playwright/test'

const sportType = {
  id: '11111111-1111-1111-1111-111111111111',
  code: 'ATHLETICS',
  name: 'Лёгкая атлетика и бег',
  sort_order: 1,
}

const fullAddress =
  '23, улица Льва Толстого, Ленинский район, Саранск, ' +
  'городской округ Саранск, Мордовия, Россия'
const shortAddress = '23, улица Льва Толстого, Ленинский район'
const longDescription = (
  'Длинное описание события для проверки ' +
  'сворачивания. '
).repeat(16).trim()

function event(
  id: string,
  name: string,
  latitude: number,
  longitude: number,
  overrides: Partial<Record<string, unknown>> = {},
) {
  return {
    id,
    author_id: '22222222-2222-2222-2222-222222222222',
    author_username: 'runner_ivan',
    name,
    description: 'Событие для проверки карты',
    sport_type_id: sportType.id,
    sport_type_code: sportType.code,
    sport_type_name: sportType.name,
    access_type: 'OPEN',
    starts_at: '2026-12-27T09:00:00Z',
    ends_at: '2026-12-27T11:00:00Z',
    time_zone: 'Europe/Moscow',
    place_name: 'Парк культуры',
    address: 'Саранск, Советская улица, 1',
    latitude,
    longitude,
    equipment: null,
    restrictions: null,
    max_participants: 10,
    participants_count: 4,
    distance_km: null,
    created_at: '2026-12-20T09:00:00Z',
    updated_at: '2026-12-20T09:00:00Z',
    community_id: null,
    community_name: null,
    ...overrides,
  }
}

const events = [
  event(
    '33333333-3333-3333-3333-333333333331',
    'Утренняя пробежка',
    54.1876,
    45.1778,
  ),
  event(
    '33333333-3333-3333-3333-333333333332',
    'Вечерняя прогулка',
    54.182,
    45.184,
    { place_name: null, address: fullAddress, description: longDescription },
  ),
]

async function mockMapApi(page: Page, items: Array<Record<string, unknown>>) {
  const eventRequests: URL[] = []
  await page.route(/tile\.openstreetmap\.org/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'image/png',
      body: Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUB' +
          'AScY42YAAAAASUVORK5CYII=',
        'base64',
      ),
    })
  })
  await page.route('**/api/v2/sport-types*', async (route) => {
    await route.fulfill({
      json: { items: [sportType], next_cursor: null, has_more: false },
    })
  })
  await page.route('**/api/v2/events*', async (route) => {
    const url = new URL(route.request().url())
    eventRequests.push(url)
    await route.fulfill({
      json: {
        items,
        next_cursor: null,
        has_more: false,
      },
    })
  })
  return { eventRequests }
}

test('гость видит карту и выбирает событие', async ({ page }) => {
  const { eventRequests } = await mockMapApi(page, events)
  await page.goto('/map')

  await expect(page.getByRole('heading', { name: 'Карта событий' })).toBeAttached()
  await expect(page.getByRole('link', { name: 'Войти' })).toBeVisible()
  await expect(page.getByRole('option', { name: sportType.name })).toBeAttached()
  await expect(page.getByText('Утренняя пробежка')).toBeVisible()
  await expect(page.locator('.leaflet-marker-icon')).toHaveCount(2)
  await expect(page.locator('.leaflet-control-attribution')).toHaveCount(0)
  await expect(
    page.getByRole('img', { name: 'Фото события пока не добавлено' }),
  ).toHaveCount(2)
  await expect(page.getByText('Парк культуры').first()).toBeVisible()
  await expect(page.getByText('Советская улица, 1').first()).toBeVisible()
  await expect(page.getByText(shortAddress)).toBeVisible()
  await expect(page.getByText(/городской округ Саранск/)).toHaveCount(0)

  await page.locator('.leaflet-marker-icon[title="Утренняя пробежка"]').click()
  await expect(page.locator('.map-popup')).toHaveCount(1)
  await expect(page.locator('.map-popup')).toContainText('Парк культуры')
  await expect(page.locator('.map-popup')).toContainText(
    'Советская улица, 1',
  )

  await page.getByRole('button', { name: 'Закрыть ленту событий' }).click()
  await expect(page.getByRole('button', { name: /Лента событий/ })).toBeVisible()
  await page.getByRole('button', { name: /Лента событий/ }).click()
  await expect(
    page.locator('.event-card').getByText('Утренняя пробежка'),
  ).toBeVisible()

  expect(eventRequests[0].searchParams.has('min_latitude')).toBe(true)
  expect(eventRequests[0].searchParams.get('limit')).toBe('100')

  await page.getByRole('link', { name: 'Войти' }).click()
  await expect(page.getByRole('heading', { name: 'С возвращением' })).toBeVisible()
  await expect(
    page.getByRole('link', {
      name: 'Смотреть карту событий без входа',
    }),
  ).toBeVisible()
  await page.goBack()

  await expect(
    page.locator('.event-card').getByText('Утренняя пробежка'),
  ).toBeVisible()
  await page.locator('.leaflet-marker-icon[title="Вечерняя прогулка"]').click()
  await expect(
    page.getByRole('heading', { name: 'Вечерняя прогулка' }),
  ).toBeVisible()
  await expect(page.locator('.map-popup')).toHaveCount(1)
  await expect(page.locator('.map-popup')).toContainText(shortAddress)
  await expect(page.locator('.map-popup')).not.toContainText(
    'городской округ Саранск',
  )
  await expect(
    page.getByRole('img', { name: 'Фото события пока не добавлено' }),
  ).toHaveCount(3)
  await expect(page.locator('.event-details__grid dt')).toHaveText([
    'Вид спорта',
    'Когда',
    'Где',
    'Адрес',
    'Автор',
    'Доступность',
    'Участники',
  ])
  await expect(page.locator('.event-details')).toContainText(shortAddress)
  await expect(page.locator('.event-details')).toContainText('Не указано')
  const descriptionToggle = page.getByRole('button', {
    name: 'Показать полностью: описание',
  })
  await expect(descriptionToggle).toBeVisible()
  await descriptionToggle.click()
  await expect(
    page.getByRole('button', { name: 'Свернуть описание' }),
  ).toBeVisible()

  await page.getByLabel('Поиск по названию').fill('бег')
  await page.getByRole('button', { name: 'Применить' }).click()
  await expect
    .poll(() =>
      eventRequests.some((url) => url.searchParams.get('q') === 'бег'),
    )
    .toBe(true)
})

test('сворачивает и разворачивает тексты', async ({ page }) => {
  const longName =
    'Очень длинное название события, ' +
    'которое не помещается в две строки ' +
    'и должно сворачиваться с помощью кнопки'
  const longEvent = event(
    '33333333-3333-3333-3333-333333333333',
    longName,
    54.1876,
    45.1778,
    { place_name: null, address: fullAddress, description: longDescription },
  )
  await mockMapApi(page, [longEvent])

  await page.goto('/map')
  const card = page.locator('.event-card')
  const titleToggle = card.getByRole('button', {
    name: 'Показать полностью: название',
  })
  await expect(titleToggle).toBeVisible()
  await titleToggle.click()
  await expect(
    card.getByRole('button', { name: 'Свернуть название' }),
  ).toBeVisible()
  await expect(card.locator('.event-card__select')).toHaveAttribute(
    'aria-pressed',
    'false',
  )

  await card.locator('.event-card__select').click()
  await expect(
    page.getByRole('heading', { name: longName }),
  ).toBeVisible()
  const details = page.locator('.event-details')
  const descriptionToggle = details.getByRole('button', {
    name: 'Показать полностью: описание',
  })
  await expect(descriptionToggle).toBeVisible()
  await descriptionToggle.click()
  await expect(
    details.getByRole('button', { name: 'Свернуть описание' }),
  ).toBeVisible()
})

test('карта не создаёт горизонтальную прокрутку на 320–390 px', async ({
  page,
}) => {
  await mockMapApi(page, events)

  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 800 })
    await page.goto('/map')
    await expect(
      page.getByRole('heading', { name: 'Карта событий' }),
    ).toBeAttached()
    await expect(page.getByText('Утренняя пробежка')).toBeAttached()
    await expect(page.locator('.leaflet-marker-icon')).toHaveCount(2)

    const metrics = await page.evaluate(() => ({
      innerWidth: window.innerWidth,
      documentScrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth,
    }))
    expect(metrics.documentScrollWidth).toBeLessThanOrEqual(metrics.innerWidth)
    expect(metrics.bodyScrollWidth).toBeLessThanOrEqual(metrics.innerWidth)
  }
})
