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
  region: 'Мордовия',
  republic: 'Мордовия',
  city: 'Саранск',
  time_zone: 'Europe/Moscow',
  updated_at: '2026-12-22T00:00:00Z',
}

const sportType = {
  id: '11111111-1111-1111-1111-111111111111',
  code: 'ATHLETICS',
  name: 'Лёгкая атлетика и бег',
  sort_order: 1,
}

const tokens = {
  access_token: 'e2e-access',
  refresh_token: 'e2e-refresh',
  token_type: 'Bearer',
  access_expires_at: '2099-01-01T00:00:00Z',
  refresh_expires_at: '2099-01-02T00:00:00Z',
}

interface MockState {
  submitted: Array<Record<string, unknown>>
  loginBodies: Array<Record<string, unknown>>
  geocodeQueries: Array<{ latitude: number; longitude: number }>
}

interface MockApiOptions {
  createEventError?: {
    status: number
    body: Record<string, unknown>
  }
  events?: Array<Record<string, unknown>>
  guest?: boolean
}

function eventFromPayload(
  payload: Record<string, unknown>,
  id: string,
): Record<string, unknown> {
  return {
    id,
    author_id: user.id,
    author_username: user.username,
    name: payload.name,
    description: payload.description,
    sport_type_id: payload.sport_type_id,
    sport_type_code: sportType.code,
    sport_type_name: sportType.name,
    access_type: payload.access_type,
    starts_at: payload.starts_at,
    ends_at: payload.ends_at,
    time_zone: payload.time_zone,
    place_name: payload.place_name,
    address: payload.address,
    latitude: payload.latitude,
    longitude: payload.longitude,
    equipment: payload.equipment,
    restrictions: payload.restrictions,
    max_participants: payload.max_participants,
    participants_count: 0,
    distance_km: null,
    created_at: '2026-12-26T10:00:00Z',
    updated_at: '2026-12-26T10:00:00Z',
    community_id: null,
    community_name: null,
  }
}

function existingEvent(name = 'Существующее событие') {
  return eventFromPayload(
    {
      name,
      description: 'Событие для проверки маркера',
      sport_type_id: sportType.id,
      access_type: 'OPEN',
      starts_at: '2099-01-01T07:00:00Z',
      ends_at: '2099-01-01T08:00:00Z',
      time_zone: 'Europe/Moscow',
      place_name: 'Парк культуры',
      address: 'Саранск, Советская улица, 1',
      latitude: 54.1876,
      longitude: 45.1778,
      equipment: null,
      restrictions: null,
      max_participants: null,
    },
    'existing-event-1',
  )
}

async function mockApi(
  page: Page,
  options: MockApiOptions = {},
): Promise<MockState> {
  const state: MockState = {
    submitted: [],
    loginBodies: [],
    geocodeQueries: [],
  }
  let created: Record<string, unknown> | null = null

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

  await page.route('**/api/v2/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())

    if (
      request.method() === 'POST' &&
      url.pathname === '/api/v2/auth/login'
    ) {
      state.loginBodies.push(
        request.postDataJSON() as Record<string, unknown>,
      )
      await route.fulfill({ json: tokens })
      return
    }
    if (
      request.method() === 'GET' &&
      url.pathname === '/api/v2/user/me'
    ) {
      await route.fulfill({ json: { user, profile } })
      return
    }
    if (
      request.method() === 'GET' &&
      url.pathname === '/api/v2/sport-types'
    ) {
      await route.fulfill({
        json: { items: [sportType], next_cursor: null, has_more: false },
      })
      return
    }
    if (
      request.method() === 'GET' &&
      url.pathname === '/api/v2/geocoding/reverse'
    ) {
      state.geocodeQueries.push({
        latitude: Number(url.searchParams.get('latitude')),
        longitude: Number(url.searchParams.get('longitude')),
      })
      await route.fulfill({
        json: {
          address: 'улица Ленина, Саранск, Мордовия, Россия',
        },
      })
      return
    }
    if (
      request.method() === 'GET' &&
      url.pathname === '/api/v2/events'
    ) {
      await route.fulfill({
        json: {
          items: [...(options.events ?? []), ...(created ? [created] : [])],
          next_cursor: null,
          has_more: false,
        },
      })
      return
    }
    if (
      request.method() === 'POST' &&
      url.pathname === '/api/v2/events'
    ) {
      const payload = request.postDataJSON() as Record<string, unknown>
      state.submitted.push(payload)
      if (options.createEventError) {
        await route.fulfill({
          status: options.createEventError.status,
          json: options.createEventError.body,
        })
        return
      }
      created = eventFromPayload(payload, 'created-event-1')
      await route.fulfill({ status: 201, json: created })
      return
    }
    await route.abort()
  })

  if (!options.guest) {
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
  }

  return state
}

