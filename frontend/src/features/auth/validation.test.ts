import { describe, expect, it } from 'vitest'
import { validateLogin, validateRegister } from './validation'

describe('validateLogin', () => {
  it('принимает корректные данные', () => {
    expect(
      validateLogin({ login: 'runner', password: 'secret' }),
    ).toEqual({})
  })

  it('требует логин не короче трёх символов', () => {
    expect(validateLogin({ login: 'ab', password: 'secret' }).login).toBeDefined()
  })

  it('показывает понятное сообщение для слишком длинного пароля', () => {
    const errors = validateLogin({
      login: 'runner',
      password: 'я'.repeat(37),
    })
    expect(errors.password).toContain('длинн')
  })
})

describe('validateRegister', () => {
  const validValues = {
    username: 'runner_1',
    email: 'runner@example.com',
    password: 'password123',
    confirmPassword: 'password123',
  }

  it('принимает корректные данные', () => {
    expect(validateRegister(validValues)).toEqual({})
  })

  it('проверяет формат username', () => {
    const errors = validateRegister({ ...validValues, username: 'Иван' })
    expect(errors.username).toBeDefined()
  })

  it('проверяет email', () => {
    const errors = validateRegister({ ...validValues, email: 'not-an-email' })
    expect(errors.email).toBeDefined()
  })

  it('требует совпадения паролей', () => {
    const errors = validateRegister({
      ...validValues,
      confirmPassword: 'different',
    })
    expect(errors.confirmPassword).toContain('совпадают')
  })

  it('проверяет минимальную длину и слишком длинный пароль', () => {
    const shortError = validateRegister({
      ...validValues,
      password: 'short',
      confirmPassword: 'short',
    })
    expect(shortError.password).toContain('8')

    const longPassword = 'я'.repeat(37)
    const byteError = validateRegister({
      ...validValues,
      password: longPassword,
      confirmPassword: longPassword,
    })
    expect(byteError.password).toContain('длинн')
    expect(byteError.password).not.toContain('72')
  })
})
