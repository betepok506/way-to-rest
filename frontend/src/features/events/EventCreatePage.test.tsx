import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { clientLogger } from '../../shared/logging/clientLogger'
import { AuthContext } from '../auth/auth-context'
import { makeAuthValue, makeProfile } from '../../test/authFixtures'
import { EventCreatePage } from './EventCreatePage'
import { createEvent, listSportTypes, reverseGeocode } from './eventsApi'
import type { Event, SportType } from './types'

vi.mock('./EventLocationPicker', () => ({
  EventLocationPicker: ({
    latitude,
    longitude,
    onSelect,
  }: {
    latitude: string
    longitude: string
    onSelect: (coordinates: {
      latitude: number
      longitude: number
    }) => void
  }) => (
    <div>
      <button
        type="button"
        onClick={() => onSelect({ latitude: 54.1876, longitude: 45.1778 })}
      >
        Выбрать на карте
      </button>
      <button
        type="button"
        onClick={() => onSelect({ latitude: 55, longitude: 45.1778 })}
      >
        Выбрать другую точку
      </button>
      <span data-testid="picker-coordinates">
        {latitude},{longitude}
      </span>
    </div>
  ),
}))

vi.mock('./eventsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./eventsApi')>()
  return {
    ...actual,
    listSportTypes: vi.fn(),
    createEvent: vi.fn(),
    reverseGeocode: vi.fn(),
  }
})

const mockedListSportTypes = vi.mocked(listSportTypes)
const mockedCreateEvent = vi.mocked(createEvent)
const mockedReverseGeocode = vi.mocked(reverseGeocode)

const ALLOWED_LOG_KEYS = new Set([
  'field',
  'fields',
  'status',
  'code',
  'has_coordinates',
])

function captureClientLogs() {
  const info = vi
    .spyOn(clientLogger, 'info')
    .mockImplementation(() => undefined)
  const warn = vi
    .spyOn(clientLogger, 'warn')
    .mockImplementation(() => undefined)
  const error = vi
    .spyOn(clientLogger, 'error')
    .mockImplementation(() => undefined)
  const all = () => [
    ...info.mock.calls.map(([event, details]) => ({
      level: 'info',
      event,
      details,
    })),
    ...warn.mock.calls.map(([event, details]) => ({
      level: 'warn',
      event,
      details,
    })),
    ...error.mock.calls.map(([event, details]) => ({
      level: 'error',
      event,
      details,
    })),
  ]
  return { info, warn, error, all }
}

function eventNames(logs: ReturnType<typeof captureClientLogs>): string[] {
  return logs.all().map((entry) => entry.event)
}

function expectSafeLogMetadata(logs: ReturnType<typeof captureClientLogs>) {
  for (const entry of logs.all()) {
    for (const key of Object.keys(entry.details ?? {})) {
      expect(ALLOWED_LOG_KEYS.has(key)).toBe(true)
    }
  }
}

const sportType: SportType = {
  id: 'sport-1',
  code: 'ATHLETICS',
  name: 'Лёгкая атлетика и бег',
  sort_order: 1,
}

const createdEvent: Event = {
  id: 'created-event-1',
  author_id: 'author-1',
  author_username: 'runner_ivan',
  name: 'Утренняя пробежка',
  description: 'Лёгкий бег',
  sport_type_id: sportType.id,
  sport_type_code: sportType.code,
  sport_type_name: sportType.name,
  access_type: 'OPEN',
  starts_at: '2099-01-01T07:00:00Z',
  ends_at: '2099-01-01T08:00:00Z',
  time_zone: 'Europe/Moscow',
  place_name: null,
  address: 'Саранск, Советская улица, 1',
  latitude: 54.1876,
  longitude: 45.1778,
  equipment: null,
  restrictions: null,
  max_participants: null,
  participants_count: 0,
  distance_km: null,
  created_at: '2026-12-26T10:00:00Z',
  updated_at: '2026-12-26T10:00:00Z',
  community_id: null,
  community_name: null,
}