async function freeMapPoint(page: Page) {
  await expect(page.locator('.leaflet-container')).toBeVisible()
  const map = page.locator('.event-map')
  const box = await map.boundingBox()
  if (!box) {
    throw new Error('Карта не имеет размеров')
  }
  return {
    x: box.x + box.width - 200,
    y: box.y + box.height / 2,
  }
}

async function tileZoom(map: Locator) {
  const source = await map
    .locator('.leaflet-tile')
    .first()
    .getAttribute('src')
  if (!source) {
    throw new Error('У карты нет тайлов')
  }
  const match = /\/(\d+)\/\d+\/\d+\.png/.exec(source)
  if (!match) {
    throw new Error(`Не удалось определить масштаб карты: ${source}`)
  }
  return Number(match[1])
}

async function markerAnchor(marker: Locator) {
  const box = await marker.boundingBox()
  if (!box) {
    throw new Error('Маркер не имеет размеров')
  }
  return {
    x: box.x + box.width / 2,
    y: box.y + box.height,
  }
}

async function fillRequiredFields(
  page: Page,
  name: string,
) {
  await page.getByLabel('Название', { exact: true }).fill(name)
  await page.getByLabel('Описание').fill('Событие для проверки карты')
  await page.getByLabel('Вид спорта').selectOption(sportType.id)
  const startsAt = page.getByRole('group', { name: 'Начало' })
  await startsAt.getByLabel('Дата').fill('2099-01-01')
  await startsAt.getByLabel('Время').fill('10:00')
  const endsAt = page.getByRole('group', { name: 'Окончание' })
  await endsAt.getByLabel('Дата').fill('2099-01-01')
  await endsAt.getByLabel('Время').fill('11:00')
}

