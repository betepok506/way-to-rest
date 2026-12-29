import { describe, expect, it } from 'vitest'
import {
  buildCreateEventInput,
  buildEventCreatePath,
  coordinatesFromFields,
  createEventFormValues,
  defaultTimeZone,
  formatCoordinate,
  isValidTimeZone,
  localDateTimeToUtc,
  parseCoordinates,
  validateEventCreate,
  type EventCreateFormValues,
} from './eventCreateForm'

const NOW = new Date('2026-12-26T00:00:00Z')
const DEFAULT_TIME_ZONE = 'Europe/Moscow'

function validValues(
  overrides: Partial<EventCreateFormValues> = {},
): EventCreateFormValues {
  return {
    ...createEventFormValues(DEFAULT_TIME_ZONE, {
      latitude: 54.187558,
      longitude: 45.177761,
    }),
    name: 'Утренняя пробежка',
    description: 'Лёгкий бег в парке',
    sportTypeId: 'sport-1',
    startsDate: '2026-12-27',
    startsTime: '10:00',
    endsDate: '2026-12-27',
    endsTime: '11:00',
    address: 'Саранск, Советская улица, 1',
    ...overrides,
  }
}

describe('eventCreateForm', () => {
  it('преобразует местное время в UTC с учётом часового пояса', () => {
    expect(
      localDateTimeToUtc('2026-12-26T10:00', 'Europe/Moscow')?.toISOString(),
    ).toBe('2026-12-26T07:00:00.000Z')
    expect(
      localDateTimeToUtc('2026-01-15T10:00', 'America/New_York')?.toISOString(),
    ).toBe('2026-01-15T15:00:00.000Z')
    expect(
      localDateTimeToUtc('2026-07-15T10:00', 'America/New_York')?.toISOString(),
    ).toBe('2026-07-15T14:00:00.000Z')
    expect(
      localDateTimeToUtc('2026-12-26T10:00', 'UTC')?.toISOString(),
    ).toBe('2026-12-26T10:00:00.000Z')
  })

  it('отклоняет несуществующее местное время при переходе часов', () => {
    expect(
      localDateTimeToUtc('2026-03-08T02:30', 'America/New_York'),
    ).toBeNull()
    expect(
      localDateTimeToUtc('2026-11-01T01:30', 'America/New_York'),
    ).not.toBeNull()
  })

  it('выбирает часовой пояс профиля и проверяет IANA-имя', () => {
    expect(defaultTimeZone('Asia/Yekaterinburg')).toBe('Asia/Yekaterinburg')
    expect(isValidTimeZone('Europe/Moscow')).toBe(true)
    expect(isValidTimeZone('Mars/Olympus')).toBe(false)
    expect(isValidTimeZone(defaultTimeZone('Mars/Olympus'))).toBe(true)
  })

  it('читает координаты из query и строит обратный путь', () => {
    expect(parseCoordinates('54.187558', '45.177761')).toEqual({
      latitude: 54.187558,
      longitude: 45.177761,
    })
    expect(parseCoordinates('91', '45')).toBeNull()
    expect(parseCoordinates('', '45')).toBeNull()
    expect(
      buildEventCreatePath({ latitude: 54.1875584, longitude: 45.1777614 }),
    ).toBe('/events/new?lat=54.187558&lng=45.177761')
    expect(formatCoordinate(-0)).toBe('0')
    expect(coordinatesFromFields('54,5', '45,5')).toEqual({
      latitude: 54.5,
      longitude: 45.5,
    })
  })

  it('создаёт пустую форму с типом доступности OPEN', () => {
    const values = createEventFormValues(DEFAULT_TIME_ZONE)
    expect(values.accessType).toBe('OPEN')
    expect(values.latitude).toBe('')
    expect(values.longitude).toBe('')
    expect(values.timeZone).toBe(DEFAULT_TIME_ZONE)
  })

  it('принимает корректную форму', () => {
    expect(validateEventCreate(validValues(), NOW)).toEqual({})
  })

  it('проверяет обязательные поля, длину и недопустимые символы', () => {
    const errors = validateEventCreate(
      validValues({
        name: '',
        description: ' ',
        sportTypeId: '',
        startsDate: '',
        startsTime: '',
        endsDate: '',
        endsTime: '',
        timeZone: '',
        address: '',
        latitude: '',
        longitude: '',
        maxParticipants: '1.5',
      }),
      NOW,
    )
    expect(errors.name).toBeDefined()
    expect(errors.description).toBeDefined()
    expect(errors.sportTypeId).toBeDefined()
    expect(errors.startsDate).toBeDefined()
    expect(errors.startsTime).toBeDefined()
    expect(errors.endsDate).toBeDefined()
    expect(errors.endsTime).toBeDefined()
    expect(errors.timeZone).toBeDefined()
    expect(errors.address).toBeDefined()
    expect(errors.latitude).toBeDefined()
    expect(errors.longitude).toBeDefined()
    expect(errors.maxParticipants).toBeDefined()

    const tooLong = validateEventCreate(
      validValues({
        name: 'я'.repeat(151),
        description: 'я'.repeat(2001),
        placeName: 'я'.repeat(201),
        address: 'я'.repeat(501),
        equipment: 'я'.repeat(1001),
      }),
      NOW,
    )
    expect(tooLong.name).toContain('150')
    expect(tooLong.description).toContain('2000')
    expect(tooLong.placeName).toContain('200')
    expect(tooLong.address).toContain('500')
    expect(tooLong.equipment).toContain('1000')

    const control = validateEventCreate(
      validValues({ name: 'Пробежка\u0000' }),
      NOW,
    )
    expect(control.name).toBe('Уберите недопустимые символы.')
  })

  it('принимает значения ровно на границе максимальной длины', () => {
    const boundary = validValues({
      name: 'я'.repeat(150),
      description: 'я'.repeat(2000),
      placeName: 'я'.repeat(200),
      address: 'я'.repeat(500),
      equipment: 'я'.repeat(1000),
      restrictions: 'я'.repeat(1000),
    })

    expect(validateEventCreate(boundary, NOW)).toEqual({})
  })

  it('проверяет даты, часовой пояс и завершение в прошлом', () => {
    const range = validateEventCreate(
      validValues({
        startsDate: '2026-12-27',
        startsTime: '11:00',
        endsDate: '2026-12-27',
        endsTime: '10:00',
      }),
      NOW,
    )
    expect(range.endsTime).toBe('Окончание должно быть позже начала.')

    const past = validateEventCreate(
      validValues({
        startsDate: '2026-12-25',
        startsTime: '10:00',
        endsDate: '2026-12-25',
        endsTime: '11:00',
      }),
      NOW,
    )
    expect(past.endsTime).toBe('Окончание события должно быть в будущем.')

    const badZone = validateEventCreate(
      validValues({ timeZone: 'Mars/Olympus' }),
      NOW,
    )
    expect(badZone.timeZone).toContain('Europe/Moscow')

    const nonexistent = validateEventCreate(
      validValues({
        timeZone: 'America/New_York',
        startsDate: '2026-03-08',
        startsTime: '02:30',
        endsDate: '2026-03-08',
        endsTime: '03:30',
      }),
      NOW,
    )
    expect(nonexistent.startsTime).toBe(
      'В выбранном часовом поясе такого времени нет.',
    )
  })

  it('проверяет координаты и максимум участников', () => {
    const errors = validateEventCreate(
      validValues({
        latitude: '91',
        longitude: '-181',
        maxParticipants: '10001',
      }),
      NOW,
    )
    expect(errors.latitude).toBe('Укажите точку на карте.')
    expect(errors.longitude).toBe('Укажите точку на карте.')
    expect(errors.maxParticipants).toBe('Укажите целое число от 1 до 10000.')
  })

  it('собирает payload только из полей API и обрезает значения', () => {
    const input = buildCreateEventInput(
      validValues({
        name: '  Утренняя пробежка  ',
        description: '  Лёгкий бег  ',
        placeName: '  Парк  ',
        address: '  Саранск, Советская улица, 1  ',
        equipment: '  Вода  ',
        restrictions: '   ',
        maxParticipants: ' 20 ',
        timeZone: ' Europe/Moscow ',
      }),
      NOW,
    )

    expect(input).toMatchObject({
      name: 'Утренняя пробежка',
      description: 'Лёгкий бег',
      sport_type_id: 'sport-1',
      access_type: 'OPEN',
      starts_at: '2026-12-27T07:00:00.000Z',
      ends_at: '2026-12-27T08:00:00.000Z',
      time_zone: 'Europe/Moscow',
      place_name: 'Парк',
      address: 'Саранск, Советская улица, 1',
      latitude: 54.187558,
      longitude: 45.177761,
      equipment: 'Вода',
      restrictions: null,
      max_participants: 20,
    })
    expect(input).not.toHaveProperty('author_id')
    expect(input).not.toHaveProperty('community_id')
  })

  it('не собирает payload для невалидных значений', () => {
    expect(
      buildCreateEventInput(validValues({ latitude: '100' }), NOW),
    ).toBeNull()
  })
})
