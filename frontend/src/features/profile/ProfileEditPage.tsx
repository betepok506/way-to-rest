import { useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/auth-context'
import { FormField } from '../../shared/components/FormField'
import { SelectField } from '../../shared/components/SelectField'
import { clientLogger } from '../../shared/logging/clientLogger'
import { mapProfileError } from './profileErrors'
import {
  buildProfileUpdate,
  hasProfileChanges,
  profileToFormValues,
} from './profileForm'
import {
  getCityOptions,
  getRegionOptions,
  getRepublicOptions,
  isRussianCountry,
  RUSSIA_COUNTRY,
} from './geography'
import { getTimeZoneOptions } from './timeZones'
import type {
  ProfileErrors,
  ProfileField,
  ProfileFormValues,
} from './types'
import { validateProfile } from './validation'
import './profile.css'

export function ProfileEditPage() {
  const { profile, updateProfile } = useAuth()
  const navigate = useNavigate()
  const [values, setValues] = useState<ProfileFormValues>(() =>
    profileToFormValues(profile),
  )
  const [errors, setErrors] = useState<ProfileErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const timeZoneOptions = useMemo(
    () => getTimeZoneOptions(profile?.time_zone ?? null),
    [profile?.time_zone],
  )
  const russianLists = isRussianCountry(values.country)
  const regionOptions = useMemo(
    () => getRegionOptions(values.region),
    [values.region],
  )
  const republicOptions = useMemo(
    () => getRepublicOptions(values.republic),
    [values.republic],
  )
  const cityOptions = useMemo(
    () => getCityOptions(values.region, values.republic, values.city),
    [values.region, values.republic, values.city],
  )
  const cityLocked = !values.region && !values.republic && !values.city
  const updateInput = buildProfileUpdate(values, profile)
  const changed = hasProfileChanges(updateInput)

  if (!profile) {
    return null
  }

  const updateField = (field: ProfileField, value: string) => {
    setValues((current) => ({ ...current, [field]: value }))
    setErrors((current) => {
      if (!current[field]) {
        return current
      }
      const next = { ...current }
      delete next[field]
      return next
    })
    setFormError(null)
  }

  const clearErrors = (fields: ProfileField[]) => {
    setErrors((current) => {
      const next = { ...current }
      let changed = false
      for (const field of fields) {
        if (next[field]) {
          delete next[field]
          changed = true
        }
      }
      return changed ? next : current
    })
    setFormError(null)
  }

  const handleRegionChange = (value: string) => {
    clientLogger.info('profile.geography_region_changed')
    setValues((current) => ({
      ...current,
      region: value,
      republic: value ? '' : current.republic,
      city: value ? '' : current.city,
      country: value ? RUSSIA_COUNTRY : current.country,
    }))
    clearErrors(['country', 'region', 'republic', 'city'])
  }

  const handleRepublicChange = (value: string) => {
    clientLogger.info('profile.geography_republic_changed')
    setValues((current) => ({
      ...current,
      republic: value,
      region: value ? '' : current.region,
      city: value ? '' : current.city,
      country: value ? RUSSIA_COUNTRY : current.country,
    }))
    clearErrors(['country', 'region', 'republic', 'city'])
  }

  const handleCityChange = (value: string) => {
    clientLogger.info('profile.geography_city_changed')
    updateField('city', value)
  }

  const handleTimeZoneChange = (value: string) => {
    clientLogger.info('profile.time_zone_changed')
    updateField('timeZone', value)
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    clientLogger.info('profile.edit_submitted')
    const nextErrors = validateProfile(values)
    setErrors(nextErrors)
    setFormError(null)
    if (Object.keys(nextErrors).length > 0) {
      clientLogger.warn('profile.edit_validation_failed', {
        fields: Object.keys(nextErrors).join(','),
      })
      return
    }
    if (!hasProfileChanges(updateInput)) {
      clientLogger.info('profile.edit_skipped_no_changes')
      return
    }

    setSubmitting(true)
    try {
      await updateProfile(updateInput)
      navigate('/profile', { replace: true, state: { saved: true } })
    } catch (error) {
      const mapped = mapProfileError(error)
      setErrors(mapped.fieldErrors)
      setFormError(mapped.message ?? null)
    } finally {
      setSubmitting(false)
    }
  }

  const validateField = (field: ProfileField) => {
    const next = validateProfile(values)
    if (next[field]) {
      clientLogger.warn('profile.edit_field_invalid', { field })
    }
    setErrors((current) => {
      const updated = { ...current }
      if (next[field]) {
        updated[field] = next[field]
      } else {
        delete updated[field]
      }
      return updated
    })
  }

  return (
    <div className="profile-page">
      <div className="profile-page-top">
        <Link to="/profile" className="back-link">
          ← Назад к профилю
        </Link>
      </div>

      <div className="profile-page-heading">
        <p className="eyebrow">Профиль</p>
        <h1>Редактирование профиля</h1>
        <p>
          Заполните информацию о себе. Все поля необязательны — укажите то, что
          хотите видеть в своём профиле.
        </p>
      </div>

      <form
        className="profile-edit-card"
        onSubmit={handleSubmit}
        noValidate
        aria-busy={submitting}
      >
        {formError ? (
          <div className="form-error" role="alert">
            {formError}
          </div>
        ) : null}

        <div className="profile-form-grid">
          <FormField
            name="country"
            label="Страна"
            value={values.country}
            onChange={(value) => updateField('country', value)}
            onBlur={() => validateField('country')}
            error={errors.country}
            placeholder="Например, Россия"
            autoComplete="country-name"
            disabled={submitting}
            required={false}
            missing={!values.country.trim()}
            maxLength={100}
            hint={
              russianLists
                ? 'Для России регион и город выбираются из списка.'
                : 'Для выбранной страны укажите регион и город вручную.'
            }
          />
          {russianLists ? (
            <>
              <SelectField
                name="region"
                label="Регион"
                value={values.region}
                onChange={handleRegionChange}
                options={regionOptions}
                error={errors.region}
                disabled={submitting}
                missing={!values.region}
              />
              <SelectField
                name="republic"
                label="Республика"
                value={values.republic}
                onChange={handleRepublicChange}
                options={republicOptions}
                error={errors.republic}
                hint="Если регион является республикой."
                disabled={submitting}
                missing={!values.republic}
              />
              <SelectField
                name="city"
                label="Город"
                value={values.city}
                onChange={handleCityChange}
                options={cityOptions}
                error={errors.city}
                hint={
                  cityLocked
                    ? 'Сначала выберите регион или республику.'
                    : undefined
                }
                disabled={submitting || cityLocked}
                missing={!values.city}
              />
            </>
          ) : (
            <>
              <FormField
                name="region"
                label="Регион"
                value={values.region}
                onChange={(value) => updateField('region', value)}
                error={errors.region}
                placeholder="Например, Московская область"
                autoComplete="address-level1"
                onBlur={() => validateField('region')}
                disabled={submitting}
                required={false}
                missing={!values.region.trim()}
                maxLength={100}
              />
              <FormField
                name="republic"
                label="Республика"
                value={values.republic}
                onChange={(value) => updateField('republic', value)}
                error={errors.republic}
                placeholder="Например, Татарстан"
                onBlur={() => validateField('republic')}
                disabled={submitting}
                required={false}
                missing={!values.republic.trim()}
                maxLength={100}
              />
              <FormField
                name="city"
                label="Город"
                value={values.city}
                onChange={(value) => updateField('city', value)}
                error={errors.city}
                placeholder="Например, Москва"
                autoComplete="address-level2"
                onBlur={() => validateField('city')}
                disabled={submitting}
                required={false}
                missing={!values.city.trim()}
                maxLength={100}
              />
            </>
          )}
          <div className="profile-form-full">
            <SelectField
              name="timeZone"
              label="Часовой пояс"
              value={values.timeZone}
              onChange={handleTimeZoneChange}
              options={timeZoneOptions}
              error={errors.timeZone}
              hint="Помогает показывать время событий в вашем часовом поясе."
              disabled={submitting}
              missing={!values.timeZone}
            />
          </div>
        </div>

        <div className="profile-form-actions">
          <Link
            to="/profile"
            className="profile-cancel-button"
            onClick={() => clientLogger.info('profile.edit_cancelled')}
          >
            Отмена
          </Link>
          <button
            className="profile-save-button"
            type="submit"
            disabled={submitting || !changed}
          >
            {submitting ? 'Сохраняем…' : 'Сохранить изменения'}
          </button>
        </div>
      </form>
    </div>
  )
}
