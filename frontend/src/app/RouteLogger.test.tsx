import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { RouteLogger } from './RouteLogger'
import { clientLogger } from '../shared/logging/clientLogger'

describe('RouteLogger', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it.each([
    ['/users/runner_ivan', '/users/:username'],
    ['/workouts/123', '/workouts/:workoutId'],
    ['/workouts/import', '/workouts/import'],
    ['/ratings', '/ratings'],
    ['/secret/123', 'unknown'],
  ])('логирует безопасный путь для %s', (path, expected) => {
    const info = vi.spyOn(clientLogger, 'info')
    render(
      <MemoryRouter initialEntries={[path]}>
        <RouteLogger />
      </MemoryRouter>,
    )

    expect(info).toHaveBeenCalledWith('navigation.route_viewed', {
      path: expected,
    })
  })
})
