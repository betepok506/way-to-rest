import { useEffect, useState, type KeyboardEvent } from 'react'
import { FormField } from '../../shared/components/FormField'
import {
  SelectField,
  type SelectOption,
} from '../../shared/components/SelectField'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import { useAuth } from '../auth/auth-context'
import {
  RATING_METRIC_LABELS,
  RATING_SPORT_LABELS,
} from '../rankings/ratingLabels'
import type { RatingSport } from '../rankings/types'
import { WORKOUT_KIND_LABELS, type WorkoutKind } from '../workouts/types'
import {
  createCategory,
  createRatingTitle,
  createSportField,
  deleteCategory,
  deleteRatingTitle,
  deleteSportField,
  getAdminOverview,
  isAbortError,
  listCategories,
  listRatingTitles,
  listSportFields,
  updateCategory,
  updateRatingTitle,
  updateSportField,
} from './adminApi'
import {
  ADMIN_ACCESS_DENIED_MESSAGE,
  adminLoadMessage,
  firstAdminErrorMessage,
  mapAdminError,
} from './adminErrors'
import type {
  AdminOverview,
  ParticipantCategory,
  RatingTitle,
  SportField,
} from './types'
import {
  CATEGORY_COEFFICIENT_ERROR,
  MAX_CATEGORY_CODE_LENGTH,
  MAX_CATEGORY_COEFFICIENT,
  MAX_CATEGORY_NAME_LENGTH,
  MAX_COLOR_LENGTH,
  MAX_MIN_POINTS,
  MAX_SPORT_COEFFICIENT,
  MAX_TITLE_LENGTH,
  SPORT_COEFFICIENT_ERROR,
  formatCoefficient,
  getAvailableMetrics,
  normalizeCategoryCode,
  parseCategoryCoefficient,
  parseMinPoints,
  parseSportCoefficient,
  validateCategoryCode,
  validateCategoryCoefficient,
  validateCategoryName,
  validateColor,
  validateMinPoints,
  validateSportCoefficient,
  validateTitle,
} from './adminValidation'
import './admin.css'

type AdminTab = 'sportFields' | 'categories' | 'titles'
type LoadStatus = 'loading' | 'ready' | 'error'

const ADMIN_TABS: readonly { id: AdminTab; label: string }[] = [
  { id: 'sportFields', label: 'Коэффициенты видов' },
  { id: 'categories', label: 'Категории' },
  { id: 'titles', label: 'Титулы' },
]

const SPORT_OPTIONS: SelectOption[] = Object.entries(
  WORKOUT_KIND_LABELS,
).map(([value, label]) => ({ value, label }))

const RATING_SPORT_OPTIONS: SelectOption[] = Object.entries(
  RATING_SPORT_LABELS,
).map(([value, label]) => ({ value, label }))

function setRowErrorField<Key extends string>(
  current: Record<string, Partial<Record<Key, string>>>,
  id: string,
  patch: Partial<Record<Key, string | null>>,
): Record<string, Partial<Record<Key, string>>> {
  const merged: Partial<Record<Key, string>> = { ...(current[id] ?? {}) }
  for (const key of Object.keys(patch) as Key[]) {
    const value = patch[key]
    if (value) {
      merged[key] = value
    } else {
      delete merged[key]
    }
  }
  if (Object.keys(merged).length === 0) {
    if (!(id in current)) {
      return current
    }
    const next = { ...current }
    delete next[id]
    return next
  }
  return { ...current, [id]: merged }
}

function removeRowError<Key extends string>(
  current: Record<string, Partial<Record<Key, string>>>,
  id: string,
): Record<string, Partial<Record<Key, string>>> {
  if (!(id in current)) {
    return current
  }
  const next = { ...current }
  delete next[id]
  return next
}

function sortRatingTitles(titles: RatingTitle[]): RatingTitle[] {
  return [...titles].sort(
    (left, right) => left.min_points - right.min_points,
  )
}

function LoadError({
  message,
  onRetry,
}: {
  message: string
  onRetry: () => void
}) {
  return (
    <div className="admin-state admin-state--error" role="alert">
      <p>{message}</p>
      <button
        type="button"
        className="admin-button admin-button--ghost"
        onClick={onRetry}
      >
        Повторить загрузку
      </button>
    </div>
  )
}

