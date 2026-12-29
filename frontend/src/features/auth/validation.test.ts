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

  it('проверяет границы длины логина', () => {
    expect(
      validateLogin({ login: 'abc', password: 'secret' }),
    ).toEqual({})
    expect(
      validateLogin({ login: 'a'.repeat(254), password: 'secret' }),
    ).toEqual({})
    expect(
      validateLogin({ login: 'a'.repeat(255), password: 'secret' }).login,
    ).toBeDefined()
  })

  it('показывает понятное сообщение для слишком длинного пароля', () => {
    const errors = validateLogin({
      login: 'runner',
      password: 'я'.repeat(37),
    })
    expect(errors.password).toContain('длинн')
  })

  it('учитывает лимит bcrypt в байтах, а не только в символах', () => {
    expect(
      validateLogin({ login: 'runner', password: 'я'.repeat(36) }),
    ).toEqual({})
    expect(
      validateLogin({ login: 'runner', password: 'я'.repeat(37) }).password,
    ).toContain('длинн')
    expect(
      validateLogin({ login: 'runner', password: 'a'.repeat(73) }).password,
    ).toContain('длинн')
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

  it('проверяет границы username и управляющие символы', () => {
    expect(
      validateRegister({ ...validValues, username: 'abc' }),
    ).toEqual({})
    expect(
      validateRegister({ ...validValues, username: 'a'.repeat(150) }),
    ).toEqual({})
    expect(
      validateRegister({ ...validValues, username: 'a'.repeat(151) }).username,
    ).toBeDefined()
    expect(
      validateRegister({ ...validValues, username: 'abc\u0000' }).username,
    ).toBeDefined()
  })

  it('проверяет email', () => {
    const errors = validateRegister({ ...validValues, email: 'not-an-email' })
    expect(errors.email).toBeDefined()
  })

  it('проверяет границу длины email', () => {
    expect(
      validateRegister({
        ...validValues,
        email: `${'a'.repeat(242)}@example.com`,
      }),
    ).toEqual({})
    expect(
      validateRegister({
        ...validValues,
        email: `${'a'.repeat(243)}@example.com`,
      }).email,
    ).toBeDefined()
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

  it('проверяет границы пароля в символах и байтах', () => {
    expect(
      validateRegister({
        ...validValues,
        password: 'a'.repeat(8),
        confirmPassword: 'a'.repeat(8),
      }),
    ).toEqual({})
    expect(
      validateRegister({
        ...validValues,
        password: 'a'.repeat(73),
        confirmPassword: 'a'.repeat(73),
      }).password,
    ).toContain('длинн')
    expect(
      validateRegister({
        ...validValues,
        password: 'я'.repeat(36),
        confirmPassword: 'я'.repeat(36),
      }),
    ).toEqual({})
  })
})
