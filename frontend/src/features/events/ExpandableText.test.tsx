import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { ExpandableText } from './ExpandableText'

let scrollHeight = 120
let clientHeight = 40

const scrollHeightDescriptor = Object.getOwnPropertyDescriptor(
  Element.prototype,
  'scrollHeight',
)
const clientHeightDescriptor = Object.getOwnPropertyDescriptor(
  Element.prototype,
  'clientHeight',
)

beforeAll(() => {
  Object.defineProperty(Element.prototype, 'scrollHeight', {
    configurable: true,
    get: () => scrollHeight,
  })
  Object.defineProperty(Element.prototype, 'clientHeight', {
    configurable: true,
    get: () => clientHeight,
  })
})

afterAll(() => {
  if (scrollHeightDescriptor) {
    Object.defineProperty(
      Element.prototype,
      'scrollHeight',
      scrollHeightDescriptor,
    )
  }
  if (clientHeightDescriptor) {
    Object.defineProperty(
      Element.prototype,
      'clientHeight',
      clientHeightDescriptor,
    )
  }
})

beforeEach(() => {
  scrollHeight = 120
  clientHeight = 40
})

describe('ExpandableText', () => {
  it('сворачивает и разворачивает текст', async () => {
    const user = userEvent.setup()
    render(
      <ExpandableText
        as="h2"
        id="event-title"
        text="Очень длинное название события"
        lines={2}
        label="название"
      />,
    )

    const content = screen.getByRole('heading', {
      level: 2,
      name: 'Очень длинное название события',
    })
    const toggle = screen.getByRole('button', {
      name: 'Показать полностью: название',
    })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(toggle).toHaveAttribute('aria-controls', 'event-title')
    expect(content).toHaveClass('expandable-text__content--clamped')

    await user.click(toggle)

    expect(
      screen.getByRole('button', { name: 'Свернуть название' }),
    ).toHaveAttribute('aria-expanded', 'true')
    expect(content).not.toHaveClass('expandable-text__content--clamped')

    await user.click(
      screen.getByRole('button', { name: 'Свернуть название' }),
    )
    expect(
      screen.getByRole('button', {
        name: 'Показать полностью: название',
      }),
    ).toHaveAttribute('aria-expanded', 'false')
  })

  it('не показывает кнопку, если текст помещается', () => {
    scrollHeight = 40
    render(
      <ExpandableText
        text="Короткий текст"
        lines={2}
        label="описание"
      />,
    )

    expect(
      screen.queryByRole('button', {
        name: 'Показать полностью: описание',
      }),
    ).not.toBeInTheDocument()
    expect(screen.getByText('Короткий текст')).toBeVisible()
  })
})
