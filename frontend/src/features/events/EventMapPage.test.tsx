import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { clientLogger } from '../../shared/logging/clientLogger'
import { EventMapPage } from './EventMapPage'
import { listSportTypes, streamEventsInBounds } from './eventsApi'
import type { Event, SportType } from './types'

vi.mock('./EventMap', () => ({
  EventMap: ({
    events,
    selectedEventId,
    initialCenter,
    onBoundsChange,
    onCreateAt,
  }: {
    events: Array<{ id: string }>
    selectedEventId: string | null
    initialCenter?: { lat: number; lng: number } | null
    onBoundsChange: (bounds: {
      minLatitude: number
      minLongitude: number
      maxLatitude: number
      maxLongitude: number
    }) => void
    onCreateAt: (point: { lat: number; lng: number }) => void
  }) => (
    <div>
      <button
        type="button"
        onClick={() => onCreateAt({ lat: 54.1876, lng: 45.1778 })}
      >
        Создать здесь
      </button>
      <span data-testid="map-center">
        {initialCenter
          ? `${initialCenter.lat},${initialCenter.lng}`
          : 'default'}
      </span>
      <button
        type="button"
        onClick={() =>
          onBoundsChange({
            minLatitude: 55.5,
            minLongitude: 37.3,
            maxLatitude: 56,
            maxLongitude: 37.9,
          })
        }
      >
        Показать границы
      </button>
      <span data-testid="map-events">{events.length}</span>
      <span data-testid="map-selected">{selectedEventId ?? ''}</span>
    </div>
  ),
}))

vi.mock('./eventsApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./eventsApi')>()
  return {
    ...actual,
    listSportTypes: vi.fn(),
    streamEventsInBounds: vi.fn(),
  }
})

const mockedListSportTypes = vi.mocked(listSportTypes)
const mockedStreamEventsInBounds = vi.mocked(streamEventsInBounds)

const sportType: SportType = {
  id: '11111111-1111-1111-1111-111111111111',
  code: 'ATHLETICS',
  name: 'Лёгкая атлетика и бег',
  sort_order: 1,
}

function makeEvent(overrides: Partial<Event> = {}): Event {
  return {
    id: 'event-1',
    author_id: 'author-1',
    author_username: 'runner_ivan',
    name: 'Утренняя пробежка',
    description: 'Лёгкий бег в парке',
    sport_type_id: sportType.id,
    sport_type_code: sportType.code,
    sport_type_name: sportType.name,
    access_type: 'OPEN',
    starts_at: '2026-12-26T09:00:00Z',
    ends_at: '2026-12-26T11:00:00Z',
    time_zone: 'Europe/Moscow',
    place_name: 'Парк Горького',
    address: 'Москва, Крымский Вал, 9',
    latitude: 55.7296,
    longitude: 37.601,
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

function renderMap(
  initialEntry: string | { pathname: string; state?: unknown } = '/map',
) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/map" element={<EventMapPage />} />
        <Route
          path="/events/new"
          element={<div data-testid="event-create-route">Форма события</div>}
        />
      </Routes>
    </MemoryRouter>,
  )
}

async function setBounds(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Показать границы' }))
}

function addOption(select: HTMLElement, value: string, label: string) {
  const option = document.createElement('option')
  option.value = value
  option.textContent = label
  select.appendChild(option)
}

