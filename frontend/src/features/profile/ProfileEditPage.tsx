import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/auth-context'
import { FormField } from '../../shared/components/FormField'
import { SelectField } from '../../shared/components/SelectField'
import { useForm } from '../../shared/forms/useForm'
import { clientLogger } from '../../shared/logging/clientLogger'
import { mapProfileError } from './profileErrors'
import { getRankingMeta, isAbortError } from '../rankings/rankingsApi'
import {
  applyRegionSelection,
  applyRepublicSelection,
  buildProfileUpdate,
  hasProfileChanges,
  profileToFormValues,
  reconcileCountryGeography,
} from './profileForm'
import {
  getCityOptions,
  getSubjectOptions,
  isRussianCountry,
  parseSubjectValue,
  subjectValue,
} from './geography'
import { getTimeZoneOptions } from './timeZones'
import type { ProfileField, ProfileFormValues } from './types'
import { validateProfile } from './validation'
import './profile.css'

export function ProfileEditPage() {
  const { profile, updateProfile } = useAuth()
  const navigate = useNavigate()
  const [geographyNotice, setGeographyNotice] = useState<string | null>(null)
  const [categoryOptions, setCategoryOptions] = useState(
    () => {
      const current = profile?.category
      return current
        ? [{ value: current.code, label: current.name }]
        : []
    },
  )
  const [categoriesLoading, setCategoriesLoading] = useState(true)
  const [categoriesUnavailable, setCategoriesUnavailable] = useState(false)
  const [committedCountry, setCommittedCountry] = useState(
    () => profile?.country ?? '',
  )
  const {
    values,
    setValues,
    errors,
    formError,
    submitting,
    updateField,
    validateField,
    clearErrors,
    handleSubmit,
  } = useForm<ProfileFormValues, ProfileField>({
    initialValues: profileToFormValues(profile),
    validate: validateProfile,
    onSubmit: async (current) => {
      await updateProfile(buildProfileUpdate(current, profile))
      navigate('/profile', { replace: true, state: { saved: true } })
    },
    mapError: mapProfileError,
    beforeSubmit: (current) => {
      const reconciled = reconcileCountryGeography(current, committedCountry)
      setCommittedCountry(current.country)
      if (reconciled.changed) {
        setValues(reconciled.values)
        clearErrors(['country', 'region', 'republic', 'city'])
        setGeographyNotice(reconciled.message)
        return false
      }
      if (!hasProfileChanges(buildProfileUpdate(current, profile))) {
        clientLogger.info('profile.edit_skipped_no_changes')
        return false
      }
      return true
    },
    events: {
      submitted: 'profile.edit_submitted',
      validationFailed: 'profile.edit_validation_failed',
      fieldInvalid: 'profile.edit_field_invalid',
      failed: 'profile.update_failed',
    },
  })

  useEffect(() => {
    clientLogger.info('profile.edit_opened')
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    getRankingMeta(controller.signal)
      .then((meta) => {
        if (!active) {
          return
        }
        const options = meta.categories.map((category) => ({
          value: category.code,
          label: category.name,
        }))
        const current = profile?.category
        if (current && !options.some((option) => option.value === current.code)) {
          options.push({ value: current.code, label: current.name })
        }
        setCategoryOptions(options)
        setCategoriesUnavailable(false)
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError) || !active) {
          return
        }
        setCategoriesUnavailable(true)
      })
      .finally(() => {
        if (active) {
          setCategoriesLoading(false)
        }
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [profile?.category])

  const timeZoneOptions = useMemo(
    () => getTimeZoneOptions(profile?.time_zone ?? null),
    [profile?.time_zone],
  )
  const russianLists = isRussianCountry(values.country)
  const subjectOptions = useMemo(
    () => getSubjectOptions(values.region, values.republic),
    [values.region, values.republic],
  )
  const cityOptions = useMemo(
    () => getCityOptions(values.region, values.republic, values.city),
    [values.region, values.republic, values.city],
  )
  const cityLocked = !values.region && !values.republic && !values.city
  const selectedSubject = subjectValue(values.region, values.republic)
  const updateInput = buildProfileUpdate(values, profile)
  const changed = hasProfileChanges(updateInput)

  if (!profile) {
    return null
  }

  const handleSubjectChange = (value: string) => {
    clientLogger.info('profile.geography_subject_changed')
    const selection = parseSubjectValue(value)
    const next = !selection
      ? { ...values, region: '', republic: '', city: '' }
      : selection.kind === 'republic'
        ? applyRepublicSelection(values, selection.value)
        : applyRegionSelection(values, selection.value)
    setValues(next)
    clearErrors(['country', 'region', 'republic', 'city'])
    setGeographyNotice(
      values.city && !next.city
        ? 'Город очищен: он не относится к выбранному региону.'
        : null,
    )
  }

  const handleManualRegionChange = (value: string) => {
    setValues((current) => ({ ...current, region: value, republic: '' }))
    clearErrors(['country', 'region', 'republic', 'city'])
    setGeographyNotice(null)
  }

  const handleCountryChange = (value: string) => {
    setGeographyNotice(null)
    updateField('country', value)
  }

  const handleCountryBlur = () => {
    if (values.country !== committedCountry) {
      clientLogger.info('profile.geography_country_changed')
    }
    validateField(['country'])
    const reconciled = reconcileCountryGeography(values, committedCountry)
    setCommittedCountry(values.country)
    if (!reconciled.changed) {
      return
    }
    setValues(reconciled.values)
    clearErrors(['country', 'region', 'republic', 'city'])
    setGeographyNotice(reconciled.message)
  }

  const handleCityChange = (value: string) => {
    if (russianLists) {
      clientLogger.info('profile.geography_city_changed')
    }
    updateField('city', value)
    setGeographyNotice(null)
  }

  const handleManualRegionBlur = () => {
    clientLogger.info('profile.geography_region_changed')
    validateField(['region', 'republic'])
  }

  const handleCityBlur = () => {
    if (!russianLists) {
      clientLogger.info('profile.geography_city_changed')
    }
    validateField(['city'])
  }

  const handleTimeZoneChange = (value: string) => {
    clientLogger.info('profile.time_zone_changed')
    updateField('timeZone', value)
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
        {geographyNotice ? (
          <div className="form-notice" role="status">
            {geographyNotice}
          </div>
        ) : null}
        {categoriesUnavailable ? (
          <div className="form-notice" role="status">
            Не удалось загрузить список категорий. Текущая категория
            сохранена, изменить её сейчас нельзя.
          </div>
        ) : null}

        <div className="profile-form-grid">
          <FormField
            name="lastName"
            label="Фамилия"
            value={values.lastName}
            onChange={(value) => updateField('lastName', value)}
            onBlur={() => validateField(['lastName'])}
            error={errors.lastName}
            placeholder="Например, Иванов"
            autoComplete="family-name"
            disabled={submitting}
            required={false}
            maxLength={100}
          />
          <FormField
            name="firstName"
            label="Имя"
            value={values.firstName}
            onChange={(value) => updateField('firstName', value)}
            onBlur={() => validateField(['firstName'])}
            error={errors.firstName}
            placeholder="Например, Иван"
            autoComplete="given-name"
            disabled={submitting}
            required={false}
            maxLength={100}
          />
          <FormField
            name="middleName"
            label="Отчество"
            value={values.middleName}
            onChange={(value) => updateField('middleName', value)}
            onBlur={() => validateField(['middleName'])}
            error={errors.middleName}
            placeholder="Например, Иванович"
            autoComplete="additional-name"
            disabled={submitting}
            required={false}
            maxLength={100}
          />
          <FormField
            name="country"
            label="Страна"
            value={values.country}
            onChange={handleCountryChange}
            onBlur={handleCountryBlur}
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
                value={selectedSubject}
                onChange={handleSubjectChange}
                onBlur={() => validateField(['region', 'republic'])}
                options={subjectOptions}
                error={errors.region || errors.republic}
                hint="Область, край, республика или город федерального значения."
                disabled={submitting}
                missing={!values.region && !values.republic}
              />
              <SelectField
                name="city"
                label="Город"
                value={values.city}
                onChange={handleCityChange}
                onBlur={handleCityBlur}
                options={cityOptions}
                error={errors.city}
                hint={
                  cityLocked
                    ? 'Сначала выберите регион.'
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
                value={values.region || values.republic}
                onChange={handleManualRegionChange}
                error={errors.region || errors.republic}
                placeholder="Например, Московская область или Татарстан"
                autoComplete="address-level1"
                onBlur={handleManualRegionBlur}
                disabled={submitting}
                required={false}
                missing={!values.region.trim() && !values.republic.trim()}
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
                onBlur={handleCityBlur}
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
              onBlur={() => validateField(['timeZone'])}
              options={timeZoneOptions}
              error={errors.timeZone}
              hint="Помогает показывать время событий в вашем часовом поясе."
              disabled={submitting}
              missing={!values.timeZone}
            />
          </div>
          <div className="profile-form-full">
            <SelectField
              name="category"
              label="Категория участника"
              value={values.category}
              onChange={(value) => updateField('category', value)}
              onBlur={() => validateField(['category'])}
              options={categoryOptions}
              error={errors.category}
              hint="Влияет на коэффициент в рейтинге. Статусы МС и КМС можно выбрать здесь."
              disabled={
                submitting || categoriesLoading || categoriesUnavailable
              }
              missing={!values.category}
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
