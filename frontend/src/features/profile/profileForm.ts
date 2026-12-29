import type {
  ProfileFieldName,
  UpdateProfileInput,
  UserProfile,
} from '../auth/types'
import type { ProfileFormValues } from './types'
import {
  findSubjectSelection,
  isCityValidForSubject,
  isRussianCountry,
  RUSSIA_COUNTRY,
} from './geography'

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
  { formField: 'lastName', apiField: 'last_name' },
  { formField: 'firstName', apiField: 'first_name' },
  { formField: 'middleName', apiField: 'middle_name' },
]

const GEOGRAPHY_FORM_FIELDS: readonly (keyof ProfileFormValues)[] = [
  'country',
  'region',
  'republic',
  'city',
]

export function profileToFormValues(profile: UserProfile | null): ProfileFormValues {
  return {
    country: profile?.country ?? '',
    region: profile?.region ?? '',
    republic: profile?.republic ?? '',
    city: profile?.city ?? '',
    timeZone: profile?.time_zone ?? '',
    lastName: profile?.last_name ?? '',
    firstName: profile?.first_name ?? '',
    middleName: profile?.middle_name ?? '',
    category: profile?.category?.code ?? '',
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
  const category = values.category.trim()
  if (category && category !== (profile?.category?.code ?? '')) {
    input.category = category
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
  const city =
    region && isCityValidForSubject(region, '', values.city) ? values.city : ''
  return {
    ...values,
    region,
    republic: region ? '' : values.republic,
    city: region ? city : values.city,
    country: values.country.trim() ? values.country : RUSSIA_COUNTRY,
  }
}

export function applyRepublicSelection(
  values: ProfileFormValues,
  republic: string,
): ProfileFormValues {
  const city =
    republic && isCityValidForSubject('', republic, values.city)
      ? values.city
      : ''
  return {
    ...values,
    republic,
    region: republic ? '' : values.region,
    city: republic ? city : values.city,
    country: values.country.trim() ? values.country : RUSSIA_COUNTRY,
  }
}

export interface CountryGeographyReconciliation {
  values: ProfileFormValues
  changed: boolean
  message: string | null
}

function geographyResult(
  values: ProfileFormValues,
  source: ProfileFormValues,
  message: string | null,
): CountryGeographyReconciliation {
  return {
    values,
    changed: GEOGRAPHY_FORM_FIELDS.some(
      (field) => values[field] !== source[field],
    ),
    message,
  }
}

/**
 * Синхронизирует регион, республику и город при смене классификации страны.
 * Российские справочники применяются только к России; ручной ввод сохраняется
 * для остальных стран. Очистка всегда сопровождается сообщением пользователю.
 */
export function reconcileCountryGeography(
  values: ProfileFormValues,
  previousCountry: string,
): CountryGeographyReconciliation {
  const wasRussian = isRussianCountry(previousCountry)
  const isRussian = isRussianCountry(values.country)
  if (wasRussian === isRussian) {
    return { values, changed: false, message: null }
  }

  if (!isRussian) {
    if (!values.region && !values.republic && !values.city) {
      return { values, changed: false, message: null }
    }
    return geographyResult(
      { ...values, region: '', republic: '', city: '' },
      values,
      'Регион и город очищены: они не относятся к выбранной стране.',
    )
  }

  const subject = findSubjectSelection(values.region, values.republic)
  if (subject === null) {
    if (!values.region && !values.republic && !values.city) {
      return { values, changed: false, message: null }
    }
    return geographyResult(
      { ...values, region: '', republic: '', city: '' },
      values,
      'Регион и город очищены: выберите субъект России из списка.',
    )
  }

  const region = subject.kind === 'region' ? subject.value : ''
  const republic = subject.kind === 'republic' ? subject.value : ''
  const city =
    values.city && isCityValidForSubject(region, republic, values.city)
      ? values.city
      : ''
  const message =
    city !== values.city
      ? 'Город очищен: он не относится к выбранному региону.'
      : region !== values.region || republic !== values.republic
        ? 'Регион приведён к справочнику России.'
        : null
  return geographyResult(
    { ...values, region, republic, city },
    values,
    message,
  )
}
