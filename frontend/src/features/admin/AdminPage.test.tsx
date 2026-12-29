import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { clientLogger } from '../../shared/logging/clientLogger'
import { AuthContext } from '../auth/auth-context'
import { makeAuthValue } from '../../test/authFixtures'
import { AdminPage } from './AdminPage'
import {
  createCategory,
  createRatingTitle,
  createSportField,
  deleteCategory,
  deleteRatingTitle,
  deleteSportField,
  getAdminOverview,
  listCategories,
  listRatingTitles,
  listSportFields,
  updateCategory,
  updateRatingTitle,
  updateSportField,
} from './adminApi'
import type {
  ParticipantCategory,
  RatingTitle,
  SportField,
} from './types'

vi.mock('./adminApi', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./adminApi')>()
  return {
    ...actual,
    getAdminOverview: vi.fn(),
    listSportFields: vi.fn(),
    createSportField: vi.fn(),
    updateSportField: vi.fn(),
    deleteSportField: vi.fn(),
    listCategories: vi.fn(),
    createCategory: vi.fn(),
    updateCategory: vi.fn(),
    deleteCategory: vi.fn(),
    listRatingTitles: vi.fn(),
    createRatingTitle: vi.fn(),
    updateRatingTitle: vi.fn(),
    deleteRatingTitle: vi.fn(),
  }
})

const mockedGetAdminOverview = vi.mocked(getAdminOverview)
const mockedListSportFields = vi.mocked(listSportFields)
const mockedCreateSportField = vi.mocked(createSportField)
const mockedUpdateSportField = vi.mocked(updateSportField)
const mockedDeleteSportField = vi.mocked(deleteSportField)
const mockedListCategories = vi.mocked(listCategories)
const mockedCreateCategory = vi.mocked(createCategory)
const mockedUpdateCategory = vi.mocked(updateCategory)
const mockedDeleteCategory = vi.mocked(deleteCategory)
const mockedListRatingTitles = vi.mocked(listRatingTitles)
const mockedCreateRatingTitle = vi.mocked(createRatingTitle)
const mockedUpdateRatingTitle = vi.mocked(updateRatingTitle)
const mockedDeleteRatingTitle = vi.mocked(deleteRatingTitle)

const distanceField: SportField = {
  id: 'field-distance',
  sport: 'RUNNING',
  metric: 'distance_km',
  coefficient: 10,
  created_at: '2026-12-29T12:00:00Z',
  updated_at: '2026-12-29T12:00:00Z',
}

const durationField: SportField = {
  id: 'field-duration',
  sport: 'RUNNING',
  metric: 'duration_minutes',
  coefficient: 0.5,
  created_at: '2026-12-29T12:00:00Z',
  updated_at: '2026-12-29T12:00:00Z',
}

const amateurCategory: ParticipantCategory = {
  id: 'category-amateur',
  code: 'AMATEUR',
  name: 'Любитель',
  coefficient: 1,
  sort_order: 1,
  created_at: '2026-12-29T12:00:00Z',
  updated_at: '2026-12-29T12:00:00Z',
}

const noviceTitle: RatingTitle = {
  id: 'title-novice',
  sport: 'ALL',
  title: 'Новичок',
  color: '#6B7280',
  min_points: 0,
  created_at: '2026-12-29T12:00:00Z',
  updated_at: '2026-12-29T12:00:00Z',
}

