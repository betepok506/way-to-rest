import type { FormEvent } from 'react'
import { FormField } from '../../shared/components/FormField'
import { SelectField } from '../../shared/components/SelectField'
import {
  ACCESS_TYPE_LABELS,
  type AccessType,
  type EventFiltersErrors,
  type EventFiltersValues,
  type SportType,
} from './types'

const ACCESS_TYPES = Object.entries(ACCESS_TYPE_LABELS) as Array<
  [AccessType, string]
>

interface EventMapFiltersProps {
  values: EventFiltersValues
  errors: EventFiltersErrors
  formError: string | null
  sportTypes: SportType[]
  sportTypesLoading: boolean
  sportTypesError: string | null
  submitting: boolean
  onChange: (field: keyof EventFiltersValues, value: string) => void
  onBlur: (field: keyof EventFiltersValues) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  onReset: () => void
}

export function EventMapFilters({
  values,
  errors,
  formError,
  sportTypes,
  sportTypesLoading,
  sportTypesError,
  submitting,
  onChange,
  onBlur,
  onSubmit,
  onReset,
}: EventMapFiltersProps) {
  const sportOptions = [
    { value: '', label: 'Все виды спорта' },
    ...sportTypes.map((sportType) => ({
      value: sportType.id,
      label: sportType.name,
    })),
  ]
  const accessOptions = [
    { value: '', label: 'Любая доступность' },
    ...ACCESS_TYPES.map(([value, label]) => ({ value, label })),
  ]

  return (
    <form
      className="map-filters"
      onSubmit={onSubmit}
      noValidate
      aria-busy={submitting}
    >
      {formError ? (
        <div className="form-error" role="alert">
          {formError}
        </div>
      ) : null}
      <div className="map-filter-field map-filter-search">
        <FormField
          name="q"
          label="Поиск по названию"
          type="search"
          value={values.q}
          onChange={(value) => onChange('q', value)}
          onBlur={() => onBlur('q')}
          error={errors.q}
          placeholder="Например, пробежка"
          autoComplete="off"
          inputMode="search"
          required={false}
          disabled={submitting}
          maxLength={100}
        />
      </div>
      <div className="map-filter-field map-filter-sport">
        <SelectField
          name="sportTypeId"
          label="Вид спорта"
          value={values.sportTypeId}
          onChange={(value) => onChange('sportTypeId', value)}
          onBlur={() => onBlur('sportTypeId')}
          options={sportOptions}
          hint={
            sportTypesLoading
              ? 'Загружаем виды спорта…'
              : sportTypesError ?? undefined
          }
          error={errors.sportTypeId}
          disabled={submitting}
        />
      </div>
      <div className="map-filter-field map-filter-access">
        <SelectField
          name="accessType"
          label="Тип доступности"
          value={values.accessType}
          onChange={(value) => onChange('accessType', value)}
          onBlur={() => onBlur('accessType')}
          options={accessOptions}
          error={errors.accessType}
          disabled={submitting}
        />
      </div>
      <div className="map-filter-field map-filter-date">
        <FormField
          name="timeFrom"
          label="С даты"
          type="date"
          value={values.timeFrom}
          onChange={(value) => onChange('timeFrom', value)}
          onBlur={() => onBlur('timeFrom')}
          error={errors.timeFrom}
          required={false}
          disabled={submitting}
        />
      </div>
      <div className="map-filter-field map-filter-date">
        <FormField
          name="timeTo"
          label="По дату"
          type="date"
          value={values.timeTo}
          onChange={(value) => onChange('timeTo', value)}
          onBlur={() => onBlur('timeTo')}
          error={errors.timeTo}
          required={false}
          disabled={submitting}
        />
      </div>
      <div className="map-filter-actions">
        <button className="map-filter-submit" type="submit" disabled={submitting}>
          {submitting ? 'Применяем…' : 'Применить'}
        </button>
        <button
          className="map-filter-reset"
          type="button"
          onClick={onReset}
          disabled={submitting}
        >
          Сбросить
        </button>
      </div>
    </form>
  )
}