describe('EventMapPage', () => {
  beforeEach(() => {
    mockedListSportTypes.mockReset()
    mockedStreamEventsInBounds.mockReset()
    mockedListSportTypes.mockResolvedValue([sportType])
    mockedStreamEventsInBounds.mockImplementation(
      async (_filters, _bounds, _signal, onPage) => {
        onPage([makeEvent()])
      },
    )
  })

  it('загружает справочник и события после получения bbox', async () => {
    const user = userEvent.setup()
    renderMap()

    expect(
      await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' }),
    ).toBeInTheDocument()
    expect(mockedStreamEventsInBounds).not.toHaveBeenCalled()

    await setBounds(user)
    expect(await screen.findByText('Утренняя пробежка')).toBeVisible()
    expect(screen.getByTestId('map-events')).toHaveTextContent('1')
    expect(mockedStreamEventsInBounds).toHaveBeenCalledWith(
      {
        q: '',
        sportTypeId: '',
        accessType: '',
        timeFrom: '',
        timeTo: '',
      },
      {
        minLatitude: 55.5,
        minLongitude: 37.3,
        maxLatitude: 56,
        maxLongitude: 37.9,
      },
      expect.any(AbortSignal),
      expect.any(Function),
    )
  })

  it('применяет фильтры и обрезает поисковый запрос', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')
    mockedStreamEventsInBounds.mockClear()

    await user.type(screen.getByLabelText('Поиск по названию'), '  бег  ')
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Вид спорта' }),
      sportType.id,
    )
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Тип доступности' }),
      'COMPETITION',
    )
    fireEvent.change(screen.getByLabelText('С даты'), {
      target: { value: '2026-12-26' },
    })
    fireEvent.change(screen.getByLabelText('По дату'), {
      target: { value: '2026-12-27' },
    })
    await user.click(screen.getByRole('button', { name: 'Применить' }))

    await waitFor(() =>
      expect(mockedStreamEventsInBounds).toHaveBeenCalledWith(
        {
          q: 'бег',
          sportTypeId: sportType.id,
          accessType: 'COMPETITION',
          timeFrom: '2026-12-26',
          timeTo: '2026-12-27',
        },
        expect.any(Object),
        expect.any(AbortSignal),
        expect.any(Function),
      ),
    )
  })

  it('не отправляет фильтры с неверным диапазоном дат', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')
    mockedStreamEventsInBounds.mockClear()

    fireEvent.change(screen.getByLabelText('С даты'), {
      target: { value: '2026-12-27' },
    })
    fireEvent.change(screen.getByLabelText('По дату'), {
      target: { value: '2026-12-26' },
    })
    await user.click(screen.getByRole('button', { name: 'Применить' }))

    const error = await screen.findByText(
      'Дата окончания должна быть не раньше даты начала.',
    )
    expect(error).toBeVisible()
    const timeTo = screen.getByLabelText('По дату')
    expect(timeTo).toHaveAttribute('aria-invalid', 'true')
    expect(timeTo).toHaveAttribute('aria-describedby', error.id)
    expect(mockedStreamEventsInBounds).not.toHaveBeenCalled()
  })

  it('отклоняет недопустимые вид спорта и доступность и связывает ошибки с полями', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')
    mockedStreamEventsInBounds.mockClear()

    const sportSelect = screen.getByRole('combobox', { name: 'Вид спорта' })
    const accessSelect = screen.getByRole('combobox', {
      name: 'Тип доступности',
    })
    addOption(sportSelect, 'not-a-uuid', 'Некорректный вид')
    addOption(accessSelect, 'BOGUS', 'Некорректная доступность')
    fireEvent.change(sportSelect, { target: { value: 'not-a-uuid' } })
    fireEvent.change(accessSelect, { target: { value: 'BOGUS' } })
    await user.click(screen.getByRole('button', { name: 'Применить' }))

    const sportError = await screen.findByText(
      'Выберите вид спорта из списка.',
    )
    const accessError = await screen.findByText(
      'Выберите тип доступности из списка.',
    )
    expect(sportError).toBeVisible()
    expect(accessError).toBeVisible()
    expect(sportSelect).toHaveAttribute('aria-invalid', 'true')
    expect(sportSelect).toHaveAttribute('aria-describedby', sportError.id)
    expect(accessSelect).toHaveAttribute('aria-invalid', 'true')
    expect(accessSelect).toHaveAttribute('aria-describedby', accessError.id)
    expect(mockedStreamEventsInBounds).not.toHaveBeenCalled()
  })

  it('сбрасывает черновик и применяет пустые фильтры', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')
    mockedStreamEventsInBounds.mockClear()

    await user.type(screen.getByLabelText('Поиск по названию'), 'бег')
    await user.click(screen.getByRole('button', { name: 'Сбросить' }))

    await waitFor(() =>
      expect(mockedStreamEventsInBounds).toHaveBeenCalledWith(
        {
          q: '',
          sportTypeId: '',
          accessType: '',
          timeFrom: '',
          timeTo: '',
        },
        expect.any(Object),
        expect.any(AbortSignal),
        expect.any(Function),
      ),
    )
    expect(screen.getByLabelText('Поиск по названию')).toHaveValue('')
  })

  it('выбирает событие в ленте и показывает детали', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')

    await user.click(
      screen.getByRole('button', { name: /Утренняя пробежка/ }),
    )

    expect(screen.getByTestId('map-selected')).toHaveTextContent('event-1')
    expect(
      screen.getByRole('heading', { name: 'Утренняя пробежка' }),
    ).toBeVisible()
    expect(screen.getByText('Лёгкий бег в парке')).toBeVisible()
    expect(screen.getAllByText('Парк Горького').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Крымский Вал, 9').length).toBeGreaterThan(0)
  })

  it('показывает расстояние в карточке, если API вернул distance_km', async () => {
    const user = userEvent.setup()
    mockedStreamEventsInBounds.mockImplementationOnce(
      async (_filters, _bounds, _signal, onPage) => {
        onPage([makeEvent({ distance_km: 5.4 })])
      },
    )
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')

    expect(
      within(screen.getByRole('list')).getByText('5.4 км'),
    ).toBeVisible()
  })

  it('не показывает расстояние в карточке, если API вернул null', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')

    expect(
      within(screen.getByRole('list')).queryByText(/км/),
    ).not.toBeInTheDocument()
  })

  it('показывает фото, адрес и порядок полей', async () => {
    const user = userEvent.setup()
    const fullAddress =
      '23, улица Льва Толстого, Ленинский район, Саранск, ' +
      'городской округ Саранск, Мордовия, Россия'
    const shortAddress = '23, улица Льва Толстого, Ленинский район'
    mockedStreamEventsInBounds.mockImplementationOnce(
      async (_filters, _bounds, _signal, onPage) => {
        onPage([makeEvent({ place_name: null, address: fullAddress })])
      },
    )
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')

    expect(
      screen.getAllByRole('img', {
        name: 'Фото события пока не добавлено',
      }),
    ).toHaveLength(1)
    expect(screen.getByText(shortAddress)).toBeVisible()
    expect(screen.queryByText(fullAddress)).not.toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: /Утренняя пробежка/ }),
    )

    expect(
      screen.getAllByRole('img', {
        name: 'Фото события пока не добавлено',
      }),
    ).toHaveLength(2)
    const details = screen.getByRole('article', {
      name: 'Утренняя пробежка',
    })
    expect(
      within(details)
        .getAllByRole('term')
        .map((element) => element.textContent),
    ).toEqual([
      'Вид спорта',
      'Когда',
      'Где',
      'Адрес',
      'Автор',
      'Доступность',
      'Участники',
    ])
    expect(within(details).getAllByText(shortAddress)).toHaveLength(1)
    expect(within(details).getByText('Не указано')).toBeVisible()
    expect(within(details).queryByText(fullAddress)).not.toBeInTheDocument()
  })

  it('показывает события по мере загрузки', async () => {
    const user = userEvent.setup()
    let finishLoading: (() => void) | undefined
    mockedStreamEventsInBounds.mockImplementationOnce(
      async (_filters, _bounds, _signal, onPage) => {
        onPage([makeEvent()])
        await new Promise<void>((resolve) => {
          finishLoading = resolve
        })
      },
    )
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)

    expect(await screen.findByText('Утренняя пробежка')).toBeVisible()
    expect(screen.getByText('Загружаем ещё события…')).toBeVisible()
    expect(screen.queryByText('Загружаем события…')).not.toBeInTheDocument()

    await act(async () => {
      finishLoading?.()
      await Promise.resolve()
    })
    await waitFor(() =>
      expect(
        screen.queryByText('Загружаем ещё события…'),
      ).not.toBeInTheDocument(),
    )
  })

  it('не дублирует события из разных страниц', async () => {
    const user = userEvent.setup()
    mockedStreamEventsInBounds.mockImplementationOnce(
      async (_filters, _bounds, _signal, onPage) => {
        onPage([makeEvent()])
        onPage([makeEvent()])
      },
    )
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')

    expect(screen.getByTestId('map-events')).toHaveTextContent('1')
  })

  it('держит aria-busy и disabled фильтров, пока события загружаются', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')

    let finishLoading: (() => void) | undefined
    mockedStreamEventsInBounds.mockImplementationOnce(
      async (_filters, _bounds, _signal, onPage) => {
        onPage([makeEvent()])
        await new Promise<void>((resolve) => {
          finishLoading = resolve
        })
      },
    )

    const form = screen
      .getByLabelText('Поиск по названию')
      .closest('form') as HTMLFormElement
    const submit = screen.getByRole('button', { name: 'Применить' })
    await user.click(submit)

    await waitFor(() => expect(submit).toHaveTextContent('Применяем…'))
    expect(form).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByLabelText('Поиск по названию')).toBeDisabled()
    expect(
      screen.getByRole('combobox', { name: 'Вид спорта' }),
    ).toBeDisabled()
    expect(
      screen.getByRole('combobox', { name: 'Тип доступности' }),
    ).toBeDisabled()
    expect(screen.getByLabelText('С даты')).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Сбросить' })).toBeDisabled()

    await act(async () => {
      finishLoading?.()
      await Promise.resolve()
    })
    await waitFor(() => expect(form).toHaveAttribute('aria-busy', 'false'))
    expect(submit).not.toBeDisabled()
    expect(submit).toHaveTextContent('Применить')
    expect(screen.getByLabelText('Поиск по названию')).toBeEnabled()
  })

  it('показывает загрузку и пустое состояние ленты в aria-live', async () => {
    const user = userEvent.setup()
    let finishLoading: (() => void) | undefined
    mockedStreamEventsInBounds.mockImplementationOnce(async () => {
      await new Promise<void>((resolve) => {
        finishLoading = resolve
      })
    })
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)

    const loading = await screen.findByText('Загружаем события…')
    expect(loading).toHaveAttribute('role', 'status')
    expect(loading).toHaveAttribute('aria-live', 'polite')
    expect(screen.queryByRole('list')).not.toBeInTheDocument()

    await act(async () => {
      finishLoading?.()
      await Promise.resolve()
    })
    expect(
      await screen.findByText('В этой области событий нет.'),
    ).toBeVisible()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
  })

  it('объявляет состояние через aria-live и связывает кнопки ленты с областью', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })

    const feed = screen.getByRole('complementary', { name: 'Лента событий' })
    expect(feed).toHaveAttribute('aria-hidden', 'false')
    const status = feed.querySelector('.map-drawer__status')
    expect(status).toHaveAttribute('aria-live', 'polite')
    expect(status).toHaveTextContent('Загружаем…')

    const closeButton = screen.getByRole('button', {
      name: 'Закрыть ленту событий',
    })
    expect(closeButton).toHaveAttribute('aria-controls', 'events-feed')
    await user.click(closeButton)

    expect(feed).toHaveAttribute('aria-hidden', 'true')
    expect(feed).not.toHaveClass('map-drawer--open')
    expect(
      screen.queryByRole('button', { name: 'Закрыть ленту событий' }),
    ).not.toBeInTheDocument()

    const toggle = screen.getByRole('button', { name: 'Лента событий' })
    expect(toggle).toHaveAttribute('aria-controls', 'events-feed')
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(toggle)
    expect(
      screen.getByRole('button', { name: 'Закрыть ленту событий' }),
    ).toBeVisible()

    await setBounds(user)
    await screen.findByText('Утренняя пробежка')
    await waitFor(() => expect(status).toHaveTextContent('1'))

    const cardButton = screen.getByRole('button', {
      name: 'Выбрать событие: Утренняя пробежка',
    })
    expect(cardButton).toHaveAttribute('aria-pressed', 'false')
    await user.click(cardButton)
    expect(cardButton).toHaveAttribute('aria-pressed', 'true')
  })

  it('логирует только факты map.* без значений фильтров и координат', async () => {
    const infoSpy = vi.spyOn(clientLogger, 'info').mockImplementation(() => {})
    const warnSpy = vi.spyOn(clientLogger, 'warn').mockImplementation(() => {})
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')

    await user.type(
      screen.getByLabelText('Поиск по названию'),
      'секретный запрос',
    )
    await user.click(screen.getByRole('button', { name: 'Применить' }))
    await waitFor(() =>
      expect(infoSpy).toHaveBeenCalledWith('map.filters_applied'),
    )
    await waitFor(() =>
      expect(infoSpy).toHaveBeenCalledWith('map.events_loaded', { count: 1 }),
    )

    await user.click(
      screen.getByRole('button', { name: /Утренняя пробежка/ }),
    )
    await user.click(screen.getByRole('button', { name: 'Сбросить' }))
    await waitFor(() =>
      expect(infoSpy).toHaveBeenCalledWith('map.filters_reset'),
    )
    await user.click(screen.getByRole('button', { name: 'Создать здесь' }))

    expect(infoSpy).toHaveBeenCalledWith('map.opened')
    expect(infoSpy).toHaveBeenCalledWith('map.filters_submitted')
    expect(infoSpy).toHaveBeenCalledWith('map.filters_applied')
    expect(infoSpy).toHaveBeenCalledWith('map.events_loaded', { count: 1 })
    expect(infoSpy).toHaveBeenCalledWith('map.event_selected')
    expect(infoSpy).toHaveBeenCalledWith('map.filters_reset')
    expect(infoSpy).toHaveBeenCalledWith('map.create_clicked')
    expect(warnSpy).not.toHaveBeenCalled()

    const logged = JSON.stringify([...infoSpy.mock.calls, ...warnSpy.mock.calls])
    expect(logged).not.toContain('секретный запрос')
    expect(logged).not.toContain('Утренняя пробежка')
    expect(logged).not.toContain('55.5')
    expect(logged).not.toContain('37.3')
  })

  it('логирует ошибки валидации фильтров без значений', async () => {
    const warnSpy = vi.spyOn(clientLogger, 'warn').mockImplementation(() => {})
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await screen.findByText('Утренняя пробежка')
    mockedStreamEventsInBounds.mockClear()

    fireEvent.change(screen.getByLabelText('С даты'), {
      target: { value: '2026-12-27' },
    })
    const timeTo = screen.getByLabelText('По дату')
    fireEvent.change(timeTo, { target: { value: '2026-12-26' } })
    fireEvent.blur(timeTo)
    expect(warnSpy).toHaveBeenCalledWith('map.filter_field_invalid', {
      field: 'timeTo',
    })

    await user.click(screen.getByRole('button', { name: 'Применить' }))
    expect(warnSpy).toHaveBeenCalledWith('map.filters_validation_failed', {
      fields: 'timeTo',
    })
    expect(mockedStreamEventsInBounds).not.toHaveBeenCalled()

    const logged = JSON.stringify(warnSpy.mock.calls)
    expect(logged).not.toContain('2026-12-27')
    expect(logged).not.toContain('2026-12-26')
  })

  it('логирует отказ загрузки данных без сообщения backend', async () => {
    const warnSpy = vi.spyOn(clientLogger, 'warn').mockImplementation(() => {})
    const user = userEvent.setup()
    const failure = () =>
      new ApiError({
        status: 500,
        code: 'INTERNAL_ERROR',
        message: 'SQL SELECT secret',
      })
    mockedListSportTypes.mockRejectedValueOnce(failure())
    mockedStreamEventsInBounds.mockRejectedValueOnce(failure())
    renderMap()

    expect(
      await screen.findByText('Не удалось загрузить виды спорта.'),
    ).toBeVisible()
    await setBounds(user)
    expect(
      await screen.findByText('Сервер временно недоступен. Попробуйте позже.'),
    ).toBeVisible()

    expect(warnSpy).toHaveBeenCalledWith('map.sport_types_failed', {
      status: 500,
      code: 'INTERNAL_ERROR',
    })
    expect(warnSpy).toHaveBeenCalledWith('map.events_failed', {
      status: 500,
      code: 'INTERNAL_ERROR',
    })
    expect(JSON.stringify(warnSpy.mock.calls)).not.toContain('SQL SELECT')
  })

  it('показывает безопасную ошибку и повторяет загрузку', async () => {
    const user = userEvent.setup()
    mockedStreamEventsInBounds
      .mockRejectedValueOnce(
        new ApiError({
          status: 500,
          code: 'INTERNAL_ERROR',
          message: 'SQL SELECT * FROM events',
        }),
      )
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)

    expect(
      await screen.findByText('Сервер временно недоступен. Попробуйте позже.'),
    ).toBeVisible()
    expect(screen.queryByText(/SQL SELECT/)).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Повторить' }))
    expect(await screen.findByText('Утренняя пробежка')).toBeVisible()
  })

  it('переходит к созданию события с координатами точки карты', async () => {
    const user = userEvent.setup()
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)

    await user.click(screen.getByRole('button', { name: 'Создать здесь' }))

    expect(screen.getByTestId('event-create-route')).toHaveTextContent(
      'Форма события',
    )
  })

  it('центрирует карту на созданном событии и выбирает его', async () => {
    const user = userEvent.setup()
    renderMap({
      pathname: '/map',
      state: {
        eventFocus: {
          eventId: 'event-1',
          latitude: 54.1876,
          longitude: 45.1778,
        },
      },
    })

    expect(await screen.findByTestId('map-center')).toHaveTextContent(
      '54.1876,45.1778',
    )
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    expect(screen.getByTestId('map-selected')).toHaveTextContent('event-1')
    expect(
      screen.getByText('Событие создано и показано на карте.'),
    ).toBeVisible()
    await setBounds(user)
    expect(
      await screen.findByRole('heading', { name: 'Утренняя пробежка' }),
    ).toBeVisible()
    expect(screen.getByTestId('map-selected')).toHaveTextContent('event-1')
  })

  it('отменяет старый запрос при изменении области карты', async () => {
    const user = userEvent.setup()
    let firstSignal: AbortSignal | undefined
    mockedStreamEventsInBounds
      .mockImplementationOnce((_filters, _bounds, signal) => {
        firstSignal = signal
        return new Promise(() => undefined)
      })
    renderMap()
    await screen.findByRole('option', { name: 'Лёгкая атлетика и бег' })
    await setBounds(user)
    await waitFor(() => expect(mockedStreamEventsInBounds).toHaveBeenCalledTimes(1))

    await setBounds(user)

    await waitFor(() =>
      expect(mockedStreamEventsInBounds).toHaveBeenCalledTimes(2),
    )
    expect(firstSignal?.aborted).toBe(true)
  })
})