function renderAdmin(isAdmin = true) {
  render(
    <AuthContext.Provider value={makeAuthValue({ isAdmin })}>
      <AdminPage />
    </AuthContext.Provider>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedGetAdminOverview.mockResolvedValue({
    users_count: 120,
    active_users_count: 114,
  })
  mockedListSportFields.mockResolvedValue({
    items: [distanceField, durationField],
    next_cursor: null,
    has_more: false,
  })
  mockedCreateSportField.mockResolvedValue({
    ...distanceField,
    id: 'field-calories',
    metric: 'calories',
    coefficient: 0.02,
  })
  mockedUpdateSportField.mockResolvedValue({
    ...distanceField,
    coefficient: 20,
  })
  mockedDeleteSportField.mockResolvedValue(undefined)
  mockedListCategories.mockResolvedValue({
    items: [amateurCategory],
    next_cursor: null,
    has_more: false,
  })
  mockedCreateCategory.mockResolvedValue({
    ...amateurCategory,
    id: 'category-ms',
    code: 'MS',
    name: 'Мастер спорта',
    coefficient: 1.35,
    sort_order: 2,
  })
  mockedUpdateCategory.mockResolvedValue({
    ...amateurCategory,
    name: 'Любитель 2',
    coefficient: 1.1,
  })
  mockedDeleteCategory.mockResolvedValue(undefined)
  mockedListRatingTitles.mockResolvedValue({
    items: [noviceTitle],
    next_cursor: null,
    has_more: false,
  })
  mockedCreateRatingTitle.mockResolvedValue({
    ...noviceTitle,
    id: 'title-amateur',
    title: 'Любитель',
    color: '#0369A1',
    min_points: 100,
  })
  mockedUpdateRatingTitle.mockResolvedValue({
    ...noviceTitle,
    title: 'Новичок 2',
    color: '#ABCDEF',
    min_points: 10,
  })
  mockedDeleteRatingTitle.mockResolvedValue(undefined)
})

