import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { SelectField } from '../../shared/components/SelectField'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import { WorkoutDashboardSkeleton } from './WorkoutDashboardSkeleton'
import { WorkoutKindBreakdown } from './WorkoutKindBreakdown'
import { WorkoutKindDonut } from './WorkoutKindDonut'
import { WorkoutMonthlyChart } from './WorkoutMonthlyChart'
import { WorkoutSummaryCards } from './WorkoutSummaryCards'
import {
  WORKOUT_KIND_LABELS,
  WORKOUT_SOURCE_LABELS,
  type Workout,
  type WorkoutKind,
  type WorkoutListFilters,
  type WorkoutSource,
  type WorkoutSummary,
} from './types'
import {
  formatCalories,
  formatDistance,
  formatDurationMinutes,
  formatVolume,
  formatWorkoutDate,
  getWorkoutTitle,
  workoutKindLabel,
  workoutSourceLabel,
} from './workoutFormat'
import {
  WORKOUT_KIND_COLORS,
  workoutCountLabel,
} from './workoutStats'
import {
  getWorkoutSummary,
  isAbortError,
  listWorkouts,
  workoutLoadMessage,
} from './workoutsApi'
import './workouts.css'
import './workouts-dashboard.css'

const PAGE_SIZE = 20

const KIND_OPTIONS = [
  { value: '', label: 'Все виды' },
  ...Object.entries(WORKOUT_KIND_LABELS).map(([value, label]) => ({
    value,
    label,
  })),
]

const SOURCE_OPTIONS = [
  { value: '', label: 'Все источники' },
  ...Object.entries(WORKOUT_SOURCE_LABELS).map(([value, label]) => ({
    value,
    label,
  })),
]

type LoadStatus = 'loading' | 'ready' | 'error'

