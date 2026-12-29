import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { AuthContext } from './auth-context'
import { RegisterForm } from './RegisterForm'
import { makeAuthValue } from '../../test/authFixtures'

function renderRegister(register = vi.fn().mockResolvedValue(undefined)) {
  const value = makeAuthValue({ register })
  render(
    <AuthContext.Provider value={value}>
      <RegisterForm />
    </AuthContext.Provider>,
  )
  return { register, value }
}

describe('RegisterForm', () => {
  it('задаёт ограничения для username, email и паролей', () => {
    renderRegister()

    expect(screen.getByLabelText('Имя пользователя')).toHaveAttribute('maxlength', '150')
    expect(screen.getByLabelText('Email')).toHaveAttribute('maxlength', '254')
    expect(screen.getByLabelText('Email')).toHaveAttribute('inputmode', 'email')
    expect(screen.getByLabelText('Пароль')).toHaveAttribute('maxlength', '72')
    expect(screen.getByLabelText('Повторите пароль')).toHaveAttribute('maxlength', '72')
  })

  it('блокирует пустую отправку и показывает ошибки полей', async () => {
    const user = userEvent.setup()
    const { register } = renderRegister()

    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))

    expect(screen.getByText('Придумайте имя пользователя.')).toBeVisible()
    expect(screen.getByText('Укажите email.')).toBeVisible()
    expect(screen.getByText('Придумайте пароль.')).toBeVisible()
    expect(screen.getByText('Повторите пароль.')).toBeVisible()
    expect(screen.getByLabelText('Имя пользователя')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
    expect(register).not.toHaveBeenCalled()
  })

  it('проверяет пароли и снимает ошибку подтверждения при правке пароля', async () => {
    const user = userEvent.setup()
    renderRegister()

    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.type(screen.getByLabelText('Повторите пароль'), 'Secret124')
    await user.tab()
    expect(await screen.findByText('Пароли не совпадают.')).toBeVisible()

    await user.type(screen.getByLabelText('Пароль'), '4')
    expect(
      screen.queryByText('Пароли не совпадают.'),
    ).not.toBeInTheDocument()
  })

  it('отправляет trimmed username и email, сохраняя пароль без trim', async () => {
    const user = userEvent.setup()
    const { register } = renderRegister()

    await user.type(screen.getByLabelText('Имя пользователя'), '  runner_ivan  ')
    await user.type(screen.getByLabelText('Email'), '  Ivan@Example.com  ')
    await user.type(screen.getByLabelText('Пароль'), '  Secret123  ')
    await user.type(screen.getByLabelText('Повторите пароль'), '  Secret123  ')
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))

    await waitFor(() =>
      expect(register).toHaveBeenCalledWith({
        username: 'runner_ivan',
        email: 'Ivan@Example.com',
        password: '  Secret123  ',
      }),
    )
  })

  it('фокусирует username, проходит Tab по полям и отправляет форму по Enter', async () => {
    const user = userEvent.setup()
    const { register } = renderRegister()

    expect(screen.getByLabelText('Имя пользователя')).toHaveFocus()
    await user.keyboard('runner_ivan')
    await user.tab()
    expect(screen.getByLabelText('Email')).toHaveFocus()
    await user.keyboard('ivan@example.com')
    await user.tab()
    expect(screen.getByLabelText('Пароль')).toHaveFocus()
    await user.keyboard('Secret123')
    await user.tab()
    expect(
      screen.getAllByRole('button', { name: 'Показать пароль' })[0],
    ).toHaveFocus()
    await user.tab()
    expect(screen.getByLabelText('Повторите пароль')).toHaveFocus()
    await user.keyboard('Secret123{Enter}')

    await waitFor(() => expect(register).toHaveBeenCalledTimes(1))
    expect(register).toHaveBeenCalledWith({
      username: 'runner_ivan',
      email: 'ivan@example.com',
      password: 'Secret123',
    })
  })

  it('блокирует поля и кнопку во время отправки', async () => {
    const user = userEvent.setup()
    let resolveRegister: () => void = () => undefined
    const register = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveRegister = resolve
        }),
    )
    renderRegister(register)

    await user.type(screen.getByLabelText('Имя пользователя'), 'runner_ivan')
    await user.type(screen.getByLabelText('Email'), 'ivan@example.com')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.type(screen.getByLabelText('Повторите пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))

    await waitFor(() =>
      expect(screen.getByLabelText('Имя пользователя')).toBeDisabled(),
    )
    expect(screen.getByLabelText('Email')).toBeDisabled()
    expect(screen.getByLabelText('Пароль')).toBeDisabled()
    expect(screen.getByLabelText('Повторите пароль')).toBeDisabled()
    expect(
      screen.getByRole('button', { name: 'Создаём аккаунт…' }),
    ).toBeDisabled()
    expect(
      screen
        .getByRole('button', { name: 'Создаём аккаунт…' })
        .closest('form'),
    ).toHaveAttribute('aria-busy', 'true')

    act(() => resolveRegister())
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: 'Зарегистрироваться' }),
      ).toBeEnabled(),
    )
    expect(
      screen
        .getByRole('button', { name: 'Зарегистрироваться' })
        .closest('form'),
    ).toHaveAttribute('aria-busy', 'false')
  })

  it('показывает ошибку занятого username у поля', async () => {
    const user = userEvent.setup()
    const register = vi.fn().mockRejectedValue(
      new ApiError({
        status: 409,
        code: 'USERNAME_TAKEN',
        message: 'Пользователь с таким именем уже существует',
      }),
    )
    renderRegister(register)

    await user.type(screen.getByLabelText('Имя пользователя'), 'runner_ivan')
    await user.type(screen.getByLabelText('Email'), 'ivan@example.com')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.type(screen.getByLabelText('Повторите пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))

    expect(await screen.findByText('Это имя пользователя уже занято.')).toBeVisible()
    expect(screen.getByLabelText('Имя пользователя')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.queryByText(/Пользователь с таким именем/)).not.toBeInTheDocument()
  })

  it('маппит серверную VALIDATION_ERROR на поле', async () => {
    const user = userEvent.setup()
    const register = vi.fn().mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Ошибка валидации данных',
        details: {
          errors: [
            { loc: ['body', 'email'], msg: 'Некорректный email' },
          ],
        },
      }),
    )
    renderRegister(register)

    await user.type(screen.getByLabelText('Имя пользователя'), 'runner_ivan')
    await user.type(screen.getByLabelText('Email'), 'ivan@example.com')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.type(screen.getByLabelText('Повторите пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))

    expect(await screen.findByText('Укажите корректный email.')).toBeVisible()
    expect(screen.queryByText('Некорректный email')).not.toBeInTheDocument()
  })

  it('показывает понятное сообщение при 429 и не раскрывает сырой текст', async () => {
    const user = userEvent.setup()
    const register = vi.fn().mockRejectedValue(
      new ApiError({
        status: 429,
        code: 'RATE_LIMIT_EXCEEDED',
        message: 'rate-limit-secret-detail',
      }),
    )
    renderRegister(register)

    await user.type(screen.getByLabelText('Имя пользователя'), 'runner_ivan')
    await user.type(screen.getByLabelText('Email'), 'ivan@example.com')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.type(screen.getByLabelText('Повторите пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Слишком много попыток. Попробуйте немного позже.',
    )
    expect(screen.queryByText(/rate-limit-secret-detail/)).not.toBeInTheDocument()
  })

  it('логирует открытие и submit без персональных данных', async () => {
    const user = userEvent.setup()
    const info = vi.spyOn(console, 'info').mockImplementation(() => undefined)
    renderRegister()

    expect(info.mock.calls.flat().join(' ')).toContain('auth.register_opened')
    await user.type(screen.getByLabelText('Имя пользователя'), 'runner_ivan')
    await user.type(screen.getByLabelText('Email'), 'ivan@example.com')
    await user.type(screen.getByLabelText('Пароль'), 'Secret123')
    await user.type(screen.getByLabelText('Повторите пароль'), 'Secret123')
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))

    await waitFor(() =>
      expect(info.mock.calls.flat().join(' ')).toContain('auth.register_submitted'),
    )
    const logs = info.mock.calls.flat().join(' ')
    expect(logs).not.toContain('runner_ivan')
    expect(logs).not.toContain('ivan@example.com')
    expect(logs).not.toContain('Secret123')
  })
})
