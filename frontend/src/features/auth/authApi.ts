import { apiRequest } from '../../shared/api/client'
import type { TokenPair } from '../../shared/auth/tokenStorage'
import type {
  CurrentUserResponse,
  LoginInput,
  MessageResponse,
  RegisterInput,
  UpdateProfileInput,
  User,
  UserProfile,
} from './types'

export const authApi = {
  register(input: RegisterInput): Promise<User> {
    return apiRequest<User>('/api/v2/auth/register', {
      method: 'POST',
      body: input,
      auth: false,
    })
  },

  login(input: LoginInput): Promise<TokenPair> {
    return apiRequest<TokenPair>('/api/v2/auth/login', {
      method: 'POST',
      body: input,
      auth: false,
    })
  },

  me(): Promise<CurrentUserResponse> {
    return apiRequest<CurrentUserResponse>('/api/v2/user/me')
  },

  logout(): Promise<MessageResponse> {
    return apiRequest<MessageResponse>('/api/v2/auth/logout', {
      method: 'POST',
    })
  },

  updateProfile(input: UpdateProfileInput): Promise<UserProfile> {
    return apiRequest<UserProfile>('/api/v2/user/profile', {
      method: 'PATCH',
      body: input,
    })
  },
}