export function WorkoutsPage() {
  const [kind, setKind] = useState<WorkoutKind | ''>('')
  const [source, setSource] = useState<WorkoutSource | ''>('')
  const [applied, setApplied] = useState<WorkoutListFilters>({})
  const [items, setItems] = useState<Workout[]>([])
  const [nextCursor, setNextCursor] = useState<string | null>(null)
  const [hasMore, setHasMore] = useState(false)
  const [status, setStatus] = useState<LoadStatus>('loading')
  const [error, setError] = useState<string | null>(null)
  const [moreError, setMoreError] = useState<string | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
  const [summary, setSummary] = useState<WorkoutSummary | null>(null)
  const [summaryStatus, setSummaryStatus] = useState<LoadStatus>('loading')
  const [summaryError, setSummaryError] = useState<string | null>(null)
  const [summaryReloadKey, setSummaryReloadKey] = useState(0)
  const requestVersion = useRef(0)

  useEffect(() => {
    const controller = new AbortController()
    requestVersion.current += 1
    listWorkouts({ ...applied, limit: PAGE_SIZE }, controller.signal)
      .then((page) => {
        setItems(page.items)
        setNextCursor(page.next_cursor)
        setHasMore(page.has_more)
        setStatus('ready')
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError)) {
          return
        }
        setError(workoutLoadMessage(loadError))
        setStatus('error')
      })
    return () => controller.abort()
  }, [applied, reloadKey])

  useEffect(() => {
    const controller = new AbortController()
    getWorkoutSummary(controller.signal)
      .then((result) => {
        setSummary(result)
        setSummaryError(null)
        setSummaryStatus('ready')
        clientLogger.info('workouts.summary_loaded', {
          workouts: result.totals.workouts_count,
          kinds: result.kinds.length,
        })
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError)) {
          return
        }
        logClientError('workouts.summary_load_failed', loadError)
        setSummaryError(workoutLoadMessage(loadError))
        setSummaryStatus('error')
      })
    return () => controller.abort()
  }, [summaryReloadKey])

  const beginLoad = () => {
    setStatus('loading')
    setError(null)
    setMoreError(null)
    setLoadingMore(false)
  }

  const retrySummary = () => {
    setSummaryStatus('loading')
    setSummaryError(null)
    setSummaryReloadKey((value) => value + 1)
  }

  const applyFilters = () => {
    beginLoad()
    setApplied({ kind: kind || null, source: source || null })
  }

  const resetFilters = () => {
    beginLoad()
    setKind('')
    setSource('')
    setApplied({})
  }

  const loadMore = async () => {
    if (!nextCursor || loadingMore) {
      return
    }
    const version = requestVersion.current
    setLoadingMore(true)
    setMoreError(null)
    try {
      const page = await listWorkouts({
        ...applied,
        limit: PAGE_SIZE,
        cursor: nextCursor,
      })
      if (version !== requestVersion.current) {
        return
      }
      setItems((current) => [...current, ...page.items])
      setNextCursor(page.next_cursor)
      setHasMore(page.has_more)
    } catch (loadError: unknown) {
      if (isAbortError(loadError)) {
        return
      }
      setMoreError(workoutLoadMessage(loadError))
    } finally {
      setLoadingMore(false)
    }
  }

  const filtersActive = Boolean(kind || source)
  const noWorkouts =
    summaryStatus === 'ready' &&
    summary !== null &&
    summary.totals.workouts_count === 0

  return (
    <div className="workouts-page workouts-page--dashboard theme-workouts">
      <header className="workouts-header">
        <div>
          <p className="eyebrow">FEAT-014 · Импорт и анализ</p>
          <h1>Тренировки</h1>
          <p className="workouts-lead">
            Динамика, распределение по видам и последние записи. Импортируйте
            треки GPX, TCX и FIT — маршрут, пульс, темп и сплиты появятся на
            странице тренировки.
          </p>
        </div>
        <Link to="/workouts/import" className="workouts-import-link">
          Импортировать тренировку
        </Link>
      </header>

      {summaryStatus === 'loading' ? <WorkoutDashboardSkeleton /> : null}

      {summaryStatus === 'error' ? (
        <div
          className="workouts-state workouts-state--error workouts-dashboard-error"
          role="alert"
        >
          <p>{summaryError}</p>
          <button
            type="button"
            className="workouts-button"
            onClick={retrySummary}
          >
            Повторить
          </button>
        </div>
      ) : null}

      {summaryStatus === 'ready' && summary && !noWorkouts ? (
        <div className="workouts-dashboard">
          <WorkoutSummaryCards summary={summary} />
          <WorkoutKindDonut kinds={summary.kinds} />
          <WorkoutMonthlyChart monthly={summary.monthly} />
          <WorkoutKindBreakdown kinds={summary.kinds} />
        </div>
      ) : null}

      {noWorkouts ? (
        <div className="workouts-state workouts-page-empty">
          <p>У вас пока нет тренировок.</p>
          <Link to="/workouts/import" className="workouts-button">
            Импортировать первую тренировку
          </Link>
        </div>
      ) : (
        <section
          className="workout-panel workouts-table-panel"
          aria-labelledby="workouts-table-title"
        >
          <div className="workouts-table-head">
            <div>
              <h2 id="workouts-table-title">Последние тренировки</h2>
              <p className="workout-panel-subtitle">
                {summaryStatus === 'ready' && summary
                  ? `Всего: ${workoutCountLabel(
                      summary.totals.workouts_count,
                    )}`
                  : 'Список тренировок'}
              </p>
            </div>
            <form
              className="workouts-table-filters"
              aria-label="Фильтры тренировок"
              onSubmit={(event) => {
                event.preventDefault()
                applyFilters()
              }}
            >
              <SelectField
                name="kind"
                label="Вид"
                value={kind}
                onChange={(value) => setKind(value as WorkoutKind | '')}
                onBlur={() => undefined}
                options={KIND_OPTIONS}
              />
              <SelectField
                name="source"
                label="Источник"
                value={source}
                onChange={(value) => setSource(value as WorkoutSource | '')}
                onBlur={() => undefined}
                options={SOURCE_OPTIONS}
              />
              <div className="workouts-table-filters-actions">
                <button
                  type="submit"
                  className="workouts-button"
                  disabled={status === 'loading'}
                >
                  Применить
                </button>
                <button
                  type="button"
                  className="workouts-button workouts-button--ghost"
                  onClick={resetFilters}
                  disabled={
                    !filtersActive && !applied.kind && !applied.source
                  }
                >
                  Сбросить
                </button>
              </div>
            </form>
          </div>

          {status === 'loading' ? (
            <div className="workouts-state" role="status">
              Загружаем тренировки…
            </div>
          ) : null}

          {status === 'error' ? (
            <div
              className="workouts-state workouts-state--error"
              role="alert"
            >
              <p>{error}</p>
              <button
                type="button"
                className="workouts-button"
                onClick={() => {
                  beginLoad()
                  setReloadKey((value) => value + 1)
                }}
              >
                Повторить
              </button>
            </div>
          ) : null}

          {status === 'ready' && items.length === 0 ? (
            <div className="workouts-state">
              <p>
                {applied.kind || applied.source
                  ? 'По выбранным фильтрам тренировок нет.'
                  : 'У вас пока нет тренировок.'}
              </p>
              {applied.kind || applied.source ? (
                <button
                  type="button"
                  className="workouts-button workouts-button--ghost"
                  onClick={resetFilters}
                >
                  Сбросить фильтры
                </button>
              ) : (
                <Link to="/workouts/import" className="workouts-button">
                  Импортировать первую тренировку
                </Link>
              )}
            </div>
          ) : null}

          {status === 'ready' && items.length > 0 ? (
            <>
              <div className="workouts-table-scroll">
                <table
                  className="workouts-table"
                  aria-label="Список тренировок"
                >
                  <thead>
                    <tr>
                      <th scope="col">Вид</th>
                      <th scope="col">Тренировка</th>
                      <th scope="col">Дата</th>
                      <th scope="col">Дистанция / объём</th>
                      <th scope="col">Длительность</th>
                      <th scope="col">Калории</th>
                      <th scope="col">Источник</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((workout) => (
                      <tr key={workout.id}>
                        <td>
                          <span className="workouts-kind-pill">
                            <span
                              className="workouts-kind-dot"
                              style={{
                                backgroundColor:
                                  WORKOUT_KIND_COLORS[workout.kind],
                              }}
                              aria-hidden="true"
                            />
                            {workoutKindLabel(workout.kind)}
                          </span>
                        </td>
                        <td className="workouts-table-title">
                          <Link
                            to={`/workouts/${encodeURIComponent(workout.id)}`}
                          >
                            {getWorkoutTitle(workout)}
                          </Link>
                        </td>
                        <td>
                          <time dateTime={workout.started_at}>
                            {formatWorkoutDate(workout.started_at)}
                          </time>
                        </td>
                        <td>
                          {workout.kind === 'GYM'
                            ? formatVolume(workout.total_volume_kg)
                            : formatDistance(workout.distance_km)}
                        </td>
                        <td>
                          {formatDurationMinutes(workout.duration_minutes)}
                        </td>
                        <td>{formatCalories(workout.calories)}</td>
                        <td>
                          <span className="workouts-source">
                            {workoutSourceLabel(workout.source)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {moreError ? (
                <p
                  className="workouts-state workouts-state--error"
                  role="alert"
                >
                  {moreError}
                </p>
              ) : null}
              {hasMore ? (
                <div className="workouts-more">
                  <button
                    type="button"
                    className="workouts-button workouts-button--ghost"
                    onClick={() => void loadMore()}
                    disabled={loadingMore}
                  >
                    {loadingMore ? 'Загружаем…' : 'Показать ещё'}
                  </button>
                </div>
              ) : null}
            </>
          ) : null}
        </section>
      )}
    </div>
  )
}
