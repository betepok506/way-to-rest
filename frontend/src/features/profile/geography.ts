import type { SelectOption } from '../../shared/components/SelectField'
import {
  CITIES,
  REGIONS,
  type GeographyRegionData,
} from './geography-data'

export const RUSSIA_COUNTRY = 'Россия'

function isRepublic(region: GeographyRegionData): boolean {
  return region.republic
}

function withEmptyOption(options: SelectOption[]): SelectOption[] {
  return [{ value: '', label: 'Не указан' }, ...options]
}

function includeCurrent(options: SelectOption[], current: string): SelectOption[] {
  if (!current || options.some((option) => option.value === current)) {
    return options
  }
  return [{ value: current, label: current }, ...options]
}

export function isRussianCountry(country: string): boolean {
  const normalized = country.trim().toLowerCase()
  return (
    normalized === '' ||
    normalized === 'россия' ||
    normalized === 'российская федерация' ||
    normalized === 'рф' ||
    normalized === 'russia'
  )
}

export function getRegionOptions(current: string): SelectOption[] {
  const options = REGIONS
    .filter((region) => !isRepublic(region))
    .map((region) => ({ value: region.fullname, label: region.fullname }))
    .sort((left, right) => left.label.localeCompare(right.label, 'ru'))
  return withEmptyOption(includeCurrent(options, current))
}

export function getRepublicOptions(current: string): SelectOption[] {
  const options = REGIONS
    .filter(isRepublic)
    .map((region) => ({ value: region.name, label: region.fullname }))
    .sort((left, right) => left.label.localeCompare(right.label, 'ru'))
  return withEmptyOption(includeCurrent(options, current))
}

function selectedRegions(
  regionValueName: string,
  republicName: string,
): GeographyRegionData[] {
  const selected: GeographyRegionData[] = []
  if (regionValueName) {
    const region = REGIONS.find(
      (item) => !isRepublic(item) && item.fullname === regionValueName,
    )
    if (region) {
      selected.push(region)
    }
  }
  if (republicName) {
    const republic = REGIONS.find(
      (item) => isRepublic(item) && item.name === republicName,
    )
    if (republic) {
      selected.push(republic)
    }
  }
  return selected
}

export function getCityOptions(
  regionValueName: string,
  republicName: string,
  current: string,
): SelectOption[] {
  const selectedCodes = new Set(
    selectedRegions(regionValueName, republicName).map((region) => region.code),
  )
  const names = new Set(
    CITIES
      .filter((city) => selectedCodes.has(city.regionCode))
      .map((city) => city.name),
  )
  const options = [...names]
    .sort((left, right) => left.localeCompare(right, 'ru'))
    .map((name) => ({ value: name, label: name }))
  return withEmptyOption(includeCurrent(options, current))
}
