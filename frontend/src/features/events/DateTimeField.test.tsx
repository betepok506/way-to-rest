import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { DateTimeField } from './DateTimeField'

function renderDateTimeField(
  props: Partial<Parameters<typeof DateTimeField>[0]> = {},
) {
  const onTimeChange = vi.fn()
  render(
    <DateTimeField
      legend="Начало"
      dateName="startsDate"
      dateValue=""
      onDateChange={() => undefined}
      onDateBlur={() => undefined}
      timeName="startsTime"
      timeValue="10:30"
      onTimeChange={onTimeChange}
      onTimeBlur={() => undefined}
      {...props}
    />,
  )
  return { onTimeChange }
}

describe('DateTimeField', () => {
  it('открывает панель времени и обновляет значение при выборе', async () => {
    const user = userEvent.setup()
    const { onTimeChange } = renderDateTimeField()

    const trigger = screen.getByRole('button', {
      name: 'Выбор часов и минут: Начало',
    })
    expect(trigger).toHaveAttribute('aria-expanded', 'false')

    await user.click(trigger)
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    const picker = screen.getByRole('dialog', {
      name: 'Выбор времени: Начало',
    })
    const hours = within(picker).getByRole('group', { name: 'Часы' })
    const minutes = within(picker).getByRole('group', { name: 'Минуты' })
    expect(
      within(hours).getByRole('button', { name: '10' }),
    ).toHaveAttribute('aria-pressed', 'true')
    expect(
      within(minutes).getByRole('button', { name: '30' }),
    ).toHaveAttribute('aria-pressed', 'true')

    await user.click(within(hours).getByRole('button', { name: '11' }))
    await user.click(within(minutes).getByRole('button', { name: '45' }))
    expect(onTimeChange).toHaveBeenLastCalledWith('11:45')
    expect(
      within(picker).getByText('11:45'),
    ).toBeVisible()

    await user.click(
      within(picker).getByRole('button', { name: 'Готово' }),
    )
    expect(onTimeChange).toHaveBeenLastCalledWith('11:45')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('закрывает панель по Escape и возвращает фокус на кнопку', async () => {
    const user = userEvent.setup()
    renderDateTimeField()

    const trigger = screen.getByRole('button', {
      name: 'Выбор часов и минут: Начало',
    })
    await user.click(trigger)
    await user.keyboard('{Escape}')

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })

  it('закрывает панель по клику вне поля', async () => {
    const user = userEvent.setup()
    renderDateTimeField()

    await user.click(
      screen.getByRole('button', {
        name: 'Выбор часов и минут: Начало',
      }),
    )
    expect(screen.getByRole('dialog')).toBeVisible()

    await user.click(document.body)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('не открывает панель для заблокированного поля', async () => {
    const user = userEvent.setup()
    renderDateTimeField({ disabled: true })

    const trigger = screen.getByRole('button', {
      name: 'Выбор часов и минут: Начало',
    })
    expect(trigger).toBeDisabled()
    await user.click(trigger)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
