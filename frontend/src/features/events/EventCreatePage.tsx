import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/auth-context'
import { FormField } from '../../shared/components/FormField'
import { SelectField } from '../../shared/components/SelectField'
import { TextareaField } from '../../shared/components/TextareaField'
import { useForm } from '../../shared/forms/useForm'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import { DateTimeField } from './DateTimeField'
import { EventLocationPicker } from './EventLocationPicker'
import { mapEventCreateError } from './eventCreateErrors'
import {
  EVENT_CREATE_LIMITS,
  buildCreateEventInput,
  coordinatesFromFields,
  createEventFormValues,
  defaultTimeZone,
  formatCoordinate,
  parseCoordinates,
  validateEventCreate,
  type Coordinates,
  type EventCreateField,
  type EventCreateFormValues,
} from './eventCreateForm'
import { buildEventMapFocus } from './eventMapFocus'
import {
  createEvent,
  isAbortError,
  listSportTypes,
  reverseGeocode,
} from './eventsApi'
import {
  ACCESS_TYPE_LABELS,
  type SportType,
} from './types'
import './event-create.css'

const ACCESS_TYPE_OPTIONS = Object.entries(ACCESS_TYPE_LABELS).map(
  ([value, label]) => ({ value, label }),
)

const ADDRESS_LOOKUP_DELAY_MS = 600

type AddressLookupState = 'idle' | 'loading' | 'error'

