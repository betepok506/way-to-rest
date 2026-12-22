import type {
  ProfileFieldName,
  UpdateProfileInput,
  UserProfile,
} from '../auth/types'
import type { ProfileFormValues } from './types'
import { RUSSIA_COUNTRY } from './geography'

interface ProfileFieldLink {
  formField: keyof ProfileFormValues
  apiField: ProfileFieldName
}

const PROFILE_FIELDS: readonly ProfileFieldLink[] = [
  { formField: 'country', apiField: 'country' },
  { formField: 'region', apiField: 'region' },
  { formField: 'republic', apiField: 'republic' },
  { formField: 'city', apiField: 'city' },
  { formField: 'timeZone', apiField: 'time_zone' },
]

export function profileToFormValues(profile: UserProfile | null): ProfileFormValues {
  return {
    country: profile?.country ?? '',
    region: profile?.region ?? '',
    republic: profile?.republic ?? '',
    city: profile?.city ?? '',
    timeZone: profile?.time_zone ?? '',
  }
}

export function buildProfileUpdate(
  values: ProfileFormValues,
  profile: UserProfile | null,
): UpdateProfileInput {
  const input: UpdateProfileInput = {}
  const clearFields: ProfileFieldName[] = []

  for (const { formField, apiField } of PROFILE_FIELDS) {
    const nextValue = values[formField].trim()
    const currentValue = profile?.[apiField] ?? ''
    if (nextValue === currentValue) {
      continue
    }
    if (nextValue) {
      input[apiField] = nextValue
    } else {
      clearFields.push(apiField)
    }
  }

  if (clearFields.length > 0) {
    input.clear_fields = clearFields
  }
  return input
}

export function hasProfileChanges(input: UpdateProfileInput): boolean {
  return Object.keys(input).length > 0
}

export function applyRegionSelection(
  values: ProfileFormValues,
  region: string,
): ProfileFormValues {
  return {
    ...values,
    region,
    republic: region ? '' : values.republic,
    city: region ? '' : values.city,
    country: region ? RUSSIA_COUNTRY : values.country,
  }
}

export function applyRepublicSelection(
  values: ProfileFormValues,
  republic: string,
): ProfileFormValues {
  return {
    ...values,
    republic,
    region: republic ? '' : values.region,
    city: republic ? '' : values.city,
    country: republic ? RUSSIA_COUNTRY : values.country,
  }
}