test('создаёт событие из точки на карте и показывает его в ленте', async ({
  page,
}) => {
  const state = await mockApi(page)

  await page.goto('/map')
  await expect(
    page.getByRole('heading', { name: 'Карта событий' }),
  ).toBeAttached()
  await expect(page.locator('.leaflet-control-attribution')).toHaveCount(0)
  const map = page.locator('.event-map')
  await expect(map.locator('.leaflet-tile').first()).toBeVisible()
  const zoomBefore = await tileZoom(map)
  const mapPoint = await freeMapPoint(page)
  await page.mouse.click(mapPoint.x, mapPoint.y)
  await expect(
    page.getByRole('button', { name: 'Создать событие здесь' }),
  ).toHaveCount(0)
  await page.mouse.dblclick(mapPoint.x, mapPoint.y)
  await expect(
    page.getByRole('button', { name: 'Создать событие здесь' }),
  ).toBeVisible()
  await page.waitForTimeout(500)
  expect(await tileZoom(map)).toBe(zoomBefore)

  await page.getByRole('button', { name: 'Создать событие здесь' }).click()
  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toBeVisible()
  await expect(page.locator('.leaflet-control-attribution')).toHaveCount(0)

  await expect(page.getByLabel('Адрес')).toHaveValue(
    'улица Ленина, Саранск, Мордовия, Россия',
  )
  const placeBox = await page
    .locator('.event-create-section--place')
    .boundingBox()
  const mapBox = await page.locator('.event-create-map-panel').boundingBox()
  const mainBox = await page
    .locator('.event-create-section--main')
    .boundingBox()
  expect(placeBox).not.toBeNull()
  expect(mapBox).not.toBeNull()
  expect(mainBox).not.toBeNull()
  expect(mapBox?.x ?? 0).toBeLessThan(mainBox?.x ?? 0)
  expect(placeBox?.x ?? 0).toBeLessThan(mainBox?.x ?? 0)
  expect(Math.abs((placeBox?.x ?? 0) - (mapBox?.x ?? 0))).toBeLessThan(2)
  expect(placeBox?.y ?? 0).toBeGreaterThanOrEqual(
    (mapBox?.y ?? 0) + (mapBox?.height ?? 0) - 1,
  )
  expect(mapBox?.width ?? 0).toBeGreaterThan(mainBox?.width ?? 0)

  await fillRequiredFields(page, 'Пробежка у реки')
  await page.getByRole('button', { name: 'Создать событие' }).click()

  await expect(
    page.getByText('Событие создано и показано на карте.'),
  ).toBeVisible()
  await expect(page.getByText('Пробежка у реки').first()).toBeVisible()
  await expect(page.getByText('улица Ленина').first()).toBeVisible()
  await expect(page.getByText(/Саранск, Мордовия/)).toHaveCount(0)
  await expect(page.locator('.leaflet-marker-icon')).toHaveCount(1)

  expect(state.submitted).toHaveLength(1)
  const payload = state.submitted[0]
  expect(payload).toMatchObject({
    name: 'Пробежка у реки',
    sport_type_id: sportType.id,
    access_type: 'OPEN',
    starts_at: '2099-01-01T07:00:00.000Z',
    ends_at: '2099-01-01T08:00:00.000Z',
    time_zone: 'Europe/Moscow',
    address: 'улица Ленина, Саранск, Мордовия, Россия',
  })
  expect(payload).not.toHaveProperty('author_id')
  expect(payload).not.toHaveProperty('community_id')
})

test('клик по маркеру события выбирает событие и не открывает создание', async ({
  page,
}) => {
  await mockApi(page, { events: [existingEvent()] })

  await page.goto('/map')
  const marker = page.locator(
    '.leaflet-marker-icon[title="Существующее событие"]',
  )
  await expect(marker).toHaveCount(1)
  await expect(marker).toHaveAttribute('tabindex', '0')

  await marker.click()

  await expect(
    page.getByRole('heading', { name: 'Существующее событие' }),
  ).toBeVisible()
  await expect(page.locator('.map-popup')).toHaveCount(1)
  await expect(
    page.getByRole('button', { name: 'Создать событие здесь' }),
  ).toHaveCount(0)
  await expect(page).toHaveURL(/\/map$/)
  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toHaveCount(0)

  await page.locator('.leaflet-popup-close-button').click()
  await expect(page.locator('.map-popup')).toHaveCount(0)
  await marker.focus()
  await page.keyboard.press('Enter')
  await expect(page.locator('.map-popup')).toHaveCount(1)
})