export function EventCreatePage() {
  const { profile } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [initialValues] = useState<EventCreateFormValues>(() =>
    createEventFormValues(
      defaultTimeZone(profile?.time_zone ?? null),
      parseCoordinates(searchParams.get('lat'), searchParams.get('lng')),
    ),
  )
  const [sportTypes, setSportTypes] = useState<SportType[]>([])
  const [sportTypesLoading, setSportTypesLoading] = useState(true)
  const [sportTypesError, setSportTypesError] = useState<string | null>(null)
  const [sportTypesReloadKey, setSportTypesReloadKey] = useState(0)
  const [extraOpen, setExtraOpen] = useState(false)
  const [addressLookup, setAddressLookup] = useState<AddressLookupState>(() =>
    coordinatesFromFields(initialValues.latitude, initialValues.longitude)
      ? 'loading'
      : 'idle',
  )
  const [addressLookupKey, setAddressLookupKey] = useState(0)
  const addressRevisionRef = useRef(0)

  const {
    values,
    setValues,
    setErrors,
    errors,
    formError,
    setFormError,
    submitting,
    updateField,
    validateField,
    clearErrors,
    handleSubmit,
  } = useForm<EventCreateFormValues, EventCreateField>({
    initialValues,
    validate: validateEventCreate,
    onSubmit: async (current) => {
      const input = buildCreateEventInput(current)
      if (!input) {
        setFormError('Проверьте правильность заполнения полей.')
        return
      }
      const created = await createEvent(input)
      clientLogger.info('event.create_completed')
      navigate('/map', {
        replace: true,
        state: { eventFocus: buildEventMapFocus(created) },
      })
    },
    mapError: mapEventCreateError,
    events: {
      submitted: 'event.create_submitted',
      validationFailed: 'event.create_validation_failed',
      fieldInvalid: 'event.create_field_invalid',
      failed: 'event.create_failed',
    },
  })

  const extraHasErrors = Boolean(
    errors.equipment || errors.restrictions || errors.maxParticipants,
  )

  useEffect(() => {
    clientLogger.info('event.create_opened', {
      has_coordinates: coordinatesFromFields(
        initialValues.latitude,
        initialValues.longitude,
      )
        ? true
        : false,
    })
  }, [initialValues.latitude, initialValues.longitude])

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false
    listSportTypes(controller.signal)
      .then((items) => {
        if (!cancelled) {
          setSportTypes(items)
        }
      })
      .catch((error: unknown) => {
        if (cancelled || isAbortError(error)) {
          return
        }
        logClientError('event.create_sport_types_failed', error)
        setSportTypesError('Не удалось загрузить виды спорта.')
      })
      .finally(() => {
        if (!cancelled) {
          setSportTypesLoading(false)
        }
      })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [sportTypesReloadKey])

  useEffect(() => {
    const coordinates = coordinatesFromFields(
      values.latitude,
      values.longitude,
    )
    if (!coordinates) {
      return
    }
    const controller = new AbortController()
    const revision = addressRevisionRef.current
    const timer = window.setTimeout(() => {
      if (addressRevisionRef.current !== revision) {
        setAddressLookup('idle')
        return
      }
      clientLogger.info('event.create_address_lookup_started')
      reverseGeocode(
        coordinates.latitude,
        coordinates.longitude,
        controller.signal,
      )
        .then((response) => {
          if (controller.signal.aborted) {
            return
          }
          if (addressRevisionRef.current !== revision) {
            setAddressLookup('idle')
            return
          }
          setValues((current) => ({
            ...current,
            address: response.address,
          }))
          setErrors((current) => {
            if (!('address' in current)) {
              return current
            }
            const next = { ...current }
            delete next.address
            return next
          })
          setAddressLookup('idle')
          clientLogger.info('event.create_address_lookup_completed')
        })
        .catch((error: unknown) => {
          if (
            controller.signal.aborted ||
            isAbortError(error) ||
            addressRevisionRef.current !== revision
          ) {
            return
          }
          logClientError('event.create_address_lookup_failed', error)
          setAddressLookup('error')
        })
    }, ADDRESS_LOOKUP_DELAY_MS)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [
    values.latitude,
    values.longitude,
    addressLookupKey,
    setErrors,
    setValues,
  ])

  const sportTypeOptions = useMemo(
    () => [
      {
        value: '',
        label: sportTypesLoading
          ? 'Загружаем виды спорта…'
          : 'Выберите вид спорта',
      },
      ...sportTypes.map((item) => ({ value: item.id, label: item.name })),
    ],
    [sportTypes, sportTypesLoading],
  )

  const handleLocationSelect = (coordinates: Coordinates) => {
    setValues((current) => ({
      ...current,
      latitude: formatCoordinate(coordinates.latitude),
      longitude: formatCoordinate(coordinates.longitude),
    }))
    clearErrors(['latitude', 'longitude'])
    setAddressLookup('loading')
    clientLogger.info('event.create_location_selected')
  }

  const handleAddressChange = (value: string) => {
    addressRevisionRef.current += 1
    updateField('address', value)
    if (addressLookup !== 'idle') {
      setAddressLookup('idle')
    }
  }

  const handleRetryAddress = () => {
    setAddressLookup('loading')
    setAddressLookupKey((key) => key + 1)
    clientLogger.info('event.create_address_lookup_retried')
  }

  const handleCancel = () => {
    clientLogger.info('event.create_cancelled')
  }

  const handleRetrySportTypes = () => {
    setSportTypesLoading(true)
    setSportTypesError(null)
    setSportTypesReloadKey((key) => key + 1)
  }

  const handleMaxParticipantsChange = (value: string) => {
    if (value === '') {
      updateField('maxParticipants', '')
      return
    }
    const digits = value.replace(/\D/g, '')
    if (!digits) {
      return
    }
    updateField('maxParticipants', digits.replace(/^0+/, '') || '1')
  }

  const hasCoordinates =
    coordinatesFromFields(values.latitude, values.longitude) !== null
  const locationError = errors.latitude ?? errors.longitude
  const headingName = values.name.trim()

  return (
    <div className="event-create-page">
      <div>
        <Link to="/map" className="event-create-back" onClick={handleCancel}>
          ← Назад к карте
        </Link>
      </div>

      <div className="event-create-heading">
        <p className="eyebrow">События</p>
        <h1>{headingName || 'Новое событие'}</h1>
      </div>

      <form
        className="event-create-card"
        onSubmit={handleSubmit}
        noValidate
        aria-busy={submitting}
      >
        {formError ? (
          <div className="form-error" role="alert">
            {formError}
          </div>
        ) : null}

        <div className="event-create-layout">
        <section
          className="event-create-section event-create-section--main"
          aria-labelledby="event-create-main-title"
        >
          <div className="event-create-section__heading">
            <h2 id="event-create-main-title">Основное</h2>
          </div>
          <div className="event-create-grid">
            <div className="event-create-full">
              <FormField
                name="name"
                label="Название"
                value={values.name}
                onChange={(value) => updateField('name', value)}
                onBlur={() => validateField(['name'])}
                error={errors.name}
                placeholder="Например, утренняя пробежка в парке"
                disabled={submitting}
                maxLength={EVENT_CREATE_LIMITS.name}
              />
            </div>
            <SelectField
              name="sportTypeId"
              label="Вид спорта"
              value={values.sportTypeId}
              onChange={(value) => updateField('sportTypeId', value)}
              onBlur={() => validateField(['sportTypeId'])}
              options={sportTypeOptions}
              error={errors.sportTypeId}
              disabled={
                submitting ||
                sportTypesLoading ||
                sportTypesError !== null
              }
            />
            <SelectField
              name="accessType"
              label="Тип доступности"
              value={values.accessType}
              onChange={(value) => updateField('accessType', value)}
              onBlur={() => validateField(['accessType'])}
              options={ACCESS_TYPE_OPTIONS}
              error={errors.accessType}
              disabled={submitting}
            />
            {sportTypesError ? (
              <div className="form-error event-create-full" role="alert">
                <p>{sportTypesError}</p>
                <button
                  type="button"
                  className="event-create-retry"
                  onClick={handleRetrySportTypes}
                  disabled={sportTypesLoading}
                >
                  Повторить
                </button>
              </div>
            ) : null}
            <div className="event-create-full">
              <TextareaField
                name="description"
                label="Описание"
                value={values.description}
                onChange={(value) => updateField('description', value)}
                onBlur={() => validateField(['description'])}
                error={errors.description}
                placeholder="Расскажите о программе, уровне нагрузки и условиях участия."
                rows={5}
                disabled={submitting}
                maxLength={EVENT_CREATE_LIMITS.description}
              />
            </div>
          </div>
        </section>

        <section
          className="event-create-section event-create-section--time"
          aria-label="Период проведения"
        >
          <div className="event-create-grid">
            <DateTimeField
              legend="Начало"
              dateName="startsDate"
              dateValue={values.startsDate}
              dateError={errors.startsDate}
              onDateChange={(value) =>
                updateField('startsDate', value, ['startsTime', 'endsTime'])
              }
              onDateBlur={() =>
                validateField([
                  'startsDate',
                  'startsTime',
                  'endsDate',
                  'endsTime',
                ])
              }
              timeName="startsTime"
              timeValue={values.startsTime}
              timeError={errors.startsTime}
              onTimeChange={(value) =>
                updateField('startsTime', value, ['startsDate', 'endsTime'])
              }
              onTimeBlur={() =>
                validateField([
                  'startsDate',
                  'startsTime',
                  'endsDate',
                  'endsTime',
                ])
              }
              disabled={submitting}
            />
            <DateTimeField
              legend="Окончание"
              dateName="endsDate"
              dateValue={values.endsDate}
              dateError={errors.endsDate}
              onDateChange={(value) =>
                updateField('endsDate', value, ['endsTime'])
              }
              onDateBlur={() =>
                validateField([
                  'startsDate',
                  'startsTime',
                  'endsDate',
                  'endsTime',
                ])
              }
              timeName="endsTime"
              timeValue={values.endsTime}
              timeError={errors.endsTime}
              onTimeChange={(value) =>
                updateField('endsTime', value, ['endsDate'])
              }
              onTimeBlur={() =>
                validateField([
                  'startsDate',
                  'startsTime',
                  'endsDate',
                  'endsTime',
                ])
              }
              disabled={submitting}
            />
          </div>
        </section>

          <aside
            className="event-create-map-panel"
            aria-label="Карта выбора точки"
          >
            <EventLocationPicker
              latitude={values.latitude}
              longitude={values.longitude}
              disabled={submitting}
              describedBy={
                locationError
                  ? 'event-location-hint event-location-error'
                  : 'event-location-hint'
              }
              onSelect={handleLocationSelect}
            />
            <p id="event-location-hint" className="event-create-map-hint">
              Двойной клик по карте — выбрать точку.
            </p>
            {locationError ? (
              <p
                id="event-location-error"
                className="field-error event-create-location-error"
                role="alert"
              >
                {locationError}
              </p>
            ) : null}
          </aside>

        <section
          className="event-create-section event-create-section--place"
          aria-label="Место проведения"
        >
          <div className="event-create-grid">
            <div className="event-create-full">
              <FormField
                name="address"
                label="Адрес"
                value={values.address}
                onChange={handleAddressChange}
                onBlur={() => validateField(['address'])}
                error={errors.address}
                placeholder="Город, улица, дом"
                autoComplete="street-address"
                disabled={submitting}
                maxLength={EVENT_CREATE_LIMITS.address}
              />
              {hasCoordinates && addressLookup !== 'idle' ? (
                <div
                  className={`event-create-geocode event-create-geocode--${addressLookup}`}
                  role={addressLookup === 'error' ? 'alert' : 'status'}
                  aria-live={
                    addressLookup === 'error' ? undefined : 'polite'
                  }
                >
                  {addressLookup === 'loading' ? (
                    <span>Определяем адрес…</span>
                  ) : null}
                  {addressLookup === 'error' ? (
                    <>
                      <span>
                        Не удалось определить адрес. Заполните его вручную.
                      </span>
                      <button
                        type="button"
                        className="event-create-geocode__retry"
                        onClick={handleRetryAddress}
                      >
                        Повторить
                      </button>
                    </>
                  ) : null}
                </div>
              ) : null}
            </div>
            <div className="event-create-full">
              <FormField
                name="placeName"
                label="Название места (необязательно)"
                value={values.placeName}
                onChange={(value) => updateField('placeName', value)}
                onBlur={() => validateField(['placeName'])}
                error={errors.placeName}
                placeholder="Например, городской стадион"
                disabled={submitting}
                required={false}
                maxLength={EVENT_CREATE_LIMITS.placeName}
              />
            </div>
          </div>
        </section>

            <details
              className="event-create-section event-create-section--extra event-create-extra"
              open={extraOpen || extraHasErrors}
              onToggle={(event) => setExtraOpen(event.currentTarget.open)}
            >
          <summary className="event-create-extra__summary">
            <div className="event-create-section__heading">
              <h2 id="event-create-extra-title">Дополнительно</h2>
              <p>Эти поля можно не заполнять.</p>
            </div>
            <span className="event-create-extra__chevron" aria-hidden="true">
              ▾
            </span>
          </summary>
          <div className="event-create-grid event-create-extra__body">
            <div className="event-create-full">
              <TextareaField
                name="equipment"
                label="Инвентарь (необязательно)"
                value={values.equipment}
                onChange={(value) => updateField('equipment', value)}
                onBlur={() => validateField(['equipment'])}
                error={errors.equipment}
                placeholder="Например, беговая обувь и вода"
                rows={3}
                disabled={submitting}
                required={false}
                maxLength={EVENT_CREATE_LIMITS.equipment}
              />
            </div>
            <div className="event-create-full">
              <TextareaField
                name="restrictions"
                label="Ограничения (необязательно)"
                value={values.restrictions}
                onChange={(value) => updateField('restrictions', value)}
                onBlur={() => validateField(['restrictions'])}
                error={errors.restrictions}
                placeholder="Например, участники старше 18 лет"
                rows={3}
                disabled={submitting}
                required={false}
                maxLength={EVENT_CREATE_LIMITS.restrictions}
              />
            </div>
            <div className="event-create-participants">
              <FormField
                name="maxParticipants"
                label="Максимум участников (необязательно)"
                type="number"
                inputMode="numeric"
                min="1"
                max={EVENT_CREATE_LIMITS.maxParticipants}
                step="1"
                value={values.maxParticipants}
                onChange={handleMaxParticipantsChange}
                onBlur={() => validateField(['maxParticipants'])}
                error={errors.maxParticipants}
                placeholder="Например, 20"
                disabled={submitting}
                required={false}
              />
            </div>
          </div>
        </details>
        </div>

        <div className="event-create-actions">
          <Link
            to="/map"
            className="event-create-cancel"
            onClick={handleCancel}
          >
            Отмена
          </Link>
          <button
            className="event-create-submit"
            type="submit"
            disabled={submitting}
          >
            {submitting ? 'Создаём…' : 'Создать событие'}
          </button>
        </div>
      </form>
    </div>
  )
}
