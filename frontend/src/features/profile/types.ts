export interface ProfileFormValues {
  country: string
  region: string
  republic: string
  city: string
  timeZone: string
}

export type ProfileField = keyof ProfileFormValues
export type ProfileErrors = Partial<Record<ProfileField, string>>
