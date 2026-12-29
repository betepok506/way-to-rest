import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { AuthContext } from '../auth/auth-context'
import { makeAuthValue, makeProfile } from '../../test/authFixtures'
import { getRankingMeta } from '../rankings/rankingsApi'
import { ProfileEditPage } from './ProfileEditPage'

vi.mock('../rankings/rankingsApi', () => ({
  getRankingMeta: vi.fn().mockResolvedValue({
    categories: [
      { code: 'AMATEUR', name: 'Любитель' },
      { code: 'PROFESSIONAL', name: 'Профессионал' },
      { code: 'KMS', name: 'КМС' },
    ],
    cities: [],
    window_days: 90,
    history_days: 180,
  }),
  isAbortError: () => false,
}))

function renderProfileEdit(
  profile = makeProfile(),
  updateProfile = vi.fn().mockResolvedValue(undefined),
) {
  const value = makeAuthValue({ profile, updateProfile })
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={['/profile/edit']}>
        <ProfileEditPage />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  return { profile, updateProfile, value }
}

describe('ProfileEditPage', () => {
  it('сохраняет город, который есть в новом регионе, и фильтрует варианты', async () => {
    const user = userEvent.setup()
    renderProfileEdit(
      makeProfile({
        region: 'Калининградская область',
        city: 'Советск',
      }),
    )

    const region = screen.getByRole('combobox', { name: 'Регион' })
    await user.selectOptions(region, 'region:Кировская область')
    expect(screen.getByRole('combobox', { name: 'Город' })).toHaveValue('Советск')

    await user.selectOptions(region, 'republic:Татарстан')
    expect(screen.getByRole('combobox', { name: 'Город' })).toHaveValue('')
    const city = screen.getByRole('combobox', { name: 'Город' })
    expect(within(city).getByRole('option', { name: 'Казань' })).toBeInTheDocument()
    expect(
      within(city).queryByRole('option', { name: 'Химки' }),
    ).not.toBeInTheDocument()
  })

  it('очищает недопустимый город с уведомлением и не отправляет его', async () => {
    const user = userEvent.setup()
    const { updateProfile } = renderProfileEdit()

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Регион' }),
      'republic:Татарстан',
    )

    expect(screen.getByRole('combobox', { name: 'Город' })).toHaveValue('')
    expect(screen.getByRole('status')).toHaveTextContent(
      'Город очищен: он не относится к выбранному региону.',
    )

    await user.click(screen.getByRole('button', { name: 'Сохранить изменения' }))
    await waitFor(() =>
      expect(updateProfile).toHaveBeenCalledWith({
        republic: 'Татарстан',
        clear_fields: ['region', 'city'],
      }),
    )
  })

  it('при смене страны очищает российскую географию до отправки', async () => {
    const user = userEvent.setup()
    const { updateProfile } = renderProfileEdit()

    const country = screen.getByLabelText('Страна')
    await user.clear(country)
    await user.type(country, 'Казахстан')
    fireEvent.submit(country.closest('form')!)

    expect(
      await screen.findByText(
        'Регион и город очищены: они не относятся к выбранной стране.',
      ),
    ).toBeVisible()
    expect(updateProfile).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Сохранить изменения' }))
    await waitFor(() =>
      expect(updateProfile).toHaveBeenCalledWith({
        country: 'Казахстан',
        clear_fields: ['region', 'city'],
      }),
    )
  })

  it('показывает ошибку формы и не стирает её при правке другого поля', async () => {
    const user = userEvent.setup()
    const updateProfile = vi.fn().mockRejectedValue(
      new ApiError({
        status: 500,
        code: 'INTERNAL_ERROR',
        message: 'SQL SELECT * FROM users',
      }),
    )
    renderProfileEdit(makeProfile(), updateProfile)

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Часовой пояс' }),
      'Asia/Yekaterinburg',
    )
    await user.click(screen.getByRole('button', { name: 'Сохранить изменения' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Сервер временно недоступен. Попробуйте позже.',
    )
    await user.type(screen.getByLabelText('Страна'), ' ')
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Сервер временно недоступен. Попробуйте позже.',
    )
    expect(screen.queryByText(/SQL SELECT/)).not.toBeInTheDocument()
  })

  it('показывает понятное сообщение при 429 и не раскрывает сырой текст', async () => {
    const user = userEvent.setup()
    const updateProfile = vi.fn().mockRejectedValue(
      new ApiError({
        status: 429,
        code: 'RATE_LIMIT_EXCEEDED',
        message: 'rate-limit-secret-detail',
      }),
    )
    renderProfileEdit(makeProfile(), updateProfile)

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Часовой пояс' }),
      'Asia/Yekaterinburg',
    )
    await user.click(screen.getByRole('button', { name: 'Сохранить изменения' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Слишком много попыток. Попробуйте немного позже.',
    )
    expect(screen.queryByText(/rate-limit-secret-detail/)).not.toBeInTheDocument()
  })

  it('маппит INVALID_TIME_ZONE на поле и связывает ошибку с select', async () => {
    const user = userEvent.setup()
    const updateProfile = vi.fn().mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'INVALID_TIME_ZONE',
        message: 'Некорректный часовой пояс',
      }),
    )
    renderProfileEdit(makeProfile(), updateProfile)

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Часовой пояс' }),
      'Asia/Yekaterinburg',
    )
    await user.click(screen.getByRole('button', { name: 'Сохранить изменения' }))

    const timeZone = screen.getByRole('combobox', { name: 'Часовой пояс' })
    expect(await screen.findByText('Проверьте часовой пояс. Например, Europe/Moscow.')).toBeVisible()
    expect(timeZone).toHaveAttribute('aria-invalid', 'true')
    expect(timeZone).toHaveAccessibleDescription(/Проверьте часовой пояс/)
  })

  it('переключает регион на ручной ввод для другой страны и задаёт maxLength', async () => {
    const user = userEvent.setup()
    renderProfileEdit()

    const country = screen.getByLabelText('Страна')
    await user.clear(country)
    await user.type(country, 'Казахстан')
    await user.tab()

    const region = await screen.findByRole('textbox', { name: 'Регион' })
    expect(region.tagName).toBe('INPUT')
    expect(region).toHaveAttribute('maxlength', '100')
    expect(screen.getByLabelText('Страна')).toHaveAttribute('maxlength', '100')
    expect(screen.getByRole('textbox', { name: 'Город' })).toHaveAttribute(
      'maxlength',
      '100',
    )
  })

  it('проверяет длину региона при blur и снимает ошибку после исправления', async () => {
    const user = userEvent.setup()
    renderProfileEdit()

    const country = screen.getByLabelText('Страна')
    await user.clear(country)
    await user.type(country, 'Казахстан')
    await user.tab()

    const region = await screen.findByRole('textbox', { name: 'Регион' })
    fireEvent.change(region, { target: { value: 'я'.repeat(101) } })
    fireEvent.blur(region)

    expect(await screen.findByText('Слишком длинное значение.')).toBeVisible()
    expect(region).toHaveAttribute('aria-invalid', 'true')
    expect(region).toHaveAccessibleDescription('Слишком длинное значение.')

    await user.clear(region)
    await user.type(region, 'Алматы')
    expect(
      screen.queryByText('Слишком длинное значение.'),
    ).not.toBeInTheDocument()
  })

  it('блокирует поля и кнопку во время сохранения', async () => {
    const user = userEvent.setup()
    let resolveUpdate: () => void = () => undefined
    const updateProfile = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveUpdate = resolve
        }),
    )
    renderProfileEdit(makeProfile(), updateProfile)

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Часовой пояс' }),
      'Asia/Yekaterinburg',
    )
    await user.click(screen.getByRole('button', { name: 'Сохранить изменения' }))

    await waitFor(() => expect(screen.getByLabelText('Страна')).toBeDisabled())
    expect(screen.getByRole('combobox', { name: 'Регион' })).toBeDisabled()
    expect(screen.getByRole('combobox', { name: 'Город' })).toBeDisabled()
    expect(
      screen.getByRole('combobox', { name: 'Часовой пояс' }),
    ).toBeDisabled()
    expect(
      screen.getByRole('button', { name: 'Сохраняем…' }),
    ).toBeDisabled()
    expect(
      screen.getByRole('button', { name: 'Сохраняем…' }).closest('form'),
    ).toHaveAttribute('aria-busy', 'true')

    act(() => resolveUpdate())
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: 'Сохранить изменения' }),
      ).toBeEnabled(),
    )
    expect(
      screen
        .getByRole('button', { name: 'Сохранить изменения' })
        .closest('form'),
    ).toHaveAttribute('aria-busy', 'false')
  })

  it('отправляет форму с клавиатуры по Enter и сохраняет введённые данные', async () => {
    const user = userEvent.setup()
    const { updateProfile } = renderProfileEdit()

    const country = screen.getByLabelText('Страна')
    await user.clear(country)
    await user.type(country, 'Казахстан')
    await user.keyboard('{Enter}')

    expect(
      await screen.findByText(
        'Регион и город очищены: они не относятся к выбранной стране.',
      ),
    ).toBeVisible()
    expect(updateProfile).not.toHaveBeenCalled()

    await user.keyboard('{Enter}')
    await waitFor(() =>
      expect(updateProfile).toHaveBeenCalledWith({
        country: 'Казахстан',
        clear_fields: ['region', 'city'],
      }),
    )
  })

  it('логирует открытие и изменения без значений полей', async () => {
    const user = userEvent.setup()
    const info = vi.spyOn(console, 'info').mockImplementation(() => undefined)
    renderProfileEdit()

    expect(info.mock.calls.flat().join(' ')).toContain('profile.edit_opened')
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Регион' }),
      'republic:Татарстан',
    )

    const logs = info.mock.calls.flat().join(' ')
    expect(logs).toContain('profile.geography_subject_changed')
    expect(logs).not.toContain('Москва')
    expect(logs).not.toContain('Татарстан')
    expect(logs).not.toContain('runner_ivan')
  })

  it('сохраняет ФИО и категорию и ограничивает длину ФИО', async () => {
    const user = userEvent.setup()
    const { updateProfile } = renderProfileEdit()

    const lastName = screen.getByLabelText('Фамилия')
    expect(lastName).toHaveAttribute('maxlength', '100')
    expect(screen.getByLabelText('Имя')).toHaveAttribute('maxlength', '100')
    expect(screen.getByLabelText('Отчество')).toHaveAttribute(
      'maxlength',
      '100',
    )
    const category = await screen.findByRole('combobox', {
      name: 'Категория участника',
    })
    await waitFor(() => expect(category).toBeEnabled())
    expect(
      within(category).queryByRole('option', { name: 'Не указана' }),
    ).not.toBeInTheDocument()

    await user.type(lastName, 'Иванов')
    await user.type(screen.getByLabelText('Имя'), 'Иван')
    await user.type(screen.getByLabelText('Отчество'), 'Иванович')
    await user.selectOptions(category, 'KMS')
    await user.click(screen.getByRole('button', { name: 'Сохранить изменения' }))

    await waitFor(() =>
      expect(updateProfile).toHaveBeenCalledWith({
        last_name: 'Иванов',
        first_name: 'Иван',
        middle_name: 'Иванович',
        category: 'KMS',
      }),
    )
  })

  it('оставляет текущую категорию при недоступном справочнике', async () => {
    vi.mocked(getRankingMeta).mockRejectedValueOnce(
      new ApiError({
        status: 0,
        code: 'NETWORK_ERROR',
        message: 'raw-network-detail',
      }),
    )
    renderProfileEdit()

    expect(
      await screen.findByText(/Не удалось загрузить список категорий/),
    ).toBeVisible()
    const category = screen.getByRole('combobox', {
      name: 'Категория участника',
    })
    expect(category).toBeDisabled()
    expect(category).toHaveValue('AMATEUR')
    expect(screen.queryByText(/raw-network-detail/)).not.toBeInTheDocument()
  })
})
