import type { AuthContextValue } from '../features/auth/auth-context'
import type { User, UserProfile } from '../features/auth/types'

export function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: '00000000-0000-0000-0000-000000000001',
    username: 'runner_ivan',
    email: 'ivan@example.com',
    is_active: true,
    created_at: '2026-12-22T00:00:00Z',
    updated_at: '2026-12-22T00:00:00Z',
    ...overrides,
  }
}

export function makeProfile(
  overrides: Partial<UserProfile> = {},
): UserProfile {
  return {
    user_id: '00000000-0000-0000-0000-000000000001',
    country: 'Россия',
    region: 'Москва',
    republic: null,
    city: 'Москва',
    time_zone: 'Europe/Moscow',
    first_name: null,
    last_name: null,
    middle_name: null,
    category: { code: 'AMATEUR', name: 'Любитель' },
    updated_at: '2026-12-22T00:00:00Z',
    ...overrides,
  }
}

export function makeAuthValue(
  overrides: Partial<AuthContextValue> = {},
): AuthContextValue {
  return {
    status: 'authenticated',
    user: makeUser(),
    profile: makeProfile(),
    isAdmin: false,
    login: async () => undefined,
    register: async () => undefined,
    updateProfile: async () => undefined,
    logout: async () => undefined,
    ...overrides,
  }
}