test('гость после входа возвращается на /events/new с координатами из query', async ({
  page,
}) => {
  const state = await mockApi(page, { guest: true })

  await page.goto('/events/new?lat=54.1876&lng=45.1778')
  await expect(page).toHaveURL(/\/login$/)
  await expect(
    page.getByRole('heading', { name: 'С возвращением' }),
  ).toBeVisible()

  await page.getByLabel('Логин или email').fill('runner_ivan')
  await page.getByLabel('Пароль', { exact: true }).fill('Secret123')
  await page.getByRole('button', { name: 'Войти' }).click()

  await expect(page).toHaveURL(
    /\/events\/new\?lat=54\.1876&lng=45\.1778$/,
  )
  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toBeVisible()
  await expect(
    page.locator('.event-location-picker .leaflet-marker-icon'),
  ).toHaveCount(1)
  await expect(page.getByLabel('Адрес')).toHaveValue(
    'улица Ленина, Саранск, Мордовия, Россия',
  )
  await expect(page.getByLabel('Широта')).toHaveCount(0)
  await expect(page.getByLabel('Долгота')).toHaveCount(0)
  await expect(
    page.getByText('Название, активный вид спорта и формат участия.'),
  ).toHaveCount(0)
  await expect(
    page.getByText(
      'Время указывается в выбранном часовом поясе и сохраняется в UTC.',
    ),
  ).toHaveCount(0)
  await expect(
    page.getByRole('combobox', { name: 'Часовой пояс' }),
  ).toHaveCount(0)
  await expect(
    page.getByText(
      'По умолчанию используется часовой пояс из профиля.',
    ),
  ).toHaveCount(0)
  await expect(
    page.locator('.event-create-section--time h2'),
  ).toHaveCount(0)
  await expect(
    page.locator('.event-create-section--place h2'),
  ).toHaveCount(0)

  const mapPicker = page.locator(
    '.event-create-map-panel .event-location-picker',
  )
  const mapPickerBox = await mapPicker.boundingBox()
  const hint = page.locator('.event-create-map-hint')
  const hintBox = await hint.boundingBox()
  expect(mapPickerBox).not.toBeNull()
  expect(hintBox).not.toBeNull()
  expect(mapPickerBox?.height ?? 0).toBeCloseTo(340, 0)
  const hintOffset =
    (hintBox?.y ?? 0) -
    ((mapPickerBox?.y ?? 0) + (mapPickerBox?.height ?? 0))
  expect(hintOffset).toBeGreaterThanOrEqual(0)
  expect(hintOffset).toBeLessThan(8)
  expect(
    await hint.evaluate((element) =>
      Number.parseFloat(window.getComputedStyle(element).fontSize),
    ),
  ).toBeLessThan(13)
  expect(
    await hint.evaluate((element) =>
      Number.parseFloat(window.getComputedStyle(element).paddingLeft),
    ),
  ).toBeCloseTo(16, 0)

  const sectionPadding = await page
    .locator('.event-create-section--main')
    .evaluate((element) =>
      Number.parseFloat(window.getComputedStyle(element).paddingTop),
    )
  expect(sectionPadding).toBeCloseTo(16, 0)
  const gridRowGap = await page
    .locator('.event-create-grid')
    .first()
    .evaluate((element) =>
      Number.parseFloat(window.getComputedStyle(element).rowGap),
    )
  expect(gridRowGap).toBeCloseTo(16, 0)
  const mapPanelPadding = await page
    .locator('.event-create-map-panel')
    .evaluate((element) =>
      Number.parseFloat(window.getComputedStyle(element).paddingTop),
    )
  expect(mapPanelPadding).toBeCloseTo(12, 0)
  expect(state.geocodeQueries[0]).toEqual({
    latitude: 54.1876,
    longitude: 45.1778,
  })
  expect(state.loginBodies).toEqual([
    { login: 'runner_ivan', password: 'Secret123' },
  ])
})

test('создаёт событие через кнопку в меню', async ({ page }) => {
  const state = await mockApi(page)

  await page.goto('/map')
  await page.getByRole('link', { name: 'Создать событие' }).click()
  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toBeVisible()
  await expect(page.getByLabel('Широта')).toHaveCount(0)
  await expect(page.getByLabel('Долгота')).toHaveCount(0)

  const picker = page.locator('.event-location-picker')
  await picker.scrollIntoViewIfNeeded()
  const pickerBox = await picker.boundingBox()
  if (!pickerBox) {
    throw new Error('Карта выбора места не имеет размеров')
  }
  await page.mouse.click(
    pickerBox.x + pickerBox.width / 2,
    pickerBox.y + pickerBox.height / 2,
  )
  await expect(picker.locator('.leaflet-marker-icon')).toHaveCount(0)
  await page.mouse.dblclick(
    pickerBox.x + pickerBox.width / 2,
    pickerBox.y + pickerBox.height / 2,
  )
  await expect(picker.locator('.leaflet-marker-icon')).toHaveCount(1)
  await expect(page.getByLabel('Адрес')).toHaveValue(
    'улица Ленина, Саранск, Мордовия, Россия',
  )
  const picked = state.geocodeQueries.at(-1)
  expect(picked).toBeDefined()

  await fillRequiredFields(page, 'Велопрогулка')
  await page.getByRole('button', { name: 'Создать событие' }).click()

  await expect(
    page.getByText('Событие создано и показано на карте.'),
  ).toBeVisible()
  await expect(page.getByText('Велопрогулка').first()).toBeVisible()

  expect(state.submitted).toHaveLength(1)
  expect(state.submitted[0]).toMatchObject({
    name: 'Велопрогулка',
    latitude: picked?.latitude,
    longitude: picked?.longitude,
    address: 'улица Ленина, Саранск, Мордовия, Россия',
  })
})

