import { act, renderHook } from '@testing-library/react'
import type { FormEvent } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useForm } from './useForm'

interface TestValues {
  name: string
}

const events = {
  submitted: 'test.submitted',
  validationFailed: 'test.validation_failed',
  fieldInvalid: 'test.field_invalid',
  failed: 'test.failed',
}

function makeSubmitEvent(): FormEvent<HTMLFormElement> {
  return {
    preventDefault: vi.fn(),
  } as unknown as FormEvent<HTMLFormElement>
}

function renderTestForm(onSubmit: (values: TestValues) => Promise<void>) {
  return renderHook(() =>
    useForm<TestValues, 'name'>({
      initialValues: { name: 'Утренняя пробежка' },
      validate: () => ({}),
      onSubmit,
      mapError: () => ({ fieldErrors: {} }),
      events,
    }),
  )
}

describe('useForm', () => {
  beforeEach(() => {
    vi.spyOn(console, 'info').mockImplementation(() => undefined)
    vi.spyOn(console, 'warn').mockImplementation(() => undefined)
  })

  it('не запускает onSubmit повторно до завершения предыдущей отправки', async () => {
    let resolveSubmit: () => void = () => undefined
    const onSubmit = vi.fn(
      async (_values: TestValues): Promise<void> => undefined,
    )
    onSubmit.mockImplementationOnce(
      () =>
        new Promise<void>((resolve) => {
          resolveSubmit = resolve
        }),
    )
    const { result } = renderTestForm(onSubmit)

    await act(async () => {
      void result.current.handleSubmit(makeSubmitEvent())
      void result.current.handleSubmit(makeSubmitEvent())
    })

    expect(onSubmit).toHaveBeenCalledTimes(1)
    expect(result.current.submitting).toBe(true)

    await act(async () => {
      resolveSubmit()
      await Promise.resolve()
    })

    expect(result.current.submitting).toBe(false)

    await act(async () => {
      await result.current.handleSubmit(makeSubmitEvent())
    })
    expect(onSubmit).toHaveBeenCalledTimes(2)
  })

  it('разблокирует отправку после ошибки', async () => {
    const onSubmit = vi
      .fn(async (_values: TestValues): Promise<void> => undefined)
      .mockRejectedValueOnce(new Error('boom'))
    const { result } = renderTestForm(onSubmit)

    await act(async () => {
      await result.current.handleSubmit(makeSubmitEvent())
    })
    expect(result.current.submitting).toBe(false)

    await act(async () => {
      await result.current.handleSubmit(makeSubmitEvent())
    })
    expect(onSubmit).toHaveBeenCalledTimes(2)
  })
})
