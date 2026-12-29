import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { FormField } from './FormField'

describe('FormField', () => {
  it('связывает label с input и передаёт onChange/onBlur', () => {
    const onChange = vi.fn()
    const onBlur = vi.fn()
    render(
      <FormField
        name="name"
        label="Название"
        value="Утренняя пробежка"
        onChange={onChange}
        onBlur={onBlur}
        maxLength={150}
      />,
    )

    const input = screen.getByLabelText('Название')
    expect(input).toHaveValue('Утренняя пробежка')
    expect(input).toHaveAttribute('maxlength', '150')

    fireEvent.change(input, { target: { value: 'Вечерняя пробежка' } })
    fireEvent.blur(input)

    expect(onChange).toHaveBeenCalledWith('Вечерняя пробежка')
    expect(onBlur).toHaveBeenCalledTimes(1)
  })

  it('связывает подсказку с input без aria-invalid и текста ошибки', () => {
    render(
      <FormField
        name="email"
        label="Email"
        value=""
        onChange={vi.fn()}
        hint="Укажите email."
      />,
    )

    const input = screen.getByLabelText('Email')
    expect(input).not.toHaveAttribute('aria-invalid')
    expect(input).toHaveAccessibleDescription('Укажите email.')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('показывает ошибку и связывает её с input через aria-describedby', () => {
    render(
      <FormField
        name="name"
        label="Название"
        value=""
        onChange={vi.fn()}
        hint="Укажите название."
        error="Укажите название события."
      />,
    )

    const input = screen.getByLabelText('Название')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription(
      'Укажите название. Укажите название события.',
    )
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Укажите название события.',
    )
  })
})
