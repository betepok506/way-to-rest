import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { AuthContext } from './auth-context'
import { LoginForm } from './LoginForm'
import { makeAuthValue } from '../../test/authFixtures'

function renderLogin(login = vi.fn().mockResolvedValue(undefined)) {
  const value = makeAuthValue({ login })
  render(
    <AuthContext.Provider value={value}>
      <LoginForm />
    </AuthContext.Provider>,
  )
  return { login, value }
}

describe('LoginForm', () => {
  it('задаёт ограничения и проверяет поля при blur', async () => {
    const user = userEvent.setup()
    renderLogin()

    const login = screen.getByLabelText('Логин или email')
    const password = screen.getByLabelText('Пароль')
    expect(login).toHaveAttribute('maxlength', '254')
    expect(login).toHaveAttribute('autocomplete', 'username')
    expect(password).toHaveAttribute('maxlength', '72')
    expect(password).toHaveAttribute('autocomplete', 'current-password')

    await user.type(login, 'ab')
    await user.tab()

    expect(
      await screen.findByText('Логин должен содержать минимум 3 символа.'),
    ).toBeVisible()

    await user.click(login)
    await user.type(login, 'c')
    expect(
      screen.queryByText('Логин должен содержать минимум 3 символа.'),
    ).not.toBeInTheDocument()
  })

  it('блокирует пустую отправку и показывает ошибки полей', async () => {
    const user = userEvent.setup()
    const { login } = renderLogin()

    const loginField = screen.getByLabelText('Логин или email')
    const passwordField = screen.getByLabelText('Пароль')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    expect(screen.getByText('Введите логин или email.')).toBeVisible()
    expect(screen.getByText('Введите пароль.')).toBeVisible()
    expect(loginField).toHaveAttribute('aria-invalid', 'true')
    expect(loginField).toHaveAccessibleDescription('Введите логин или email.')
    expect(passwordField).toHaveAttribute('aria-invalid', 'true')
    expect(passwordField).toHaveAccessibleDescription('Введите пароль.')
    expect(login).not.toHaveBeenCalled()
  })

  it('отправляет обрезанный login и исходный пароль', async () => {
    const user = userEvent.setup()
    const { login } = renderLogin()

    await user.type(screen.getByLabelText('Логин или email'), '  runner_ivan  ')
    await user.type(screen.getByLabelText('Пароль'), '  Secret123  ')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    await waitFor(() =>
      expect(login).toHaveBeenCalledWith({
        login: 'runner_ivan',
        password: '  Secret123  ',
      }),
    )
  })

  it('показывает серверную ошибку и не стирает её при правке другого поля', async () => {
    const user = userEvent.setup()
    const login = vi.fn().mockRejectedValue(
      new ApiError({
        status: 401,
        code: 'INVALID_CREDENTIALS',
        message: 'Неверный логин или пароль',
      }),
    )
    renderLogin(login)

    await user.type(screen.getByLabelText('Логин или email'), 'runner_ivan')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Неверный логин или пароль.',
    )
    await user.type(screen.getByLabelText('Логин или email'), '_2')
    expect(screen.getByRole('alert')).toHaveTextContent('Неверный логин или пароль.')
  })

  it('не раскрывает техническое сообщение и код ошибки', async () => {
    const user = userEvent.setup()
    const login = vi.fn().mockRejectedValue(
      new ApiError({
        status: 500,
        code: 'TRACEBACK_SECRET',
        message: 'SQL SELECT * FROM users',
      }),
    )
    renderLogin(login)

    await user.type(screen.getByLabelText('Логин или email'), 'runner_ivan')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    expect(
      await screen.findByText('Сервер временно недоступен. Попробуйте позже.'),
    ).toBeVisible()
    expect(screen.queryByText(/TRACEBACK_SECRET|SQL SELECT/)).not.toBeInTheDocument()
  })

  it('показывает понятное сообщение при 429 и не пишет сырой текст в лог', async () => {
    const user = userEvent.setup()
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const login = vi.fn().mockRejectedValue(
      new ApiError({
        status: 429,
        code: 'RATE_LIMIT_EXCEEDED',
        message: 'rate-limit-secret-detail',
      }),
    )
    renderLogin(login)

    await user.type(screen.getByLabelText('Логин или email'), 'runner_ivan')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Слишком много попыток. Попробуйте немного позже.',
    )
    expect(screen.queryByText(/rate-limit-secret-detail/)).not.toBeInTheDocument()
    const logs = warn.mock.calls.flat().join(' ')
    expect(logs).toContain('auth.login_failed')
    expect(logs).not.toContain('rate-limit-secret-detail')
    expect(logs).not.toContain('runner_ivan')
    expect(logs).not.toContain('Secret123')
  })

  it('блокирует поля и кнопку во время отправки', async () => {
    const user = userEvent.setup()
    let resolveLogin: () => void = () => undefined
    const login = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveLogin = resolve
        }),
    )
    renderLogin(login)

    await user.type(screen.getByLabelText('Логин или email'), 'runner_ivan')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    await waitFor(() =>
      expect(screen.getByLabelText('Логин или email')).toBeDisabled(),
    )
    expect(screen.getByLabelText('Пароль')).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Входим…' })).toBeDisabled()
    expect(
      screen.getByRole('button', { name: 'Входим…' }).closest('form'),
    ).toHaveAttribute('aria-busy', 'true')

    act(() => resolveLogin())
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Войти' })).toBeEnabled(),
    )
    expect(
      screen.getByRole('button', { name: 'Войти' }).closest('form'),
    ).toHaveAttribute('aria-busy', 'false')
  })

  it('переключает видимость пароля и логирует только факт', async () => {
    const user = userEvent.setup()
    const info = vi.spyOn(console, 'info').mockImplementation(() => undefined)
    renderLogin()

    const password = screen.getByLabelText('Пароль')
    await user.type(password, 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Показать пароль' }))

    expect(screen.getByLabelText('Пароль')).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: 'Скрыть пароль' })).toBeVisible()
    const logs = info.mock.calls.flat().join(' ')
    expect(logs).toContain('form.password_visibility_toggled')
    expect(logs).not.toContain('Secret123')
  })

  it('логирует открытие и submit без значений полей', async () => {
    const user = userEvent.setup()
    const info = vi.spyOn(console, 'info').mockImplementation(() => undefined)
    renderLogin()

    expect(info.mock.calls.flat().join(' ')).toContain('auth.login_opened')
    await user.type(screen.getByLabelText('Логин или email'), 'runner_ivan')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Войти' }))

    await waitFor(() =>
      expect(info.mock.calls.flat().join(' ')).toContain('auth.login_submitted'),
    )
    const logs = info.mock.calls.flat().join(' ')
    expect(logs).not.toContain('runner_ivan')
    expect(logs).not.toContain('Secret123')
  })

  it('фокусирует логин, проходит по полям Tab и отправляет форму с клавиатуры по Enter', async () => {
    const user = userEvent.setup()
    const { login } = renderLogin()

    expect(screen.getByLabelText('Логин или email')).toHaveFocus()
    await user.keyboard('runner_ivan')
    await user.tab()
    expect(screen.getByLabelText('Пароль')).toHaveFocus()
    await user.keyboard('Secret123{Enter}')

    await waitFor(() =>
      expect(login).toHaveBeenCalledWith({
        login: 'runner_ivan',
        password: 'Secret123',
      }),
    )
  })
})
