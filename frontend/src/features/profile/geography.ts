import type { SelectOption } from '../../shared/components/SelectField'
import {
  CITIES,
  REGIONS,
  type GeographyRegionData,
} from './geography-data'
import { republicLabel } from './regionFormat'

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

function subjectOptionValue(region: GeographyRegionData): string {
  return isRepublic(region)
    ? `republic:${region.name}`
    : `region:${region.fullname}`
}

export interface SubjectSelection {
  kind: 'region' | 'republic'
  value: string
}

export function parseSubjectValue(value: string): SubjectSelection | null {
  if (value.startsWith('republic:')) {
    return { kind: 'republic', value: value.slice('republic:'.length) }
  }
  if (value.startsWith('region:')) {
    return { kind: 'region', value: value.slice('region:'.length) }
  }
  return null
}

export function subjectValue(region: string, republic: string): string {
  if (region) {
    return `region:${region}`
  }
  if (republic) {
    return `republic:${republic}`
  }
  return ''
}

export function getSubjectOptions(
  currentRegion: string,
  currentRepublic: string,
): SelectOption[] {
  const options = REGIONS.map((region) => ({
    value: subjectOptionValue(region),
    label: region.fullname,
  })).sort((left, right) => left.label.localeCompare(right.label, 'ru'))
  let result = includeCurrent(options, subjectValue(currentRegion, ''))
  if (currentRepublic) {
    result = includeCurrent(
      result.map((option) =>
        option.value === `republic:${currentRepublic}`
          ? { ...option, label: republicLabel(currentRepublic) }
          : option,
      ),
      subjectValue('', currentRepublic),
    )
  }
  return withEmptyOption(result)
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