test('показывает название в заголовке, выбирает время панелью и раскрывает дополнительно', async ({
  page,
}) => {
  await mockApi(page)
  await page.goto('/events/new?lat=54.2&lng=45.2')

  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toBeVisible()
  const name = page.getByLabel('Название', { exact: true })
  await name.fill('Утренняя пробежка')
  await expect(
    page.getByRole('heading', { name: 'Утренняя пробежка' }),
  ).toBeVisible()
  await expect(
    page.getByText('Заполните информацию о событии'),
  ).toHaveCount(0)
  await expect(page.getByLabel('Широта')).toHaveCount(0)
  await expect(page.getByLabel('Долгота')).toHaveCount(0)

  const headerBox = await page.locator('.app-header').boundingBox()
  const backBox = await page.locator('.event-create-back').boundingBox()
  expect(headerBox).not.toBeNull()
  expect(backBox).not.toBeNull()
  const backGap =
    (backBox?.y ?? 0) -
    ((headerBox?.y ?? 0) + (headerBox?.height ?? 0))
  expect(backGap).toBeGreaterThanOrEqual(0)
  expect(backGap).toBeLessThan(40)

  const start = page.getByRole('group', { name: 'Начало' })
  await start
    .getByRole('button', { name: 'Выбор часов и минут: Начало' })
    .click()
  const picker = page.getByRole('dialog', {
    name: 'Выбор времени: Начало',
  })
  await picker
    .getByRole('group', { name: 'Часы' })
    .getByRole('button', { name: '10' })
    .click()
  await picker
    .getByRole('group', { name: 'Минуты' })
    .getByRole('button', { name: '30' })
    .click()
  await expect(start.getByLabel('Время')).toHaveValue('10:30')
  await picker.getByRole('button', { name: 'Готово' }).click()
  await expect(picker).toHaveCount(0)

  const extra = page.locator('.event-create-section--extra')
  await expect(extra).not.toHaveAttribute('open')
  await extra.locator('summary').click()
  await expect(extra).toHaveAttribute('open', '')
  const extraPadding = await extra
    .locator('summary')
    .evaluate((element) =>
      Number.parseFloat(window.getComputedStyle(element).paddingTop),
    )
  expect(extraPadding).toBeCloseTo(10, 0)

  const participants = page.getByLabel(
    'Максимум участников (необязательно)',
  )
  await expect(participants).toBeVisible()
  await expect(participants).toHaveAttribute('type', 'number')
  await expect(participants).toHaveAttribute('min', '1')
  await expect(participants).toHaveAttribute('max', '10000')
  await expect(participants).toHaveAttribute('step', '1')
  const nameBox = await name.boundingBox()
  const participantsBox = await participants.boundingBox()
  expect(nameBox).not.toBeNull()
  expect(participantsBox).not.toBeNull()
  expect(participantsBox?.width ?? 0).toBeLessThan(
    (nameBox?.width ?? 0) / 2,
  )
  await participants.fill('-2.5')
  await expect(participants).toHaveValue('25')
  await participants.fill('5')
  await participants.press('ArrowUp')
  await expect(participants).toHaveValue('6')
  await participants.press('ArrowDown')
  await expect(participants).toHaveValue('5')
  await participants.fill('0')
  await expect(participants).toHaveValue('1')
})

