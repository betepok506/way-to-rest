export interface LoginInput {
  login: string
  password: string
}

export interface RegisterInput {
  username: string
  email: string
  password: string
}

export interface LoginFormValues extends LoginInput {}

export interface RegisterFormValues extends RegisterInput {
  confirmPassword: string
}

export type LoginField = keyof LoginFormValues
export type RegisterField = keyof RegisterFormValues
export type LoginErrors = Partial<Record<LoginField, string>>
export type RegisterErrors = Partial<Record<RegisterField, string>>

export interface User {
  id: string
  username: string
  email: string
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface UserCategory {
  code: string
  name: string
}

export interface UserProfile {
  user_id: string
  country: string | null
  region: string | null
  republic: string | null
  city: string | null
  time_zone: string | null
  first_name: string | null
  last_name: string | null
  middle_name: string | null
  category: UserCategory | null
  updated_at: string
}

export interface CurrentUserResponse {
  user: User
  profile: UserProfile
  is_admin: boolean
}

export interface MessageResponse {
  message: string
  revoked_tokens?: number | null
}

export type ProfileFieldName =
  | 'country'
  | 'region'
  | 'republic'
  | 'city'
  | 'time_zone'
  | 'first_name'
  | 'last_name'
  | 'middle_name'

export interface UpdateProfileInput {
  country?: string
  region?: string
  republic?: string
  city?: string
  time_zone?: string
  first_name?: string
  last_name?: string
  middle_name?: string
  category?: string
  clear_fields?: ProfileFieldName[]
}