function MapProbe() {
  const location = useLocation()
  const state = location.state as
    | { eventFocus?: { eventId?: string } }
    | null
  return (
    <div>
      <span data-testid="map-route">Карта</span>
      <span data-testid="map-event">
        {state?.eventFocus?.eventId ?? ''}
      </span>
    </div>
  )
}

function renderCreate(initialEntry = '/events/new') {
  render(
    <AuthContext.Provider value={makeAuthValue({ profile: makeProfile() })}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/events/new" element={<EventCreatePage />} />
          <Route path="/map" element={<MapProbe />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

async function fillEventFields(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole('option', { name: sportType.name })
  await user.type(
    screen.getByLabelText('Название'),
    'Утренняя пробежка',
  )
  await user.type(screen.getByLabelText('Описание'), 'Лёгкий бег')
  await user.selectOptions(
    screen.getByRole('combobox', { name: 'Вид спорта' }),
    sportType.id,
  )
  fireEvent.change(
    within(screen.getByRole('group', { name: 'Начало' })).getByLabelText(
      'Дата',
    ),
    { target: { value: '2099-01-01' } },
  )
  fireEvent.change(
    within(screen.getByRole('group', { name: 'Начало' })).getByLabelText(
      'Время',
    ),
    { target: { value: '10:00' } },
  )
  fireEvent.change(
    within(screen.getByRole('group', { name: 'Окончание' })).getByLabelText(
      'Дата',
    ),
    { target: { value: '2099-01-01' } },
  )
  fireEvent.change(
    within(screen.getByRole('group', { name: 'Окончание' })).getByLabelText(
      'Время',
    ),
    { target: { value: '11:00' } },
  )
}

async function fillRequiredFields(user: ReturnType<typeof userEvent.setup>) {
  await fillEventFields(user)
  await user.click(screen.getByRole('button', { name: 'Выбрать на карте' }))
  await user.type(
    screen.getByLabelText('Адрес'),
    'Саранск, Советская улица, 1',
  )
}

describe('EventCreatePage', () => {
  beforeEach(() => {
    mockedListSportTypes.mockReset()
    mockedCreateEvent.mockReset()
    mockedReverseGeocode.mockReset()
    mockedListSportTypes.mockResolvedValue([sportType])
    mockedCreateEvent.mockResolvedValue(createdEvent)
    mockedReverseGeocode.mockImplementation(
      () => new Promise(() => undefined),
    )
  })

  it('предзаполняет координаты из query и не показывает поле часового пояса', async () => {
    renderCreate('/events/new?lat=54.1876&lng=45.1778')

    expect(screen.queryByLabelText('Широта')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Долгота')).not.toBeInTheDocument()
    expect(
      screen.queryByRole('combobox', { name: 'Часовой пояс' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText(
        'По умолчанию используется часовой пояс из профиля.',
      ),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText(
        'Название, активный вид спорта и формат участия.',
      ),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText(
        'Время указывается в выбранном часовом поясе и сохраняется в UTC.',
      ),
    ).not.toBeInTheDocument()
    expect(screen.getByTestId('picker-coordinates')).toHaveTextContent(
      '54.1876,45.1778',
    )
    expect(
      screen.getByRole('heading', { name: 'Новое событие' }),
    ).toBeVisible()
    await screen.findByRole('option', { name: sportType.name })
  })

  it('игнорирует невалидные координаты из query', async () => {
    renderCreate('/events/new?lat=999&lng=45.1778')
    await screen.findByRole('option', { name: sportType.name })

    expect(screen.getByTestId('picker-coordinates')).toHaveTextContent(',')
    expect(screen.getByLabelText('Адрес')).toHaveValue('')
    expect(screen.queryByLabelText('Широта')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Долгота')).not.toBeInTheDocument()
    expect(mockedReverseGeocode).not.toHaveBeenCalled()
  })

  it('синхронизирует координаты после выбора точки на карте', async () => {
    const user = userEvent.setup()
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    await user.click(
      screen.getByRole('button', { name: 'Выбрать на карте' }),
    )

    expect(screen.getByTestId('picker-coordinates')).toHaveTextContent(
      '54.1876,45.1778',
    )
  })

  it('разделяет начало и окончание на дату и время', async () => {
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    const start = screen.getByRole('group', { name: 'Начало' })
    const end = screen.getByRole('group', { name: 'Окончание' })
    expect(within(start).getByLabelText('Дата')).toHaveAttribute('type', 'date')
    expect(within(start).getByLabelText('Время')).toHaveAttribute('type', 'time')
    expect(within(end).getByLabelText('Дата')).toHaveAttribute('type', 'date')
    expect(within(end).getByLabelText('Время')).toHaveAttribute('type', 'time')
  })

  it('использует часовой пояс профиля при отправке', async () => {
    const user = userEvent.setup()
    renderCreate()
    await fillRequiredFields(user)

    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    await waitFor(() =>
      expect(mockedCreateEvent).toHaveBeenCalledWith(
        expect.objectContaining({
          time_zone: 'Europe/Moscow',
          starts_at: '2099-01-01T07:00:00.000Z',
          ends_at: '2099-01-01T08:00:00.000Z',
        }),
      ),
    )
  })

  it('подставляет адрес по координатам из query', async () => {
    const logs = captureClientLogs()
    mockedReverseGeocode.mockResolvedValueOnce({
      address: 'улица Ленина, Саранск, Мордовия, Россия',
    })
    renderCreate('/events/new?lat=54.1876&lng=45.1778')

    await waitFor(
      () =>
        expect(screen.getByLabelText('Адрес')).toHaveValue(
          'улица Ленина, Саранск, Мордовия, Россия',
        ),
      { timeout: 2500 },
    )
    expect(mockedReverseGeocode).toHaveBeenCalledWith(
      54.1876,
      45.1778,
      expect.any(AbortSignal),
    )
    expect(
      screen.queryByText(
        'Адрес определяется по точке через OpenStreetMap. Можно изменить вручную.',
      ),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText('Адрес подставлен по точке.'),
    ).not.toBeInTheDocument()
    expect(eventNames(logs)).toEqual(
      expect.arrayContaining([
        'event.create_address_lookup_started',
        'event.create_address_lookup_completed',
      ]),
    )
    const serialized = JSON.stringify(logs.all())
    expect(serialized).not.toContain('54.1876')
    expect(serialized).not.toContain('45.1778')
    expect(serialized).not.toContain('улица Ленина')
    expectSafeLogMetadata(logs)
  })

  it('откладывает запрос геокодера на 600 мс', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      renderCreate('/events/new?lat=54.1876&lng=45.1778')
      await act(async () => {
        await Promise.resolve()
      })
      expect(mockedReverseGeocode).not.toHaveBeenCalled()

      await act(async () => {
        vi.advanceTimersByTime(599)
      })
      expect(mockedReverseGeocode).not.toHaveBeenCalled()

      await act(async () => {
        vi.advanceTimersByTime(1)
      })
      expect(mockedReverseGeocode).toHaveBeenCalledTimes(1)
      expect(mockedReverseGeocode).toHaveBeenCalledWith(
        54.1876,
        45.1778,
        expect.any(AbortSignal),
      )
    } finally {
      vi.useRealTimers()
    }
  })

  it('отменяет устаревший запрос геокодера при изменении координат', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      let resolveFirst: (value: { address: string }) => void = () => undefined
      let resolveSecond: (value: { address: string }) => void = () => undefined
      mockedReverseGeocode
        .mockImplementationOnce(
          () =>
            new Promise((resolve) => {
              resolveFirst = resolve
            }),
        )
        .mockImplementationOnce(
          () =>
            new Promise((resolve) => {
              resolveSecond = resolve
            }),
        )
      renderCreate('/events/new?lat=54.1876&lng=45.1778')

      await act(async () => {
        vi.advanceTimersByTime(600)
      })
      expect(mockedReverseGeocode).toHaveBeenCalledTimes(1)
      const firstSignal = mockedReverseGeocode.mock.calls[0][2]
      expect(firstSignal?.aborted).toBe(false)

      fireEvent.click(
        screen.getByRole('button', {
          name: 'Выбрать другую точку',
        }),
      )
      expect(firstSignal?.aborted).toBe(true)

      await act(async () => {
        vi.advanceTimersByTime(600)
      })
      expect(mockedReverseGeocode).toHaveBeenCalledTimes(2)
      expect(mockedReverseGeocode.mock.calls[1][0]).toBe(55)

      await act(async () => {
        resolveFirst({ address: 'Старый адрес' })
        await Promise.resolve()
      })
      expect(screen.getByLabelText('Адрес')).toHaveValue('')

      await act(async () => {
        resolveSecond({ address: 'Новый адрес' })
        await Promise.resolve()
      })
      expect(screen.getByLabelText('Адрес')).toHaveValue('Новый адрес')
    } finally {
      vi.useRealTimers()
    }
  })

  it('не перезаписывает адрес, введённый после выбора точки', async () => {
    const user = userEvent.setup()
    let resolveAddress: (value: { address: string }) => void = () => undefined
    mockedReverseGeocode.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveAddress = resolve
        }),
    )
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    await user.click(screen.getByRole('button', { name: 'Выбрать на карте' }))
    await waitFor(
      () => expect(mockedReverseGeocode).toHaveBeenCalled(),
      { timeout: 2500 },
    )
    await user.type(screen.getByLabelText('Адрес'), 'Мой адрес')
    await act(async () => {
      resolveAddress({ address: 'Другой адрес' })
      await Promise.resolve()
    })

    await waitFor(() =>
      expect(screen.getByLabelText('Адрес')).toHaveValue('Мой адрес'),
    )
  })

  it('показывает ошибку геокодера и позволяет повторить запрос', async () => {
    const logs = captureClientLogs()
    const user = userEvent.setup()
    mockedReverseGeocode
      .mockRejectedValueOnce(
        new ApiError({
          status: 500,
          code: 'INFRA_ERROR',
          message: 'provider failed',
        }),
      )
      .mockResolvedValueOnce({
        address: 'улица Ленина, Саранск, Мордовия, Россия',
      })
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    await user.click(screen.getByRole('button', { name: 'Выбрать на карте' }))
    expect(
      await screen.findByText(
        'Не удалось определить адрес. Заполните его вручную.',
        {},
        { timeout: 2500 },
      ),
    ).toBeVisible()

    await user.click(screen.getByRole('button', { name: 'Повторить' }))

    await waitFor(
      () =>
        expect(screen.getByLabelText('Адрес')).toHaveValue(
          'улица Ленина, Саранск, Мордовия, Россия',
        ),
      { timeout: 2500 },
    )
    expect(eventNames(logs)).toEqual(
      expect.arrayContaining([
        'event.create_address_lookup_failed',
        'event.create_address_lookup_retried',
      ]),
    )
    expect(
      logs
        .all()
        .find((entry) => entry.event === 'event.create_address_lookup_failed')
        ?.details,
    ).toEqual({ status: 500, code: 'INFRA_ERROR' })
    expect(JSON.stringify(logs.all())).not.toContain('54.1876')
    expect(JSON.stringify(logs.all())).not.toContain('45.1778')
    expectSafeLogMetadata(logs)
  })

  it('показывает, что адрес определяется, пока идёт запрос', async () => {
    let resolveAddress: (value: { address: string }) => void = () => undefined
    mockedReverseGeocode.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveAddress = resolve
        }),
    )
    renderCreate('/events/new?lat=54.1876&lng=45.1778')

    expect(await screen.findByText('Определяем адрес…')).toBeVisible()
    await waitFor(
      () => expect(mockedReverseGeocode).toHaveBeenCalled(),
      { timeout: 2500 },
    )
    await act(async () => {
      resolveAddress({ address: 'улица Ленина, Саранск, Мордовия, Россия' })
      await Promise.resolve()
    })
    await waitFor(() =>
      expect(
        screen.queryByText('Определяем адрес…'),
      ).not.toBeInTheDocument(),
    )
    expect(screen.getByLabelText('Адрес')).toHaveValue(
      'улица Ленина, Саранск, Мордовия, Россия',
    )
  })

  it('разрешает отправить форму после ошибки геокодера', async () => {
    const user = userEvent.setup()
    mockedReverseGeocode.mockRejectedValueOnce(
      new ApiError({
        status: 500,
        code: 'INFRA_ERROR',
        message: 'provider failed',
      }),
    )
    renderCreate()
    await fillEventFields(user)

    await user.click(screen.getByRole('button', { name: 'Выбрать на карте' }))
    expect(
      await screen.findByText(
        'Не удалось определить адрес. Заполните его вручную.',
        {},
        { timeout: 2500 },
      ),
    ).toBeVisible()
    await user.type(
      screen.getByLabelText('Адрес'),
      'Саранск, Советская улица, 1',
    )
    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    await waitFor(() =>
      expect(mockedCreateEvent).toHaveBeenCalledWith(
        expect.objectContaining({
          address: 'Саранск, Советская улица, 1',
          latitude: 54.1876,
          longitude: 45.1778,
        }),
      ),
    )
    expect(await screen.findByTestId('map-route')).toBeVisible()
  })

  it('не отправляет пустую форму и показывает ошибки полей', async () => {
    const logs = captureClientLogs()
    const user = userEvent.setup()
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    await user.click(screen.getByLabelText('Название'))
    await user.tab()
    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    expect(screen.getByText('Укажите название события.')).toBeVisible()
    expect(screen.getByText('Опишите событие.')).toBeVisible()
    expect(screen.getByText('Выберите вид спорта.')).toBeVisible()
    expect(screen.getByText('Укажите дату начала.')).toBeVisible()
    expect(screen.getByText('Укажите время начала.')).toBeVisible()
    expect(screen.getByText('Укажите дату окончания.')).toBeVisible()
    expect(screen.getByText('Укажите время окончания.')).toBeVisible()
    expect(screen.getByText('Укажите адрес.')).toBeVisible()
    expect(screen.getAllByText('Укажите точку на карте.')).toHaveLength(1)
    expect(screen.queryByLabelText('Широта')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Долгота')).not.toBeInTheDocument()
    expect(mockedCreateEvent).not.toHaveBeenCalled()
    expect(logs.all()).toContainEqual({
      level: 'warn',
      event: 'event.create_field_invalid',
      details: { field: 'name' },
    })
    const validationLog = logs
      .all()
      .find((entry) => entry.event === 'event.create_validation_failed')
    expect(validationLog?.details).toEqual({
      fields: expect.stringContaining('name'),
    })

    await user.click(screen.getByRole('link', { name: 'Отмена' }))
    expect(await screen.findByTestId('map-route')).toBeVisible()
    expect(eventNames(logs)).toContain('event.create_cancelled')
    expectSafeLogMetadata(logs)
  })

  it('задаёт точные ограничения maxLength для полей события', async () => {
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    expect(screen.getByLabelText('Название')).toHaveAttribute(
      'maxlength',
      '150',
    )
    expect(screen.getByLabelText('Описание')).toHaveAttribute(
      'maxlength',
      '2000',
    )
    expect(
      screen.getByLabelText('Название места (необязательно)'),
    ).toHaveAttribute('maxlength', '200')
    expect(screen.getByLabelText('Адрес')).toHaveAttribute(
      'maxlength',
      '500',
    )
    expect(
      screen.getByLabelText('Инвентарь (необязательно)'),
    ).toHaveAttribute('maxlength', '1000')
    expect(
      screen.getByLabelText('Ограничения (необязательно)'),
    ).toHaveAttribute('maxlength', '1000')
  })

  it('показывает в заголовке введённое название и возвращает подпись при очистке', async () => {
    const user = userEvent.setup()
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    const nameInput = screen.getByLabelText('Название')
    await user.type(nameInput, 'Утренняя пробежка')
    expect(
      screen.getByRole('heading', { name: 'Утренняя пробежка' }),
    ).toBeVisible()

    await user.clear(nameInput)
    expect(
      screen.getByRole('heading', { name: 'Новое событие' }),
    ).toBeVisible()
    expect(
      screen.queryByText(/Заполните информацию о событии/),
    ).not.toBeInTheDocument()
  })

  it('сворачивает дополнительно и раскрывает его при ошибках полей', async () => {
    const user = userEvent.setup()
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    const details = screen.getByText('Дополнительно').closest('details')
    const summary = screen.getByText('Дополнительно').closest('summary')
    expect(details).not.toBeNull()
    expect(summary).not.toBeNull()
    expect(details).not.toHaveAttribute('open')

    await user.click(summary as Element)
    expect(details).toHaveAttribute('open')

    fireEvent.change(screen.getByLabelText('Инвентарь (необязательно)'), {
      target: { value: 'я'.repeat(1001) },
    })
    await user.click(screen.getByRole('button', { name: 'Создать событие' }))
    await waitFor(() => expect(details).toHaveAttribute('open'))
  })

  it('оставляет в поле участников только положительные цифры', async () => {
    const user = userEvent.setup()
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    await user.click(screen.getByText('Дополнительно'))
    const input = screen.getByLabelText('Максимум участников (необязательно)')
    expect(input).toHaveAttribute('type', 'number')
    expect(input).toHaveAttribute('inputmode', 'numeric')
    expect(input).toHaveAttribute('min', '1')
    expect(input).toHaveAttribute('max', '10000')
    expect(input).toHaveAttribute('step', '1')
    expect(input.closest('.event-create-participants')).not.toBeNull()

    fireEvent.change(input, { target: { value: '-5' } })
    expect(input).toHaveValue(5)

    fireEvent.change(input, { target: { value: '0' } })
    expect(input).toHaveValue(1)

    fireEvent.change(input, { target: { value: '' } })
    expect(input).toHaveValue(null)
  })

  it('выбирает время через панель и закрывает её по Escape', async () => {
    const user = userEvent.setup()
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })

    const start = screen.getByRole('group', { name: 'Начало' })
    await user.click(
      within(start).getByRole('button', {
        name: 'Выбор часов и минут: Начало',
      }),
    )
    const picker = screen.getByRole('dialog', {
      name: 'Выбор времени: Начало',
    })
    const hours = within(picker).getByRole('group', { name: 'Часы' })
    const minutes = within(picker).getByRole('group', { name: 'Минуты' })
    await user.click(
      within(hours).getByRole('button', { name: '09' }),
    )
    await user.click(
      within(minutes).getByRole('button', { name: '45' }),
    )
    expect(within(start).getByLabelText('Время')).toHaveValue('09:45')

    await user.keyboard('{Escape}')
    expect(
      screen.queryByRole('dialog', { name: 'Выбор времени: Начало' }),
    ).not.toBeInTheDocument()
  })

  it('отправляет поля API, переходит на карту и передаёт фокус', async () => {
    const user = userEvent.setup()
    renderCreate()
    await fillRequiredFields(user)

    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    await waitFor(() =>
      expect(mockedCreateEvent).toHaveBeenCalledWith({
        name: 'Утренняя пробежка',
        description: 'Лёгкий бег',
        sport_type_id: sportType.id,
        access_type: 'OPEN',
        starts_at: '2099-01-01T07:00:00.000Z',
        ends_at: '2099-01-01T08:00:00.000Z',
        time_zone: 'Europe/Moscow',
        place_name: null,
        address: 'Саранск, Советская улица, 1',
        latitude: 54.1876,
        longitude: 45.1778,
        equipment: null,
        restrictions: null,
        max_participants: null,
      }),
    )
    expect(screen.getByTestId('map-route')).toBeVisible()
    expect(screen.getByTestId('map-event')).toHaveTextContent('created-event-1')
  })

  it('маппит серверную ошибку на поле и не показывает сырой текст', async () => {
    const user = userEvent.setup()
    mockedCreateEvent.mockRejectedValueOnce(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'SQL SELECT * FROM events',
        details: {
          errors: [
            { loc: ['body', 'name'], msg: 'technical details' },
          ],
        },
      }),
    )
    renderCreate()
    await fillRequiredFields(user)

    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    expect(
      await screen.findByText('Проверьте название события.'),
    ).toBeVisible()
    expect(screen.queryByText(/SQL SELECT|technical details/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Название')).toHaveValue(
      'Утренняя пробежка',
    )
  })

  it('показывает безопасную ошибку сети и сохраняет введённые данные', async () => {
    const logs = captureClientLogs()
    const user = userEvent.setup()
    mockedCreateEvent.mockRejectedValueOnce(
      new ApiError({
        status: 500,
        code: 'INTERNAL_ERROR',
        message: 'SQL SELECT * FROM events',
      }),
    )
    renderCreate()
    await fillRequiredFields(user)

    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    expect(
      await screen.findByText('Сервер временно недоступен. Попробуйте позже.'),
    ).toBeVisible()
    expect(screen.getByLabelText('Название')).toHaveValue(
      'Утренняя пробежка',
    )
    expect(
      screen.getByLabelText('Адрес'),
    ).toHaveValue('Саранск, Советская улица, 1')
    expect(screen.queryByText(/SQL SELECT/)).not.toBeInTheDocument()
    expect(logs.all()).toContainEqual({
      level: 'warn',
      event: 'event.create_failed',
      details: { status: 500, code: 'INTERNAL_ERROR' },
    })
    const serialized = JSON.stringify(logs.all())
    expect(serialized).not.toContain('SQL SELECT')
    expect(serialized).not.toContain('Утренняя пробежка')
    expect(serialized).not.toContain('54.1876')
    expect(serialized).not.toContain('45.1778')
    expectSafeLogMetadata(logs)
  })

  it.each([
    [401, 'NOT_AUTHENTICATED', 'Сессия истекла. Войдите снова.'],
    [403, 'FORBIDDEN', 'Недостаточно прав для создания события.'],
    [
      429,
      'RATE_LIMIT_EXCEEDED',
      'Слишком много запросов. Попробуйте немного позже.',
    ],
    [500, 'INTERNAL_ERROR', 'Сервер временно недоступен. Попробуйте позже.'],
  ])(
    'показывает безопасное сообщение для ошибки %i и позволяет повторить отправку',
    async (status, code, expectedMessage) => {
      const user = userEvent.setup()
      mockedCreateEvent
        .mockRejectedValueOnce(
          new ApiError({
            status,
            code,
            message: `raw backend ${code}`,
            traceId: 'trace-secret',
          }),
        )
        .mockResolvedValueOnce(createdEvent)
      renderCreate()
      await fillRequiredFields(user)

      await user.click(screen.getByRole('button', { name: 'Создать событие' }))

      expect(await screen.findByText(expectedMessage)).toBeVisible()
      expect(
        screen.queryByText(new RegExp(`raw backend|${code}|trace-secret`)),
      ).not.toBeInTheDocument()
      expect(screen.getByLabelText('Название')).toHaveValue(
        'Утренняя пробежка',
      )
      expect(screen.getByLabelText('Адрес')).toHaveValue(
        'Саранск, Советская улица, 1',
      )

      await user.click(screen.getByRole('button', { name: 'Создать событие' }))

      expect(await screen.findByTestId('map-route')).toBeVisible()
      expect(mockedCreateEvent).toHaveBeenCalledTimes(2)
    },
  )

  it('загружает справочник с повторной попыткой', async () => {
    const logs = captureClientLogs()
    const user = userEvent.setup()
    mockedListSportTypes
      .mockRejectedValueOnce(
        new ApiError({
          status: 500,
          code: 'INTERNAL_ERROR',
          message: 'boom',
        }),
      )
      .mockResolvedValueOnce([sportType])
    renderCreate()

    expect(
      await screen.findByText('Не удалось загрузить виды спорта.'),
    ).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Повторить' }))

    expect(
      await screen.findByRole('option', { name: sportType.name }),
    ).toBeInTheDocument()
    expect(logs.all()).toContainEqual({
      level: 'warn',
      event: 'event.create_sport_types_failed',
      details: { status: 500, code: 'INTERNAL_ERROR' },
    })
    expect(JSON.stringify(logs.all())).not.toContain('boom')
    expectSafeLogMetadata(logs)
  })

  it('блокирует поля и кнопку во время отправки', async () => {
    const user = userEvent.setup()
    let resolveCreate: (event: Event) => void = () => undefined
    mockedCreateEvent.mockImplementationOnce(
      () =>
        new Promise<Event>((resolve) => {
          resolveCreate = resolve
        }),
    )
    renderCreate()
    await fillRequiredFields(user)

    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    await waitFor(() =>
      expect(screen.getByLabelText('Название')).toBeDisabled(),
    )
    expect(screen.getByRole('button', { name: 'Создаём…' })).toBeDisabled()

    act(() => resolveCreate(createdEvent))
    expect(await screen.findByTestId('map-route')).toBeVisible()
  })

  it('не создаёт дубль при повторной отправке во время запроса', async () => {
    const user = userEvent.setup()
    let resolveCreate: (event: Event) => void = () => undefined
    mockedCreateEvent.mockImplementationOnce(
      () =>
        new Promise<Event>((resolve) => {
          resolveCreate = resolve
        }),
    )
    renderCreate()
    await fillRequiredFields(user)

    await user.click(screen.getByRole('button', { name: 'Создать событие' }))
    await waitFor(() =>
      expect(screen.getByLabelText('Название')).toBeDisabled(),
    )
    const form = screen
      .getByRole('button', { name: 'Создаём…' })
      .closest('form')
    if (!form) {
      throw new Error('Форма события не найдена')
    }
    fireEvent.submit(form)
    fireEvent.submit(form)
    expect(mockedCreateEvent).toHaveBeenCalledTimes(1)

    act(() => resolveCreate(createdEvent))
    expect(await screen.findByTestId('map-route')).toBeVisible()
  })

  it('связывает поля с подписями, подсказками и ошибками', async () => {
    const user = userEvent.setup()
    renderCreate()
    await screen.findByRole('option', { name: sportType.name })
    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    const nameInput = screen.getByLabelText('Название')
    expect(nameInput).toHaveAttribute('aria-invalid', 'true')
    const nameErrorId = screen
      .getByText('Укажите название события.')
      .getAttribute('id')
    expect(nameErrorId).toBeTruthy()
    expect(nameInput.getAttribute('aria-describedby') ?? '').toContain(
      String(nameErrorId),
    )

    await user.type(nameInput, 'Пробежка')
    expect(
      screen.queryByText('Укажите название события.'),
    ).not.toBeInTheDocument()
    expect(nameInput).not.toHaveAttribute('aria-invalid')
  })

  it('логирует факты создания и не пишет значения полей и координат', async () => {
    const logs = captureClientLogs()
    const user = userEvent.setup()
    renderCreate()
    await fillRequiredFields(user)
    await user.click(screen.getByRole('button', { name: 'Создать событие' }))

    await waitFor(() =>
      expect(eventNames(logs)).toContain('event.create_completed'),
    )
    expect(eventNames(logs)).toEqual(
      expect.arrayContaining([
        'event.create_opened',
        'event.create_location_selected',
        'event.create_submitted',
        'event.create_completed',
      ]),
    )
    expect(logs.all()).toContainEqual({
      level: 'info',
      event: 'event.create_opened',
      details: { has_coordinates: false },
    })
    const serialized = JSON.stringify(logs.all())
    expect(serialized).not.toContain('Утренняя пробежка')
    expect(serialized).not.toContain('Лёгкий бег')
    expect(serialized).not.toContain('Саранск')
    expect(serialized).not.toContain('54.1876')
    expect(serialized).not.toContain('45.1778')
    expectSafeLogMetadata(logs)
  })
})