test('повторный двойной клик переносит точку и не меняет масштаб', async ({
  page,
}) => {
  const state = await mockApi(page)

  await page.goto('/events/new')
  const picker = page.locator('.event-location-picker')
  await picker.scrollIntoViewIfNeeded()
  await expect(picker.locator('.leaflet-tile').first()).toBeVisible()
  const pickerBox = await picker.boundingBox()
  if (!pickerBox) {
    throw new Error('Карта выбора места не имеет размеров')
  }
  const zoomBefore = await tileZoom(picker)

  const markerAtCenter = async () => {
    const current = await picker.boundingBox()
    const marker = picker.locator('.leaflet-marker-icon')
    if (!current || (await marker.count()) !== 1) {
      return false
    }
    const anchor = await markerAnchor(marker)
    return (
      Math.abs(anchor.x - (current.x + current.width / 2)) < 4 &&
      Math.abs(anchor.y - (current.y + current.height / 2)) < 4
    )
  }

  await page.mouse.dblclick(
    pickerBox.x + pickerBox.width / 3,
    pickerBox.y + pickerBox.height / 3,
  )
  await expect(picker.locator('.leaflet-marker-icon')).toHaveCount(1)
  await expect.poll(() => state.geocodeQueries.length).toBe(1)
  const first = state.geocodeQueries[0]
  await expect.poll(markerAtCenter).toBe(true)
  await page.waitForTimeout(500)
  expect(await tileZoom(picker)).toBe(zoomBefore)
  await page.mouse.dblclick(
    pickerBox.x + (pickerBox.width * 2) / 3,
    pickerBox.y + (pickerBox.height * 2) / 3,
  )
  await expect(picker.locator('.leaflet-marker-icon')).toHaveCount(1)
  await expect.poll(() => state.geocodeQueries.length).toBe(2)
  const second = state.geocodeQueries[1]
  expect(second).not.toEqual(first)
  await expect.poll(markerAtCenter).toBe(true)
  await page.waitForTimeout(500)
  expect(await tileZoom(picker)).toBe(zoomBefore)
  await expect(page.getByLabel('Широта')).toHaveCount(0)
})

test('отправляет форму события с клавиатуры и описывает карту для скринридера', async ({
  page,
}) => {
  const state = await mockApi(page)

  await page.goto('/events/new?lat=54.2&lng=45.2')
  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toBeVisible()
  await expect(
    page.getByRole('region', { name: 'Карта выбора места' }),
  ).toHaveAccessibleDescription('Двойной клик по карте — выбрать точку.')

  const name = page.getByLabel('Название', { exact: true })
  await name.focus()
  await expect(name).toBeFocused()
  const focusStyle = await name.evaluate((element) => {
    const style = window.getComputedStyle(element)
    return { boxShadow: style.boxShadow, borderColor: style.borderColor }
  })
  expect(focusStyle.boxShadow).not.toBe('none')
  await page.keyboard.type('Событие с клавиатуры')

  await fillRequiredFields(page, 'Событие с клавиатуры')
  const address = page.getByLabel('Адрес')
  await address.fill('Саранск, Советская улица, 1')
  await address.focus()
  await page.keyboard.press('Enter')

  await expect(
    page.getByText('Событие создано и показано на карте.'),
  ).toBeVisible()
  expect(state.submitted).toHaveLength(1)
  expect(state.submitted[0]).toMatchObject({
    name: 'Событие с клавиатуры',
  })
})

