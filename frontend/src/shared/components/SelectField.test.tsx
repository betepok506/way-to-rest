import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { SelectField } from './SelectField'

const options = [
  { value: '', label: 'Не указан' },
  { value: 'region:Москва', label: 'Москва' },
]

describe('SelectField', () => {
  it('связывает label, подсказку и ошибку с select', () => {
    render(
      <SelectField
        name="region"
        label="Регион"
        value=""
        onChange={vi.fn()}
        onBlur={vi.fn()}
        options={options}
        hint="Выберите субъект."
        error="Выберите регион из списка."
      />,
    )

    const select = screen.getByLabelText('Регион')
    expect(select).toHaveAttribute('aria-invalid', 'true')
    expect(select).toHaveAccessibleDescription(
      'Выберите субъект. Выберите регион из списка.',
    )
  })

  it('вызывает onChange и onBlur', () => {
    const onChange = vi.fn()
    const onBlur = vi.fn()
    render(
      <SelectField
        name="region"
        label="Регион"
        value=""
        onChange={onChange}
        onBlur={onBlur}
        options={options}
      />,
    )

    const select = screen.getByLabelText('Регион')
    fireEvent.change(select, { target: { value: 'region:Москва' } })
    fireEvent.blur(select)

    expect(onChange).toHaveBeenCalledWith('region:Москва')
    expect(onBlur).toHaveBeenCalledTimes(1)
  })

  it('блокирует select в состоянии disabled', () => {
    render(
      <SelectField
        name="city"
        label="Город"
        value=""
        onChange={vi.fn()}
        options={options}
        disabled
      />,
    )

    expect(screen.getByLabelText('Город')).toBeDisabled()
  })
})
