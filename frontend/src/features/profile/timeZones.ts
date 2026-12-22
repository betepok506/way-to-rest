import type { SelectOption } from '../../shared/components/SelectField'

interface IntlWithSupportedValues {
  supportedValuesOf?: (key: 'timeZone') => string[]
}

export function getTimeZoneOptions(current: string | null): SelectOption[] {
  const intl = Intl as typeof Intl & IntlWithSupportedValues
  const supported =
    typeof intl.supportedValuesOf === 'function'
      ? intl.supportedValuesOf('timeZone')
      : []
  const zones = new Set<string>(['UTC', ...supported])
  if (current) {
    zones.add(current)
  }

  return [
    { value: '', label: 'Не указан' },
    ...[...zones]
      .sort((left, right) => left.localeCompare(right))
      .map((zone) => ({ value: zone, label: zone })),
  ]
}