export function AdminPage() {
  const { isAdmin } = useAuth()
  const [activeTab, setActiveTab] = useState<AdminTab>('sportFields')
  const [fieldSport, setFieldSport] = useState<WorkoutKind>('RUNNING')
  const [titleSport, setTitleSport] = useState<RatingSport>('ALL')
  const [overview, setOverview] = useState<AdminOverview | null>(null)
  const [overviewStatus, setOverviewStatus] =
    useState<LoadStatus>('loading')
  const [overviewError, setOverviewError] = useState<string | null>(null)
  const [overviewReloadKey, setOverviewReloadKey] = useState(0)

  useEffect(() => {
    if (isAdmin) {
      clientLogger.info('admin.page_opened')
    } else {
      clientLogger.info('admin.access_denied')
    }
  }, [isAdmin])

  useEffect(() => {
    if (!isAdmin) {
      return
    }
    const controller = new AbortController()
    let active = true
    getAdminOverview(controller.signal)
      .then((result) => {
        if (!active) {
          return
        }
        setOverview(result)
        setOverviewStatus('ready')
        clientLogger.info('admin.overview_loaded')
      })
      .catch((loadError: unknown) => {
        if (!active || isAbortError(loadError)) {
          return
        }
        setOverviewError(
          adminLoadMessage(
            loadError,
            'Не удалось загрузить сведения. Попробуйте ещё раз.',
          ),
        )
        setOverviewStatus('error')
        logClientError('admin.overview_load_failed', loadError)
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [isAdmin, overviewReloadKey])

  const handleTabKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') {
      return
    }
    event.preventDefault()
    const currentIndex = ADMIN_TABS.findIndex((tab) => tab.id === activeTab)
    const delta = event.key === 'ArrowRight' ? 1 : -1
    const next =
      ADMIN_TABS[
        (currentIndex + delta + ADMIN_TABS.length) % ADMIN_TABS.length
      ]
    setActiveTab(next.id)
    clientLogger.info('admin.section_changed')
    document.getElementById(`admin-tab-${next.id}`)?.focus()
  }

  const selectTab = (tab: AdminTab) => {
    if (tab === activeTab) {
      return
    }
    setActiveTab(tab)
    clientLogger.info('admin.section_changed')
  }

  if (!isAdmin) {
    return (
      <div className="admin-page">
        <div className="admin-panel admin-denied" role="alert">
          {ADMIN_ACCESS_DENIED_MESSAGE}
        </div>
      </div>
    )
  }

  return (
    <div className="admin-page">
      <header className="admin-header">
        <p className="eyebrow">FEAT-015 · Рейтинговая система</p>
        <h1>Администрирование</h1>
        <p className="admin-lead">
          Коэффициенты полей, категории участников и титулы применяются к
          рейтингу сразу после сохранения.
        </p>
      </header>

      <section
        className="admin-panel admin-overview"
        aria-labelledby="admin-overview-heading"
      >
        <h2 id="admin-overview-heading">Общее</h2>
        {overviewStatus === 'loading' ? (
          <p className="admin-state" role="status">
            Загружаем сведения…
          </p>
        ) : null}
        {overviewStatus === 'error' ? (
          <LoadError
            message={
              overviewError ??
              'Не удалось загрузить сведения. Попробуйте ещё раз.'
            }
            onRetry={() => {
              setOverviewStatus('loading')
              setOverviewError(null)
              setOverviewReloadKey((value) => value + 1)
            }}
          />
        ) : null}
        {overviewStatus === 'ready' && overview ? (
          <dl className="admin-overview-grid">
            <div className="admin-stat">
              <dt>Зарегистрированные пользователи</dt>
              <dd>{overview.users_count}</dd>
            </div>
            <div className="admin-stat">
              <dt>Активные пользователи</dt>
              <dd>{overview.active_users_count}</dd>
            </div>
          </dl>
        ) : null}
      </section>

      <div
        className="admin-tabs"
        role="tablist"
        aria-label="Разделы администрирования"
        onKeyDown={handleTabKeyDown}
      >
        {ADMIN_TABS.map((tab) => (
          <button
            key={tab.id}
            id={`admin-tab-${tab.id}`}
            type="button"
            role="tab"
            className="admin-tab"
            aria-selected={activeTab === tab.id}
            aria-controls={`admin-panel-${tab.id}`}
            tabIndex={activeTab === tab.id ? 0 : -1}
            onClick={() => selectTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div
        id={`admin-panel-${activeTab}`}
        className="admin-tab-panel"
        role="tabpanel"
        aria-labelledby={`admin-tab-${activeTab}`}
        tabIndex={0}
      >
        {activeTab === 'sportFields' ? (
          <SportFieldsSection
            sport={fieldSport}
            onSportChange={setFieldSport}
          />
        ) : null}
        {activeTab === 'categories' ? <CategoriesSection /> : null}
        {activeTab === 'titles' ? (
          <TitlesSection sport={titleSport} onSportChange={setTitleSport} />
        ) : null}
      </div>
    </div>
  )
}

interface SportFieldsSectionProps {
  sport: WorkoutKind
  onSportChange: (sport: WorkoutKind) => void
}

type SportFieldErrorKey = 'coefficient' | 'form'

function SportFieldsSection({
  sport,
  onSportChange,
}: SportFieldsSectionProps) {
  const [status, setStatus] = useState<LoadStatus>('loading')
  const [error, setError] = useState<string | null>(null)
  const [fields, setFields] = useState<SportField[]>([])
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [rowErrors, setRowErrors] = useState<
    Record<string, Partial<Record<SportFieldErrorKey, string>>>
  >({})
  const [reloadKey, setReloadKey] = useState(0)
  const [pending, setPending] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [addMetric, setAddMetric] = useState('')
  const [addCoefficient, setAddCoefficient] = useState('')
  const [addErrors, setAddErrors] = useState<{
    metric?: string
    coefficient?: string
  }>({})

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    listSportFields(sport, controller.signal)
      .then((page) => {
        if (!active) {
          return
        }
        const nextDrafts: Record<string, string> = {}
        for (const field of page.items) {
          nextDrafts[field.id] = formatCoefficient(field.coefficient)
        }
        const remaining = getAvailableMetrics(page.items)
        setFields(page.items)
        setDrafts(nextDrafts)
        setRowErrors({})
        setAddErrors({})
        setFormError(null)
        setAddMetric((current) =>
          remaining.some((metric) => metric === current)
            ? current
            : (remaining[0] ?? ''),
        )
        setStatus('ready')
        clientLogger.info('admin.sport_fields_loaded', { sport })
      })
      .catch((loadError: unknown) => {
        if (!active || isAbortError(loadError)) {
          return
        }
        setError(
          adminLoadMessage(
            loadError,
            'Не удалось загрузить поля коэффициентов.',
          ),
        )
        setStatus('error')
        logClientError('admin.sport_fields_load_failed', loadError)
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [sport, reloadKey])

  const availableMetrics = getAvailableMetrics(fields)
  const metricOptions = availableMetrics.map((metric) => ({
    value: metric,
    label: RATING_METRIC_LABELS[metric],
  }))

  const updateRowError = (
    id: string,
    patch: Partial<Record<SportFieldErrorKey, string | null>>,
  ) => {
    setRowErrors((current) => setRowErrorField(current, id, patch))
  }

  const handleSportChange = (value: string) => {
    setStatus('loading')
    setError(null)
    setFormError(null)
    setFields([])
    setDrafts({})
    setRowErrors({})
    setAddMetric('')
    setAddCoefficient('')
    setAddErrors({})
    onSportChange(value as WorkoutKind)
    clientLogger.info('admin.sport_field_sport_changed', { sport: value })
  }

  const handleDraftChange = (id: string, value: string) => {
    setDrafts((current) => ({ ...current, [id]: value }))
    updateRowError(id, { coefficient: null })
  }

  const handleDraftBlur = (field: SportField) => {
    updateRowError(field.id, {
      coefficient: validateSportCoefficient(drafts[field.id] ?? ''),
    })
  }

  const handleSaveField = async (field: SportField) => {
    if (pending) {
      return
    }
    const coefficient = parseSportCoefficient(drafts[field.id] ?? '')
    if (coefficient === null) {
      updateRowError(field.id, { coefficient: SPORT_COEFFICIENT_ERROR })
      clientLogger.warn('admin.sport_field_validation_failed', {
        sport,
        id: field.id,
      })
      return
    }
    setPending(true)
    setFormError(null)
    updateRowError(field.id, { coefficient: null, form: null })
    try {
      const updated = await updateSportField(field.id, { coefficient })
      setFields((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      )
      setDrafts((current) => ({
        ...current,
        [updated.id]: formatCoefficient(updated.coefficient),
      }))
      clientLogger.info('admin.sport_field_updated', {
        sport,
        id: field.id,
      })
    } catch (saveError: unknown) {
      logClientError('admin.sport_field_update_failed', saveError)
      const mapped = mapAdminError(saveError)
      if (mapped.fieldErrors.coefficient) {
        updateRowError(field.id, {
          coefficient: mapped.fieldErrors.coefficient,
        })
      } else {
        updateRowError(field.id, {
          form: firstAdminErrorMessage(
            mapped,
            'Не удалось сохранить коэффициент.',
          ),
        })
      }
    } finally {
      setPending(false)
    }
  }

  const handleDeleteField = async (field: SportField) => {
    if (pending) {
      return
    }
    setPending(true)
    setFormError(null)
    updateRowError(field.id, { form: null })
    try {
      await deleteSportField(field.id)
      setFields((current) =>
        current.filter((item) => item.id !== field.id),
      )
      setDrafts((current) => {
        const next = { ...current }
        delete next[field.id]
        return next
      })
      setRowErrors((current) => removeRowError(current, field.id))
      clientLogger.info('admin.sport_field_deleted', {
        sport,
        id: field.id,
      })
    } catch (deleteError: unknown) {
      logClientError('admin.sport_field_delete_failed', deleteError)
      const mapped = mapAdminError(deleteError)
      updateRowError(field.id, {
        form: firstAdminErrorMessage(
          mapped,
          'Не удалось удалить поле.',
        ),
      })
    } finally {
      setPending(false)
    }
  }

  const clearAddError = (field: 'metric' | 'coefficient') => {
    setAddErrors((current) => {
      if (!current[field]) {
        return current
      }
      const next = { ...current }
      delete next[field]
      return next
    })
  }

  const addMetricMessage = (value: string): string | null => {
    if (!value) {
      return 'Выберите метрику из списка.'
    }
    return availableMetrics.some((metric) => metric === value)
      ? null
      : 'Эта метрика уже добавлена.'
  }

  const handleAddField = async () => {
    if (pending) {
      return
    }
    const metric = availableMetrics.find((item) => item === addMetric)
    const coefficient = parseSportCoefficient(addCoefficient)
    const nextErrors: { metric?: string; coefficient?: string } = {}
    const metricError = addMetricMessage(addMetric)
    if (metricError) {
      nextErrors.metric = metricError
    }
    if (coefficient === null) {
      nextErrors.coefficient = SPORT_COEFFICIENT_ERROR
    }
    setAddErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0 || !metric || coefficient === null) {
      clientLogger.warn('admin.sport_field_validation_failed', { sport })
      return
    }
    setPending(true)
    setFormError(null)
    try {
      const created = await createSportField({
        sport,
        metric,
        coefficient,
      })
      setFields((current) => [...current, created])
      setDrafts((current) => ({
        ...current,
        [created.id]: formatCoefficient(created.coefficient),
      }))
      const remaining = getAvailableMetrics([...fields, created])
      setAddMetric(remaining[0] ?? '')
      setAddCoefficient('')
      setAddErrors({})
      clientLogger.info('admin.sport_field_created', {
        sport,
        id: created.id,
      })
    } catch (createError: unknown) {
      logClientError('admin.sport_field_create_failed', createError)
      const mapped = mapAdminError(createError)
      if (mapped.fieldErrors.metric || mapped.fieldErrors.coefficient) {
        setAddErrors({
          metric: mapped.fieldErrors.metric,
          coefficient: mapped.fieldErrors.coefficient,
        })
        if (mapped.message) {
          setFormError(mapped.message)
        }
      } else {
        setFormError(
          firstAdminErrorMessage(mapped, 'Не удалось добавить поле.'),
        )
      }
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="admin-panel" aria-labelledby="admin-fields-heading">
      <div className="admin-section-header">
        <div>
          <h2 id="admin-fields-heading">Коэффициенты видов</h2>
          <p className="admin-hint">
            Для каждого вида выберите метрики и задайте коэффициент. Метрику
            нельзя изменить: удалите поле и добавьте новое.
          </p>
        </div>
        <div className="admin-section-control">
          <SelectField
            name="sport-fields-sport"
            label="Вид тренировки"
            value={sport}
            onChange={handleSportChange}
            onBlur={() => undefined}
            options={SPORT_OPTIONS}
            disabled={pending}
          />
        </div>
      </div>

      {formError ? (
        <p className="form-error" role="alert">
          {formError}
        </p>
      ) : null}

      {status === 'loading' ? (
        <p className="admin-state" role="status">
          Загружаем поля коэффициентов…
        </p>
      ) : null}

      {status === 'error' ? (
        <LoadError
          message={
            error ?? 'Не удалось загрузить поля коэффициентов.'
          }
          onRetry={() => {
            setStatus('loading')
            setError(null)
            setReloadKey((value) => value + 1)
          }}
        />
      ) : null}

      {status === 'ready' && fields.length === 0 ? (
        <p className="admin-empty">
          Для выбранного вида пока нет полей. Добавьте первое поле ниже.
        </p>
      ) : null}

      {status === 'ready' && fields.length > 0 ? (
        <ul className="admin-list">
          {fields.map((field) => {
            const metricLabel = RATING_METRIC_LABELS[field.metric]
            const rowError = rowErrors[field.id]
            return (
              <li key={field.id}>
                <form
                  className="admin-row admin-field-row"
                  noValidate
                  onSubmit={(event) => {
                    event.preventDefault()
                    void handleSaveField(field)
                  }}
                >
                  <FormField
                    autoComplete="off"
                    name={`sport-field-coefficient-${field.id}`}
                    label={`Коэффициент · ${metricLabel}`}
                    value={drafts[field.id] ?? ''}
                    onChange={(value) =>
                      handleDraftChange(field.id, value)
                    }
                    onBlur={() => handleDraftBlur(field)}
                    error={rowError?.coefficient}
                    type="number"
                    min={0}
                    max={MAX_SPORT_COEFFICIENT}
                    step="0.0001"
                    inputMode="decimal"
                    disabled={pending}
                    required
                  />
                  <div className="admin-row-actions">
                    <button
                      type="submit"
                      className="admin-button"
                      disabled={pending}
                      aria-label={`Сохранить коэффициент: ${metricLabel}`}
                    >
                      Сохранить
                    </button>
                    <button
                      type="button"
                      className="admin-button admin-button--danger"
                      disabled={pending}
                      aria-label={`Удалить поле ${metricLabel}`}
                      onClick={() => void handleDeleteField(field)}
                    >
                      Удалить
                    </button>
                  </div>
                </form>
                {rowError?.form ? (
                  <p className="admin-row-error" role="alert">
                    {rowError.form}
                  </p>
                ) : null}
              </li>
            )
          })}
        </ul>
      ) : null}

      {status === 'ready' ? (
        availableMetrics.length > 0 ? (
          <form
            className="admin-add-form"
            noValidate
            aria-label="Добавить поле коэффициента"
            onSubmit={(event) => {
              event.preventDefault()
              void handleAddField()
            }}
          >
            <h3>Добавить поле</h3>
            <div className="admin-form-grid">
              <SelectField
                name="new-sport-field-metric"
                label="Метрика"
                value={addMetric}
                onChange={(value) => {
                  setAddMetric(value)
                  clearAddError('metric')
                }}
                onBlur={() =>
                  setAddErrors((current) => {
                    const message = addMetricMessage(addMetric)
                    if (message) {
                      return { ...current, metric: message }
                    }
                    const next = { ...current }
                    delete next.metric
                    return next
                  })
                }
                options={metricOptions}
                error={addErrors.metric}
                disabled={pending}
              />
              <FormField
                autoComplete="off"
                name="new-sport-field-coefficient"
                label="Коэффициент нового поля"
                value={addCoefficient}
                onChange={(value) => {
                  setAddCoefficient(value)
                  clearAddError('coefficient')
                }}
                onBlur={() =>
                  setAddErrors((current) => {
                    const message = validateSportCoefficient(
                      addCoefficient,
                    )
                    if (message) {
                      return { ...current, coefficient: message }
                    }
                    const next = { ...current }
                    delete next.coefficient
                    return next
                  })
                }
                error={addErrors.coefficient}
                type="number"
                min={0}
                max={MAX_SPORT_COEFFICIENT}
                step="0.0001"
                inputMode="decimal"
                placeholder="Например, 0.5"
                disabled={pending}
              />
            </div>
            <div className="admin-form-actions">
              <button
                type="submit"
                className="admin-button"
                disabled={pending}
              >
                Добавить поле
              </button>
            </div>
          </form>
        ) : (
          <p className="admin-empty">
            Все метрики уже добавлены для выбранного вида.
          </p>
        )
      ) : null}
    </section>
  )
}

type CategoryErrorKey = 'name' | 'coefficient' | 'form'

function CategoriesSection() {
  const [status, setStatus] = useState<LoadStatus>('loading')
  const [error, setError] = useState<string | null>(null)
  const [categories, setCategories] = useState<ParticipantCategory[]>([])
  const [drafts, setDrafts] = useState<
    Record<string, { name: string; coefficient: string }>
  >({})
  const [rowErrors, setRowErrors] = useState<
    Record<string, Partial<Record<CategoryErrorKey, string>>>
  >({})
  const [reloadKey, setReloadKey] = useState(0)
  const [pending, setPending] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [addCode, setAddCode] = useState('')
  const [addName, setAddName] = useState('')
  const [addCoefficient, setAddCoefficient] = useState('')
  const [addErrors, setAddErrors] = useState<{
    code?: string
    name?: string
    coefficient?: string
  }>({})

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    listCategories(controller.signal)
      .then((page) => {
        if (!active) {
          return
        }
        const nextDrafts: Record<
          string,
          { name: string; coefficient: string }
        > = {}
        for (const category of page.items) {
          nextDrafts[category.id] = {
            name: category.name,
            coefficient: formatCoefficient(category.coefficient),
          }
        }
        setCategories(page.items)
        setDrafts(nextDrafts)
        setRowErrors({})
        setAddErrors({})
        setFormError(null)
        setStatus('ready')
        clientLogger.info('admin.categories_loaded')
      })
      .catch((loadError: unknown) => {
        if (!active || isAbortError(loadError)) {
          return
        }
        setError(
          adminLoadMessage(
            loadError,
            'Не удалось загрузить категории.',
          ),
        )
        setStatus('error')
        logClientError('admin.categories_load_failed', loadError)
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [reloadKey])

  const updateRowError = (
    id: string,
    patch: Partial<Record<CategoryErrorKey, string | null>>,
  ) => {
    setRowErrors((current) => setRowErrorField(current, id, patch))
  }

  const clearAddError = (field: 'code' | 'name' | 'coefficient') => {
    setAddErrors((current) => {
      if (!current[field]) {
        return current
      }
      const next = { ...current }
      delete next[field]
      return next
    })
  }

  const handleDraftChange = (
    id: string,
    field: 'name' | 'coefficient',
    value: string,
  ) => {
    setDrafts((current) => ({
      ...current,
      [id]: { ...current[id], [field]: value },
    }))
    updateRowError(id, { [field]: null })
  }

  const handleSaveCategory = async (category: ParticipantCategory) => {
    if (pending) {
      return
    }
    const draft = drafts[category.id] ?? {
      name: category.name,
      coefficient: formatCoefficient(category.coefficient),
    }
    const nameError = validateCategoryName(draft.name)
    const coefficient = parseCategoryCoefficient(draft.coefficient)
    const coefficientError =
      coefficient === null ? CATEGORY_COEFFICIENT_ERROR : null
    if (nameError || coefficientError || coefficient === null) {
      updateRowError(category.id, {
        name: nameError,
        coefficient: coefficientError,
        form: null,
      })
      clientLogger.warn('admin.category_validation_failed', {
        id: category.id,
      })
      return
    }
    setPending(true)
    setFormError(null)
    updateRowError(category.id, {
      name: null,
      coefficient: null,
      form: null,
    })
    try {
      const updated = await updateCategory(category.id, {
        name: draft.name.trim(),
        coefficient,
      })
      setCategories((current) =>
        current.map((item) =>
          item.id === updated.id ? updated : item,
        ),
      )
      setDrafts((current) => ({
        ...current,
        [updated.id]: {
          name: updated.name,
          coefficient: formatCoefficient(updated.coefficient),
        },
      }))
      clientLogger.info('admin.category_updated', {
        id: category.id,
      })
    } catch (saveError: unknown) {
      logClientError('admin.category_update_failed', saveError)
      const mapped = mapAdminError(saveError)
      if (mapped.fieldErrors.name || mapped.fieldErrors.coefficient) {
        updateRowError(category.id, {
          name: mapped.fieldErrors.name ?? null,
          coefficient: mapped.fieldErrors.coefficient ?? null,
        })
        if (mapped.message) {
          updateRowError(category.id, { form: mapped.message })
        }
      } else {
        updateRowError(category.id, {
          form: firstAdminErrorMessage(
            mapped,
            'Не удалось сохранить категорию.',
          ),
        })
      }
    } finally {
      setPending(false)
    }
  }

  const handleDeleteCategory = async (
    category: ParticipantCategory,
  ) => {
    if (pending) {
      return
    }
    setPending(true)
    setFormError(null)
    updateRowError(category.id, { form: null })
    try {
      await deleteCategory(category.id)
      setCategories((current) =>
        current.filter((item) => item.id !== category.id),
      )
      setDrafts((current) => {
        const next = { ...current }
        delete next[category.id]
        return next
      })
      setRowErrors((current) => removeRowError(current, category.id))
      clientLogger.info('admin.category_deleted', {
        id: category.id,
      })
    } catch (deleteError: unknown) {
      logClientError('admin.category_delete_failed', deleteError)
      const mapped = mapAdminError(deleteError)
      updateRowError(category.id, {
        form: firstAdminErrorMessage(
          mapped,
          'Не удалось удалить категорию.',
        ),
      })
    } finally {
      setPending(false)
    }
  }

  const handleAddCategory = async () => {
    if (pending) {
      return
    }
    const codeError = validateCategoryCode(addCode)
    const nameError = validateCategoryName(addName)
    const coefficient = parseCategoryCoefficient(addCoefficient)
    const coefficientError =
      coefficient === null ? CATEGORY_COEFFICIENT_ERROR : null
    const nextErrors: {
      code?: string
      name?: string
      coefficient?: string
    } = {}
    if (codeError) {
      nextErrors.code = codeError
    }
    if (nameError) {
      nextErrors.name = nameError
    }
    if (coefficientError) {
      nextErrors.coefficient = coefficientError
    }
    setAddErrors(nextErrors)
    if (
      Object.keys(nextErrors).length > 0 ||
      coefficient === null ||
      codeError ||
      nameError
    ) {
      clientLogger.warn('admin.category_validation_failed')
      return
    }
    setPending(true)
    setFormError(null)
    try {
      const created = await createCategory({
        code: normalizeCategoryCode(addCode),
        name: addName.trim(),
        coefficient,
      })
      setCategories((current) => [...current, created])
      setDrafts((current) => ({
        ...current,
        [created.id]: {
          name: created.name,
          coefficient: formatCoefficient(created.coefficient),
        },
      }))
      setAddCode('')
      setAddName('')
      setAddCoefficient('')
      setAddErrors({})
      clientLogger.info('admin.category_created', {
        id: created.id,
      })
    } catch (createError: unknown) {
      logClientError('admin.category_create_failed', createError)
      const mapped = mapAdminError(createError)
      if (
        mapped.fieldErrors.code ||
        mapped.fieldErrors.name ||
        mapped.fieldErrors.coefficient
      ) {
        setAddErrors({
          code: mapped.fieldErrors.code,
          name: mapped.fieldErrors.name,
          coefficient: mapped.fieldErrors.coefficient,
        })
        if (mapped.message) {
          setFormError(mapped.message)
        }
      } else {
        setFormError(
          firstAdminErrorMessage(
            mapped,
            'Не удалось добавить категорию.',
          ),
        )
      }
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="admin-panel" aria-labelledby="admin-categories-heading">
      <div className="admin-section-header">
        <div>
          <h2 id="admin-categories-heading">Категории</h2>
          <p className="admin-hint">
            Код категории задаётся при создании и не редактируется.
            Категорию, назначенную пользователям, удалить нельзя.
          </p>
        </div>
      </div>

      {formError ? (
        <p className="form-error" role="alert">
          {formError}
        </p>
      ) : null}

      {status === 'loading' ? (
        <p className="admin-state" role="status">
          Загружаем категории…
        </p>
      ) : null}

      {status === 'error' ? (
        <LoadError
          message={error ?? 'Не удалось загрузить категории.'}
          onRetry={() => {
            setStatus('loading')
            setError(null)
            setReloadKey((value) => value + 1)
          }}
        />
      ) : null}

      {status === 'ready' && categories.length === 0 ? (
        <p className="admin-empty">
          Категорий пока нет. Добавьте первую категорию ниже.
        </p>
      ) : null}

      {status === 'ready' && categories.length > 0 ? (
        <ul className="admin-list">
          {categories.map((category) => {
            const rowError = rowErrors[category.id]
            const draft = drafts[category.id] ?? {
              name: category.name,
              coefficient: formatCoefficient(category.coefficient),
            }
            return (
              <li key={category.id}>
                <form
                  className="admin-row admin-category-row"
                  noValidate
                  onSubmit={(event) => {
                    event.preventDefault()
                    void handleSaveCategory(category)
                  }}
                >
                  <div className="admin-code">
                    <span className="admin-code-label">Код</span>
                    <span className="admin-code-value">
                      {category.code}
                    </span>
                  </div>
                  <FormField
                    autoComplete="off"
                    name={`category-name-${category.id}`}
                    label={`Название категории ${category.code}`}
                    value={draft.name}
                    onChange={(value) =>
                      handleDraftChange(category.id, 'name', value)
                    }
                    onBlur={() =>
                      updateRowError(category.id, {
                        name: validateCategoryName(draft.name),
                      })
                    }
                    error={rowError?.name}
                    maxLength={MAX_CATEGORY_NAME_LENGTH}
                    disabled={pending}
                    required
                  />
                  <FormField
                    autoComplete="off"
                    name={`category-coefficient-${category.id}`}
                    label={`Коэффициент категории ${category.code}`}
                    value={draft.coefficient}
                    onChange={(value) =>
                      handleDraftChange(
                        category.id,
                        'coefficient',
                        value,
                      )
                    }
                    onBlur={() =>
                      updateRowError(category.id, {
                        coefficient: validateCategoryCoefficient(
                          draft.coefficient,
                        ),
                      })
                    }
                    error={rowError?.coefficient}
                    type="number"
                    min={0}
                    max={MAX_CATEGORY_COEFFICIENT}
                    step="0.0001"
                    inputMode="decimal"
                    disabled={pending}
                    required
                  />
                  <div className="admin-row-actions">
                    <button
                      type="submit"
                      className="admin-button"
                      disabled={pending}
                      aria-label={`Сохранить категорию ${category.code}`}
                    >
                      Сохранить
                    </button>
                    <button
                      type="button"
                      className="admin-button admin-button--danger"
                      disabled={pending}
                      aria-label={`Удалить категорию ${category.code}`}
                      onClick={() =>
                        void handleDeleteCategory(category)
                      }
                    >
                      Удалить
                    </button>
                  </div>
                </form>
                {rowError?.form ? (
                  <p className="admin-row-error" role="alert">
                    {rowError.form}
                  </p>
                ) : null}
              </li>
            )
          })}
        </ul>
      ) : null}

      {status === 'ready' ? (
        <form
          className="admin-add-form"
          noValidate
          aria-label="Добавить категорию"
          onSubmit={(event) => {
            event.preventDefault()
            void handleAddCategory()
          }}
        >
          <h3>Добавить категорию</h3>
          <div className="admin-form-grid">
            <FormField
              autoComplete="off"
              name="new-category-code"
              label="Код новой категории"
              value={addCode}
              onChange={(value) => {
                setAddCode(value)
                clearAddError('code')
              }}
              onBlur={() =>
                setAddErrors((current) => {
                  const message = validateCategoryCode(addCode)
                  if (message) {
                    return { ...current, code: message }
                  }
                  const next = { ...current }
                  delete next.code
                  return next
                })
              }
              error={addErrors.code}
              hint="2–32 латинских символа: первая — буква, далее буквы, цифры или подчёркивание. Сохраняется в верхнем регистре."
              placeholder="Например, MS"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={MAX_CATEGORY_CODE_LENGTH}
              disabled={pending}
              required
            />
            <FormField
              autoComplete="off"
              name="new-category-name"
              label="Название новой категории"
              value={addName}
              onChange={(value) => {
                setAddName(value)
                clearAddError('name')
              }}
              onBlur={() =>
                setAddErrors((current) => {
                  const message = validateCategoryName(addName)
                  if (message) {
                    return { ...current, name: message }
                  }
                  const next = { ...current }
                  delete next.name
                  return next
                })
              }
              error={addErrors.name}
              maxLength={MAX_CATEGORY_NAME_LENGTH}
              disabled={pending}
              required
            />
            <FormField
              autoComplete="off"
              name="new-category-coefficient"
              label="Коэффициент новой категории"
              value={addCoefficient}
              onChange={(value) => {
                setAddCoefficient(value)
                clearAddError('coefficient')
              }}
              onBlur={() =>
                setAddErrors((current) => {
                  const message = validateCategoryCoefficient(
                    addCoefficient,
                  )
                  if (message) {
                    return { ...current, coefficient: message }
                  }
                  const next = { ...current }
                  delete next.coefficient
                  return next
                })
              }
              error={addErrors.coefficient}
              type="number"
              min={0}
              max={MAX_CATEGORY_COEFFICIENT}
              step="0.0001"
              inputMode="decimal"
              placeholder="Например, 1.2"
              disabled={pending}
              required
            />
          </div>
          <div className="admin-form-actions">
            <button
              type="submit"
              className="admin-button"
              disabled={pending}
            >
              Добавить категорию
            </button>
          </div>
        </form>
      ) : null}
    </section>
  )
}

interface TitlesSectionProps {
  sport: RatingSport
  onSportChange: (sport: RatingSport) => void
}

type TitleErrorKey = 'title' | 'color' | 'min_points' | 'form'

function TitlesSection({ sport, onSportChange }: TitlesSectionProps) {
  const [status, setStatus] = useState<LoadStatus>('loading')
  const [error, setError] = useState<string | null>(null)
  const [titles, setTitles] = useState<RatingTitle[]>([])
  const [drafts, setDrafts] = useState<
    Record<
      string,
      { title: string; color: string; min_points: string }
    >
  >({})
  const [rowErrors, setRowErrors] = useState<
    Record<string, Partial<Record<TitleErrorKey, string>>>
  >({})
  const [reloadKey, setReloadKey] = useState(0)
  const [pending, setPending] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [addTitle, setAddTitle] = useState('')
  const [addColor, setAddColor] = useState('')
  const [addMinPoints, setAddMinPoints] = useState('')
  const [addErrors, setAddErrors] = useState<{
    title?: string
    color?: string
    min_points?: string
  }>({})

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    listRatingTitles(sport, controller.signal)
      .then((page) => {
        if (!active) {
          return
        }
        const nextDrafts: Record<
          string,
          { title: string; color: string; min_points: string }
        > = {}
        for (const title of page.items) {
          nextDrafts[title.id] = {
            title: title.title,
            color: title.color,
            min_points: String(title.min_points),
          }
        }
        setTitles(page.items)
        setDrafts(nextDrafts)
        setRowErrors({})
        setAddErrors({})
        setFormError(null)
        setStatus('ready')
        clientLogger.info('admin.rating_titles_loaded', { sport })
      })
      .catch((loadError: unknown) => {
        if (!active || isAbortError(loadError)) {
          return
        }
        setError(
          adminLoadMessage(
            loadError,
            'Не удалось загрузить титулы.',
          ),
        )
        setStatus('error')
        logClientError('admin.rating_titles_load_failed', loadError)
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [sport, reloadKey])

  const updateRowError = (
    id: string,
    patch: Partial<Record<TitleErrorKey, string | null>>,
  ) => {
    setRowErrors((current) => setRowErrorField(current, id, patch))
  }

  const clearAddError = (
    field: 'title' | 'color' | 'min_points',
  ) => {
    setAddErrors((current) => {
      if (!current[field]) {
        return current
      }
      const next = { ...current }
      delete next[field]
      return next
    })
  }

  const handleSportChange = (value: string) => {
    setStatus('loading')
    setError(null)
    setFormError(null)
    setTitles([])
    setDrafts({})
    setRowErrors({})
    setAddTitle('')
    setAddColor('')
    setAddMinPoints('')
    setAddErrors({})
    onSportChange(value as RatingSport)
    clientLogger.info('admin.rating_title_sport_changed', {
      sport: value,
    })
  }

  const handleDraftChange = (
    id: string,
    field: 'title' | 'color' | 'min_points',
    value: string,
  ) => {
    setDrafts((current) => ({
      ...current,
      [id]: { ...current[id], [field]: value },
    }))
    updateRowError(id, { [field]: null })
  }

  const handleSaveTitle = async (title: RatingTitle) => {
    if (pending) {
      return
    }
    const draft = drafts[title.id] ?? {
      title: title.title,
      color: title.color,
      min_points: String(title.min_points),
    }
    const titleError = validateTitle(draft.title)
    const colorError = validateColor(draft.color)
    const minPoints = parseMinPoints(draft.min_points)
    const minPointsError =
      minPoints === null ? validateMinPoints(draft.min_points) : null
    if (
      titleError ||
      colorError ||
      minPointsError ||
      minPoints === null
    ) {
      updateRowError(title.id, {
        title: titleError,
        color: colorError,
        min_points: minPointsError,
        form: null,
      })
      clientLogger.warn('admin.rating_title_validation_failed', {
        sport,
        id: title.id,
      })
      return
    }
    setPending(true)
    setFormError(null)
    updateRowError(title.id, {
      title: null,
      color: null,
      min_points: null,
      form: null,
    })
    try {
      const updated = await updateRatingTitle(title.id, {
        title: draft.title.trim(),
        color: draft.color.trim(),
        min_points: minPoints,
      })
      setTitles((current) =>
        sortRatingTitles(
          current.map((item) =>
            item.id === updated.id ? updated : item,
          ),
        ),
      )
      setDrafts((current) => ({
        ...current,
        [updated.id]: {
          title: updated.title,
          color: updated.color,
          min_points: String(updated.min_points),
        },
      }))
      clientLogger.info('admin.rating_title_updated', {
        sport,
        id: title.id,
      })
    } catch (saveError: unknown) {
      logClientError('admin.rating_title_update_failed', saveError)
      const mapped = mapAdminError(saveError)
      if (
        mapped.fieldErrors.title ||
        mapped.fieldErrors.color ||
        mapped.fieldErrors.min_points
      ) {
        updateRowError(title.id, {
          title: mapped.fieldErrors.title ?? null,
          color: mapped.fieldErrors.color ?? null,
          min_points: mapped.fieldErrors.min_points ?? null,
        })
        if (mapped.message) {
          updateRowError(title.id, { form: mapped.message })
        }
      } else {
        updateRowError(title.id, {
          form: firstAdminErrorMessage(
            mapped,
            'Не удалось сохранить титул.',
          ),
        })
      }
    } finally {
      setPending(false)
    }
  }

  const handleDeleteTitle = async (title: RatingTitle) => {
    if (pending) {
      return
    }
    setPending(true)
    setFormError(null)
    updateRowError(title.id, { form: null })
    try {
      await deleteRatingTitle(title.id)
      setTitles((current) =>
        current.filter((item) => item.id !== title.id),
      )
      setDrafts((current) => {
        const next = { ...current }
        delete next[title.id]
        return next
      })
      setRowErrors((current) => removeRowError(current, title.id))
      clientLogger.info('admin.rating_title_deleted', {
        sport,
        id: title.id,
      })
    } catch (deleteError: unknown) {
      logClientError('admin.rating_title_delete_failed', deleteError)
      const mapped = mapAdminError(deleteError)
      updateRowError(title.id, {
        form: firstAdminErrorMessage(
          mapped,
          'Не удалось удалить титул.',
        ),
      })
    } finally {
      setPending(false)
    }
  }

  const handleAddTitle = async () => {
    if (pending) {
      return
    }
    const titleError = validateTitle(addTitle)
    const colorError = validateColor(addColor)
    const minPoints = parseMinPoints(addMinPoints)
    const minPointsError =
      minPoints === null ? validateMinPoints(addMinPoints) : null
    const nextErrors: {
      title?: string
      color?: string
      min_points?: string
    } = {}
    if (titleError) {
      nextErrors.title = titleError
    }
    if (colorError) {
      nextErrors.color = colorError
    }
    if (minPointsError) {
      nextErrors.min_points = minPointsError
    }
    setAddErrors(nextErrors)
    if (
      Object.keys(nextErrors).length > 0 ||
      minPoints === null ||
      titleError ||
      colorError
    ) {
      clientLogger.warn('admin.rating_title_validation_failed', { sport })
      return
    }
    setPending(true)
    setFormError(null)
    try {
      const created = await createRatingTitle({
        sport,
        title: addTitle.trim(),
        color: addColor.trim(),
        min_points: minPoints,
      })
      setTitles((current) =>
        sortRatingTitles([...current, created]),
      )
      setDrafts((current) => ({
        ...current,
        [created.id]: {
          title: created.title,
          color: created.color,
          min_points: String(created.min_points),
        },
      }))
      setAddTitle('')
      setAddColor('')
      setAddMinPoints('')
      setAddErrors({})
      clientLogger.info('admin.rating_title_created', {
        sport,
        id: created.id,
      })
    } catch (createError: unknown) {
      logClientError('admin.rating_title_create_failed', createError)
      const mapped = mapAdminError(createError)
      if (
        mapped.fieldErrors.title ||
        mapped.fieldErrors.color ||
        mapped.fieldErrors.min_points
      ) {
        setAddErrors({
          title: mapped.fieldErrors.title,
          color: mapped.fieldErrors.color,
          min_points: mapped.fieldErrors.min_points,
        })
        if (mapped.message) {
          setFormError(mapped.message)
        }
      } else {
        setFormError(
          firstAdminErrorMessage(
            mapped,
            'Не удалось добавить титул.',
          ),
        )
      }
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="admin-panel" aria-labelledby="admin-titles-heading">
      <div className="admin-section-header">
        <div>
          <h2 id="admin-titles-heading">Титулы</h2>
          <p className="admin-hint">
            Титул выбирается по наибольшему порогу баллов, не превышающему
            рейтинг. Цвет указывается в формате #RRGGBB.
          </p>
        </div>
        <div className="admin-section-control">
          <SelectField
            name="rating-titles-sport"
            label="Вид рейтинга"
            value={sport}
            onChange={handleSportChange}
            onBlur={() => undefined}
            options={RATING_SPORT_OPTIONS}
            disabled={pending}
          />
        </div>
      </div>

      {formError ? (
        <p className="form-error" role="alert">
          {formError}
        </p>
      ) : null}

      {status === 'loading' ? (
        <p className="admin-state" role="status">
          Загружаем титулы…
        </p>
      ) : null}

      {status === 'error' ? (
        <LoadError
          message={error ?? 'Не удалось загрузить титулы.'}
          onRetry={() => {
            setStatus('loading')
            setError(null)
            setReloadKey((value) => value + 1)
          }}
        />
      ) : null}

      {status === 'ready' && titles.length === 0 ? (
        <p className="admin-empty">
          Для выбранного вида титулов пока нет. Добавьте первый титул
          ниже.
        </p>
      ) : null}

      {status === 'ready' && titles.length > 0 ? (
        <ul className="admin-list">
          {titles.map((title) => {
            const rowError = rowErrors[title.id]
            const draft = drafts[title.id] ?? {
              title: title.title,
              color: title.color,
              min_points: String(title.min_points),
            }
            return (
              <li key={title.id}>
                <form
                  className="admin-row admin-title-row"
                  noValidate
                  onSubmit={(event) => {
                    event.preventDefault()
                    void handleSaveTitle(title)
                  }}
                >
                  <FormField
                    autoComplete="off"
                    name={`rating-title-name-${title.id}`}
                    label={`Название титула ${title.title}`}
                    value={draft.title}
                    onChange={(value) =>
                      handleDraftChange(title.id, 'title', value)
                    }
                    onBlur={() =>
                      updateRowError(title.id, {
                        title: validateTitle(draft.title),
                      })
                    }
                    error={rowError?.title}
                    maxLength={MAX_TITLE_LENGTH}
                    disabled={pending}
                    required
                  />
                  <FormField
                    autoComplete="off"
                    name={`rating-title-color-${title.id}`}
                    label={`Цвет титула ${title.title}`}
                    value={draft.color}
                    onChange={(value) =>
                      handleDraftChange(title.id, 'color', value)
                    }
                    onBlur={() =>
                      updateRowError(title.id, {
                        color: validateColor(draft.color),
                      })
                    }
                    error={rowError?.color}
                    placeholder="#6B7280"
                    autoCapitalize="none"
                    spellCheck={false}
                    maxLength={MAX_COLOR_LENGTH}
                    disabled={pending}
                    required
                  />
                  <FormField
                    autoComplete="off"
                    name={`rating-title-min-points-${title.id}`}
                    label={`Минимальные баллы титула ${title.title}`}
                    value={draft.min_points}
                    onChange={(value) =>
                      handleDraftChange(
                        title.id,
                        'min_points',
                        value,
                      )
                    }
                    onBlur={() =>
                      updateRowError(title.id, {
                        min_points: validateMinPoints(
                          draft.min_points,
                        ),
                      })
                    }
                    error={rowError?.min_points}
                    type="number"
                    min={0}
                    max={MAX_MIN_POINTS}
                    step="1"
                    inputMode="numeric"
                    disabled={pending}
                    required
                  />
                  <div className="admin-row-actions">
                    <button
                      type="submit"
                      className="admin-button"
                      disabled={pending}
                      aria-label={`Сохранить титул ${title.title}`}
                    >
                      Сохранить
                    </button>
                    <button
                      type="button"
                      className="admin-button admin-button--danger"
                      disabled={pending}
                      aria-label={`Удалить титул ${title.title}`}
                      onClick={() => void handleDeleteTitle(title)}
                    >
                      Удалить
                    </button>
                  </div>
                </form>
                {rowError?.form ? (
                  <p className="admin-row-error" role="alert">
                    {rowError.form}
                  </p>
                ) : null}
              </li>
            )
          })}
        </ul>
      ) : null}

      {status === 'ready' ? (
        <form
          className="admin-add-form"
          noValidate
          aria-label="Добавить титул"
          onSubmit={(event) => {
            event.preventDefault()
            void handleAddTitle()
          }}
        >
          <h3>Добавить титул</h3>
          <div className="admin-form-grid">
            <FormField
              autoComplete="off"
              name="new-rating-title-name"
              label="Название нового титула"
              value={addTitle}
              onChange={(value) => {
                setAddTitle(value)
                clearAddError('title')
              }}
              onBlur={() =>
                setAddErrors((current) => {
                  const message = validateTitle(addTitle)
                  if (message) {
                    return { ...current, title: message }
                  }
                  const next = { ...current }
                  delete next.title
                  return next
                })
              }
              error={addErrors.title}
              maxLength={MAX_TITLE_LENGTH}
              disabled={pending}
              required
            />
            <FormField
              autoComplete="off"
              name="new-rating-title-color"
              label="Цвет нового титула"
              value={addColor}
              onChange={(value) => {
                setAddColor(value)
                clearAddError('color')
              }}
              onBlur={() =>
                setAddErrors((current) => {
                  const message = validateColor(addColor)
                  if (message) {
                    return { ...current, color: message }
                  }
                  const next = { ...current }
                  delete next.color
                  return next
                })
              }
              error={addErrors.color}
              placeholder="#6B7280"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={MAX_COLOR_LENGTH}
              disabled={pending}
              required
            />
            <FormField
              autoComplete="off"
              name="new-rating-title-min-points"
              label="Минимальные баллы нового титула"
              value={addMinPoints}
              onChange={(value) => {
                setAddMinPoints(value)
                clearAddError('min_points')
              }}
              onBlur={() =>
                setAddErrors((current) => {
                  const message = validateMinPoints(addMinPoints)
                  if (message) {
                    return { ...current, min_points: message }
                  }
                  const next = { ...current }
                  delete next.min_points
                  return next
                })
              }
              error={addErrors.min_points}
              type="number"
              min={0}
              max={MAX_MIN_POINTS}
              step="1"
              inputMode="numeric"
              placeholder="Например, 100"
              disabled={pending}
              required
            />
          </div>
          <div className="admin-form-actions">
            <button
              type="submit"
              className="admin-button"
              disabled={pending}
            >
              Добавить титул
            </button>
          </div>
        </form>
      ) : null}
    </section>
  )
}