describe('AdminPage', () => {
  it('показывает отказ не-администратору и не запрашивает данные', () => {
    renderAdmin(false)

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent('Недостаточно прав для администрирования.')
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
    expect(mockedGetAdminOverview).not.toHaveBeenCalled()
    expect(mockedListSportFields).not.toHaveBeenCalled()
    expect(mockedListCategories).not.toHaveBeenCalled()
    expect(mockedListRatingTitles).not.toHaveBeenCalled()
  })

  it('показывает «Общее» с числом зарегистрированных пользователей', async () => {
    renderAdmin()

    expect(
      await screen.findByText('Зарегистрированные пользователи'),
    ).toBeVisible()
    expect(await screen.findByText('120')).toBeVisible()
    expect(screen.getByText('Активные пользователи')).toBeVisible()
    expect(screen.getByText('114')).toBeVisible()
    expect(mockedGetAdminOverview).toHaveBeenCalledTimes(1)
  })

  it('показывает безопасную ошибку загрузки «Общего» и повторяет запрос', async () => {
    const user = userEvent.setup()
    mockedGetAdminOverview.mockRejectedValueOnce(
      new ApiError({
        status: 500,
        code: 'INTERNAL_ERROR',
        message: 'overview-secret',
      }),
    )
    renderAdmin()

    expect(
      await screen.findByText(
        'Сервер временно недоступен. Попробуйте позже.',
      ),
    ).toBeVisible()
    expect(screen.queryByText(/overview-secret/)).not.toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: 'Повторить загрузку' }),
    )
    expect(await screen.findByText('120')).toBeVisible()
  })

  it('переключает вкладки и сохраняет выбранный вид коэффициентов', async () => {
    const user = userEvent.setup()
    renderAdmin()

    expect(
      await screen.findByLabelText('Коэффициент · Дистанция, км'),
    ).toBeVisible()

    await user.selectOptions(
      screen.getByLabelText('Вид тренировки'),
      'CYCLING',
    )
    await waitFor(() =>
      expect(mockedListSportFields).toHaveBeenCalledWith(
        'CYCLING',
        expect.any(AbortSignal),
      ),
    )

    await user.click(screen.getByRole('tab', { name: 'Категории' }))
    expect(
      await screen.findByLabelText('Название категории AMATEUR'),
    ).toBeVisible()
    expect(
      screen.getByRole('tab', { name: 'Категории' }),
    ).toHaveAttribute('aria-selected', 'true')
    expect(mockedListCategories).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole('tab', { name: 'Титулы' }))
    expect(
      await screen.findByLabelText('Название титула Новичок'),
    ).toBeVisible()
    expect(mockedListRatingTitles).toHaveBeenCalledWith(
      'ALL',
      expect.any(AbortSignal),
    )

    await user.click(
      screen.getByRole('tab', { name: 'Коэффициенты видов' }),
    )
    expect(
      await screen.findByLabelText('Коэффициент · Дистанция, км'),
    ).toBeVisible()
    expect(screen.getByLabelText('Вид тренировки')).toHaveValue(
      'CYCLING',
    )
  })

  it('проверяет коэффициент при blur и снимает ошибку после исправления', async () => {
    const user = userEvent.setup()
    renderAdmin()

    const input = await screen.findByLabelText(
      'Коэффициент · Дистанция, км',
    )
    await user.clear(input)
    await user.tab()

    expect(
      await screen.findByText('Укажите число от 0 до 1 000 000.'),
    ).toBeVisible()
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(mockedUpdateSportField).not.toHaveBeenCalled()

    await user.type(input, '5')
    expect(
      screen.queryByText('Укажите число от 0 до 1 000 000.'),
    ).not.toBeInTheDocument()
  })

  it('проверяет код категории и цвет титула при blur', async () => {
    const user = userEvent.setup()
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.click(screen.getByRole('tab', { name: 'Категории' }))
    await screen.findByLabelText('Название категории AMATEUR')

    const code = screen.getByLabelText('Код новой категории')
    expect(code).toHaveAttribute('maxlength', '32')
    await user.type(code, '1bad')
    await user.tab()
    expect(
      await screen.findByText(
        'Код: 2–32 латинских символа, первая — буква; допустимы цифры и подчёркивание.',
      ),
    ).toBeVisible()

    await user.click(screen.getByRole('tab', { name: 'Титулы' }))
    await screen.findByLabelText('Название титула Новичок')

    const color = screen.getByLabelText('Цвет нового титула')
    expect(color).toHaveAttribute('maxlength', '7')
    expect(color).toHaveAttribute('placeholder', '#6B7280')
    expect(
      screen.getByLabelText('Название нового титула'),
    ).toHaveAttribute('maxlength', '100')
    await user.type(color, 'red')
    await user.tab()
    expect(
      await screen.findByText('Укажите цвет в формате #RRGGBB.'),
    ).toBeVisible()
    expect(mockedCreateRatingTitle).not.toHaveBeenCalled()
  })

  it('добавляет поле коэффициента', async () => {
    const user = userEvent.setup()
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.selectOptions(
      screen.getByLabelText('Метрика'),
      'calories',
    )
    await user.type(
      screen.getByLabelText('Коэффициент нового поля'),
      '0.02',
    )
    await user.click(
      screen.getByRole('button', { name: 'Добавить поле' }),
    )

    await waitFor(() =>
      expect(mockedCreateSportField).toHaveBeenCalledWith({
        sport: 'RUNNING',
        metric: 'calories',
        coefficient: 0.02,
      }),
    )
    expect(
      await screen.findByLabelText('Коэффициент · Калории, ккал'),
    ).toBeVisible()
  })

  it('изменяет коэффициент поля через PATCH и обновляет список', async () => {
    const user = userEvent.setup()
    renderAdmin()

    const input = await screen.findByLabelText(
      'Коэффициент · Дистанция, км',
    )
    await user.clear(input)
    await user.type(input, '20')
    await user.click(
      screen.getByRole('button', {
        name: 'Сохранить коэффициент: Дистанция, км',
      }),
    )

    await waitFor(() =>
      expect(mockedUpdateSportField).toHaveBeenCalledWith(
        'field-distance',
        { coefficient: 20 },
      ),
    )
    await waitFor(() => expect(input).toHaveValue(20))
  })

  it('блокирует поля и кнопки на время сохранения коэффициента', async () => {
    const user = userEvent.setup()
    let resolveUpdate: (value: SportField) => void = () => undefined
    mockedUpdateSportField.mockImplementationOnce(
      () =>
        new Promise<SportField>((resolve) => {
          resolveUpdate = resolve
        }),
    )
    renderAdmin()

    const input = await screen.findByLabelText(
      'Коэффициент · Дистанция, км',
    )
    await user.clear(input)
    await user.type(input, '20')
    const saveButton = screen.getByRole('button', {
      name: 'Сохранить коэффициент: Дистанция, км',
    })
    const deleteButton = screen.getByRole('button', {
      name: 'Удалить поле Дистанция, км',
    })
    await user.click(saveButton)

    await waitFor(() => expect(saveButton).toBeDisabled())
    expect(deleteButton).toBeDisabled()
    expect(input).toBeDisabled()
    expect(screen.getByLabelText('Вид тренировки')).toBeDisabled()

    act(() => resolveUpdate({ ...distanceField, coefficient: 20 }))
    await waitFor(() => expect(saveButton).toBeEnabled())
  })

  it('удаляет поле коэффициента', async () => {
    const user = userEvent.setup()
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.click(
      screen.getByRole('button', {
        name: 'Удалить поле Дистанция, км',
      }),
    )

    await waitFor(() =>
      expect(mockedDeleteSportField).toHaveBeenCalledWith(
        'field-distance',
      ),
    )
    await waitFor(() =>
      expect(
        screen.queryByLabelText('Коэффициент · Дистанция, км'),
      ).not.toBeInTheDocument(),
    )
  })

  it('показывает ошибку VALIDATION_ERROR без сырых деталей', async () => {
    const user = userEvent.setup()
    const warn = vi
      .spyOn(clientLogger, 'warn')
      .mockImplementation(() => undefined)
    mockedUpdateSportField.mockRejectedValueOnce(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'raw-validation-secret',
        details: {
          errors: [
            {
              loc: ['body', 'coefficient'],
              msg: 'Input should be less than or equal to 1000000',
              type: 'less_than_equal',
            },
          ],
        },
      }),
    )
    renderAdmin()

    const input = await screen.findByLabelText(
      'Коэффициент · Дистанция, км',
    )
    await user.clear(input)
    await user.type(input, '5')
    await user.click(
      screen.getByRole('button', {
        name: 'Сохранить коэффициент: Дистанция, км',
      }),
    )

    expect(
      await screen.findByText('Укажите корректный коэффициент.'),
    ).toBeVisible()
    expect(
      screen.queryByText(
        /raw-validation-secret|Input should be less than or equal/,
      ),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText(/VALIDATION_ERROR/),
    ).not.toBeInTheDocument()
    const logs = warn.mock.calls.flat().join(' ')
    expect(logs).toContain('admin.sport_field_update_failed')
    expect(logs).not.toContain('raw-validation-secret')
    expect(logs).not.toContain('Input should be less')
  })

  it('добавляет категорию с кодом в верхнем регистре', async () => {
    const user = userEvent.setup()
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.click(screen.getByRole('tab', { name: 'Категории' }))
    await screen.findByLabelText('Название категории AMATEUR')

    await user.type(
      screen.getByLabelText('Код новой категории'),
      'ms',
    )
    await user.type(
      screen.getByLabelText('Название новой категории'),
      'Мастер спорта',
    )
    await user.type(
      screen.getByLabelText('Коэффициент новой категории'),
      '1.35',
    )
    await user.click(
      screen.getByRole('button', { name: 'Добавить категорию' }),
    )

    await waitFor(() =>
      expect(mockedCreateCategory).toHaveBeenCalledWith({
        code: 'MS',
        name: 'Мастер спорта',
        coefficient: 1.35,
      }),
    )
    expect(
      await screen.findByLabelText('Название категории MS'),
    ).toBeVisible()
  })

  it('изменяет и удаляет категорию', async () => {
    const user = userEvent.setup()
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.click(screen.getByRole('tab', { name: 'Категории' }))
    const nameInput = await screen.findByLabelText(
      'Название категории AMATEUR',
    )
    const coefficientInput = screen.getByLabelText(
      'Коэффициент категории AMATEUR',
    )

    await user.clear(nameInput)
    await user.type(nameInput, 'Любитель 2')
    await user.clear(coefficientInput)
    await user.type(coefficientInput, '1.1')
    await user.click(
      screen.getByRole('button', {
        name: 'Сохранить категорию AMATEUR',
      }),
    )

    await waitFor(() =>
      expect(mockedUpdateCategory).toHaveBeenCalledWith(
        'category-amateur',
        { name: 'Любитель 2', coefficient: 1.1 },
      ),
    )
    await user.click(
      screen.getByRole('button', {
        name: 'Удалить категорию AMATEUR',
      }),
    )
    await waitFor(() =>
      expect(mockedDeleteCategory).toHaveBeenCalledWith(
        'category-amateur',
      ),
    )
    await waitFor(() =>
      expect(
        screen.queryByLabelText('Название категории AMATEUR'),
      ).not.toBeInTheDocument(),
    )
  })

  it('показывает понятное сообщение при удалении используемой категории', async () => {
    const user = userEvent.setup()
    mockedDeleteCategory.mockRejectedValueOnce(
      new ApiError({
        status: 409,
        code: 'PARTICIPANT_CATEGORY_IN_USE',
        message: 'category-in-use-secret',
      }),
    )
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.click(screen.getByRole('tab', { name: 'Категории' }))
    await screen.findByLabelText('Название категории AMATEUR')
    await user.click(
      screen.getByRole('button', {
        name: 'Удалить категорию AMATEUR',
      }),
    )

    expect(
      await screen.findByText(
        'Категорию нельзя удалить: она назначена хотя бы одному пользователю.',
      ),
    ).toBeVisible()
    expect(
      screen.queryByText(/category-in-use-secret/),
    ).not.toBeInTheDocument()
  })

  it('добавляет титул с цветом #RRGGBB', async () => {
    const user = userEvent.setup()
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.click(screen.getByRole('tab', { name: 'Титулы' }))
    await screen.findByLabelText('Название титула Новичок')

    await user.type(
      screen.getByLabelText('Название нового титула'),
      'Любитель',
    )
    await user.type(
      screen.getByLabelText('Цвет нового титула'),
      '#0369A1',
    )
    await user.type(
      screen.getByLabelText('Минимальные баллы нового титула'),
      '100',
    )
    await user.click(
      screen.getByRole('button', { name: 'Добавить титул' }),
    )

    await waitFor(() =>
      expect(mockedCreateRatingTitle).toHaveBeenCalledWith({
        sport: 'ALL',
        title: 'Любитель',
        color: '#0369A1',
        min_points: 100,
      }),
    )
    expect(
      await screen.findByLabelText('Название титула Любитель'),
    ).toBeVisible()
  })

  it('изменяет и удаляет титул', async () => {
    const user = userEvent.setup()
    renderAdmin()

    await screen.findByLabelText('Коэффициент · Дистанция, км')
    await user.click(screen.getByRole('tab', { name: 'Титулы' }))
    const titleInput = await screen.findByLabelText(
      'Название титула Новичок',
    )
    const colorInput = screen.getByLabelText('Цвет титула Новичок')
    const pointsInput = screen.getByLabelText(
      'Минимальные баллы титула Новичок',
    )

    await user.clear(titleInput)
    await user.type(titleInput, 'Новичок 2')
    await user.clear(colorInput)
    await user.type(colorInput, '#ABCDEF')
    await user.clear(pointsInput)
    await user.type(pointsInput, '10')
    await user.click(
      screen.getByRole('button', { name: 'Сохранить титул Новичок' }),
    )

    await waitFor(() =>
      expect(mockedUpdateRatingTitle).toHaveBeenCalledWith(
        'title-novice',
        {
          title: 'Новичок 2',
          color: '#ABCDEF',
          min_points: 10,
        },
      ),
    )
    await user.click(
      await screen.findByRole('button', {
        name: 'Удалить титул Новичок 2',
      }),
    )
    await waitFor(() =>
      expect(mockedDeleteRatingTitle).toHaveBeenCalledWith(
        'title-novice',
      ),
    )
    await waitFor(() =>
      expect(
        screen.queryByLabelText('Название титула Новичок 2'),
      ).not.toBeInTheDocument(),
    )
  })
})