test('не раскрывает сырые детали ошибки 500 при создании события', async ({
  page,
}) => {
  await mockApi(page, {
    createEventError: {
      status: 500,
      body: {
        error_code: 'INTERNAL_ERROR',
        message: 'SQL SELECT * FROM events',
        details: {
          stack: 'Traceback (most recent call last): secret',
        },
        trace_id: 'trace-secret-500',
      },
    },
  })

  await page.goto('/events/new?lat=54.2&lng=45.2')
  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toBeVisible()
  await fillRequiredFields(page, 'Сбой сервера')
  await page.getByLabel('Адрес').fill('Саранск, Советская улица, 1')
  await page.getByRole('button', { name: 'Создать событие' }).click()

  await expect(
    page.getByText('Сервер временно недоступен. Попробуйте позже.'),
  ).toBeVisible()
  await expect(
    page.getByLabel('Название', { exact: true }),
  ).toHaveValue('Сбой сервера')
  const text = await page.locator('body').innerText()
  for (const raw of [
    'INTERNAL_ERROR',
    'error_code',
    'trace-secret-500',
    'trace_id',
    'SQL SELECT',
    'Traceback',
    'secret',
  ]) {
    expect(text).not.toContain(raw)
  }
})

test('не раскрывает сырые детали ошибки 422 при создании события', async ({
  page,
}) => {
  await mockApi(page, {
    createEventError: {
      status: 422,
      body: {
        error_code: 'VALIDATION_ERROR',
        message: 'pydantic validation failed for input_value=secret',
        details: {
          errors: [
            {
              loc: ['body', 'name'],
              msg: 'technical details from backend',
            },
          ],
        },
        trace_id: 'trace-secret-422',
      },
    },
  })

  await page.goto('/events/new?lat=54.2&lng=45.2')
  await expect(
    page.getByRole('heading', { name: 'Новое событие' }),
  ).toBeVisible()
  await fillRequiredFields(page, 'Ошибка валидации')
  await page.getByLabel('Адрес').fill('Саранск, Советская улица, 1')
  await page.getByRole('button', { name: 'Создать событие' }).click()

  await expect(page.getByText('Проверьте название события.')).toBeVisible()
  await expect(
    page.getByLabel('Название', { exact: true }),
  ).toHaveValue('Ошибка валидации')
  const text = await page.locator('body').innerText()
  for (const raw of [
    'VALIDATION_ERROR',
    'error_code',
    'trace-secret-422',
    'trace_id',
    'pydantic validation failed',
    'technical details from backend',
    'input_value=secret',
  ]) {
    expect(text).not.toContain(raw)
  }
})

test('на узком экране блок «Где» идёт после карты и нет горизонтальной прокрутки', async ({
  page,
}) => {
  await mockApi(page)

  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 800 })
    await page.goto('/events/new')
    await expect(
      page.getByRole('heading', { name: 'Новое событие' }),
    ).toBeVisible()
    await expect(page.locator('.event-location-picker')).toBeVisible()

    const placeBox = await page
      .locator('.event-create-section--place')
      .boundingBox()
    const mapBox = await page.locator('.event-create-map-panel').boundingBox()
    const timeBox = await page
      .locator('.event-create-section--time')
      .boundingBox()
    const extraBox = await page
      .locator('.event-create-section--extra')
      .boundingBox()
    expect(placeBox).not.toBeNull()
    expect(mapBox).not.toBeNull()
    expect(timeBox).not.toBeNull()
    expect(extraBox).not.toBeNull()
    expect(mapBox?.y ?? 0).toBeGreaterThanOrEqual(
      (timeBox?.y ?? 0) + (timeBox?.height ?? 0) - 1,
    )
    expect(placeBox?.y ?? 0).toBeGreaterThanOrEqual(
      (mapBox?.y ?? 0) + (mapBox?.height ?? 0) - 1,
    )
    expect(extraBox?.y ?? 0).toBeGreaterThanOrEqual(
      (placeBox?.y ?? 0) + (placeBox?.height ?? 0) - 1,
    )

    const metrics = await page.evaluate(() => ({
      innerWidth: window.innerWidth,
      documentScrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth,
    }))
    expect(metrics.documentScrollWidth).toBeLessThanOrEqual(metrics.innerWidth)
    expect(metrics.bodyScrollWidth).toBeLessThanOrEqual(metrics.innerWidth)
  }
})
