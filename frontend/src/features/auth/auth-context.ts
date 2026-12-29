import { createContext, useContext } from 'react'
import type {
  LoginInput,
  RegisterInput,
  UpdateProfileInput,
  User,
  UserProfile,
} from './types'

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated'

export interface AuthContextValue {
  status: AuthStatus
  user: User | null
  profile: UserProfile | null
  isAdmin: boolean
  login: (input: LoginInput) => Promise<void>
  register: (input: RegisterInput) => Promise<void>
  updateProfile: (input: UpdateProfileInput) => Promise<void>
  logout: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (context === null) {
    throw new Error('useAuth должен использоваться внутри AuthProvider')
  }
  return context
}
