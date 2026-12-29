import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ActivityChart } from './ActivityChart'
import { buildChartSeries } from './workoutSeries'
import { WorkoutRouteMap } from './WorkoutRouteMap'
import type {
  WorkoutDetail,
  WorkoutDetailLocationState,
} from './types'
import {
  formatCalories,
  formatClock,
  formatDistance,
  formatDurationMinutes,
  formatElevation,
  formatHeartRate,
  formatPace,
  formatVolume,
  formatWarning,
  formatWorkoutDate,
  getAverageHeartRate,
  getElevationGain,
  getMaxHeartRate,
  getPaceOrSpeed,
  getRpe,
  getWorkoutTitle,
  workoutKindLabel,
  workoutSourceLabel,
} from './workoutFormat'
import { getWorkout, workoutLoadMessage } from './workoutsApi'
import './workouts.css'

interface StatItem {
  label: string
  value: string
}

function workoutStats(workout: WorkoutDetail): StatItem[] {
  const stats: StatItem[] = []
  if (workout.kind === 'GYM') {
    if (workout.total_volume_kg !== null) {
      stats.push({ label: 'Объём', value: formatVolume(workout.total_volume_kg) })
    }
  } else if (workout.distance_km !== null) {
    stats.push({ label: 'Дистанция', value: formatDistance(workout.distance_km) })
  }
  stats.push({
    label: 'Длительность',
    value: formatDurationMinutes(workout.duration_minutes),
  })
  if (workout.moving_time_seconds !== null) {
    stats.push({
      label: 'В движении',
      value: formatClock(workout.moving_time_seconds),
    })
  }
  const paceOrSpeed = getPaceOrSpeed(workout)
  if (paceOrSpeed) {
    stats.push({ label: paceOrSpeed.label, value: paceOrSpeed.value })
  }
  stats.push({ label: 'Калории', value: formatCalories(workout.calories) })
  const averageHeartRate = getAverageHeartRate(workout)
  if (averageHeartRate !== null) {
    stats.push({
      label: 'Средний пульс',
      value: formatHeartRate(averageHeartRate),
    })
  }
  const maxHeartRate = getMaxHeartRate(workout)
  if (maxHeartRate !== null) {
    stats.push({ label: 'Максимальный пульс', value: formatHeartRate(maxHeartRate) })
  }
  const elevation = getElevationGain(workout)
  if (elevation !== null) {
    stats.push({ label: 'Набор высоты', value: formatElevation(elevation) })
  }
  const rpe = getRpe(workout)
  if (rpe !== null) {
    stats.push({ label: 'RPE', value: `${rpe} / 10` })
  }
  return stats
}

function ImportNotice({
  alreadyImported,
  warnings,
}: {
  alreadyImported: boolean
  warnings: string[]
}) {
  const messages = warnings
    .map(formatWarning)
    .filter((message): message is string => message !== null)
  return (
    <div className="workouts-notice" role="status">
      <p>
        {alreadyImported
          ? 'Этот файл уже импортировался ранее — открыта существующая тренировка.'
          : 'Тренировка импортирована.'}
      </p>
      {messages.length > 0 ? (
        <ul>
          {messages.map((message) => (
            <li key={message}>{message}</li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

export function WorkoutDetailPage() {
  const { workoutId } = useParams()
  const location = useLocation()
  const notice = (location.state as WorkoutDetailLocationState | null)
    ?.importNotice
  const [workout, setWorkout] = useState<WorkoutDetail | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    if (!workoutId) {
      return
    }
    const controller = new AbortController()
    setStatus('loading')
    setError(null)
    getWorkout(workoutId, controller.signal)
      .then((loaded) => {
        setWorkout(loaded)
        setStatus('ready')
      })
      .catch((loadError: unknown) => {
        if (
          typeof loadError === 'object' &&
          loadError !== null &&
          'name' in loadError &&
          loadError.name === 'AbortError'
        ) {
          return
        }
        setError(workoutLoadMessage(loadError))
        setStatus('error')
      })
    return () => controller.abort()
  }, [workoutId, reloadKey])

  if (!workoutId) {
    return (
      <div className="workouts-page">
        <Link to="/workouts" className="workouts-back">
          ← Все тренировки
        </Link>
        <div className="workouts-state workouts-state--error" role="alert">
          Тренировка не найдена или недоступна.
        </div>
      </div>
    )
  }

  if (status === 'loading') {
    return (
      <div className="workouts-page">
        <div className="workouts-state" role="status">
          Загружаем тренировку…
        </div>
      </div>
    )
  }

  if (status === 'error' || !workout) {
    return (
      <div className="workouts-page">
        <Link to="/workouts" className="workouts-back">
          ← Все тренировки
        </Link>
        <div className="workouts-state workouts-state--error" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="workouts-button"
            onClick={() => setReloadKey((value) => value + 1)}
          >
            Повторить
          </button>
        </div>
      </div>
    )
  }

  const stats = workoutStats(workout)
  const track = workout.track
  const elevationSeries = track
    ? buildChartSeries(track.samples, 'elevation_m')
    : null
  const heartRateSeries = track
    ? buildChartSeries(track.samples, 'heart_rate')
    : null
  const exercises = workout.details.exercises ?? []
  const hasCharts =
    (elevationSeries?.points.length ?? 0) >= 2 ||
    (heartRateSeries?.points.length ?? 0) >= 2

  return (
    <div className="workouts-page workout-detail-page">
      <Link to="/workouts" className="workouts-back">
        ← Все тренировки
      </Link>

      {notice ? (
        <ImportNotice
          alreadyImported={notice.alreadyImported}
          warnings={notice.warnings}
        />
      ) : null}

      <header className="workout-detail-hero">
        <div>
          <p className="eyebrow">
            Тренировка · {workoutKindLabel(workout.kind)}
          </p>
          <h1>{getWorkoutTitle(workout)}</h1>
          <p className="workout-detail-meta">
            {formatWorkoutDate(workout.started_at)} ·{' '}
            {workoutSourceLabel(workout.source)}
            {track?.file_name ? ` · ${track.file_name}` : ''}
          </p>
        </div>
      </header>

      <section className="workout-stats" aria-label="Основные метрики">
        {stats.map((stat) => (
          <div key={stat.label} className="workout-stat">
            <span>{stat.label}</span>
            <strong>{stat.value}</strong>
          </div>
        ))}
      </section>

      {workout.kind !== 'GYM' ? (
        <section
          className="workout-section"
          aria-labelledby="workout-route-title"
        >
          <h2 id="workout-route-title">Маршрут</h2>
          {track && track.has_gps && track.route.length >= 2 ? (
            <WorkoutRouteMap route={track.route} />
          ) : (
            <p className="workout-muted">
              Маршрут не записан: в файле нет GPS-данных.
            </p>
          )}
        </section>
      ) : null}

      {hasCharts && elevationSeries && heartRateSeries ? (
        <section className="workout-section" aria-labelledby="workout-charts-title">
          <h2 id="workout-charts-title">Графики</h2>
          <div className="workout-charts">
            {elevationSeries.points.length >= 2 ? (
              <ActivityChart
                title="Высота профиля"
                unit="м"
                points={elevationSeries.points}
                xLabel={elevationSeries.xLabel}
                color="#157a55"
                ariaLabel="График высоты по дистанции"
              />
            ) : null}
            {heartRateSeries.points.length >= 2 ? (
              <ActivityChart
                title="Пульс"
                unit="уд/мин"
                points={heartRateSeries.points}
                xLabel={heartRateSeries.xLabel}
                color="#b42318"
                ariaLabel="График пульса по дистанции"
              />
            ) : null}
          </div>
        </section>
      ) : null}

      {track && track.splits.length > 0 ? (
        <section className="workout-section" aria-labelledby="workout-splits-title">
          <h2 id="workout-splits-title">Сплиты</h2>
          <div className="workout-table-wrap">
            <table className="workout-table">
              <thead>
                <tr>
                  <th scope="col">Км</th>
                  <th scope="col">Дистанция</th>
                  <th scope="col">Время</th>
                  <th scope="col">Темп</th>
                  <th scope="col">Пульс</th>
                </tr>
              </thead>
              <tbody>
                {track.splits.map((split) => (
                  <tr key={split.index}>
                    <th scope="row">{split.index}</th>
                    <td>{formatDistance(split.distance_km)}</td>
                    <td>{formatClock(split.duration_seconds)}</td>
                    <td>{formatPace(split.pace_seconds_per_km)}</td>
                    <td>
                      {split.average_heart_rate !== null
                        ? formatHeartRate(split.average_heart_rate)
                        : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {workout.kind === 'GYM' && exercises.length > 0 ? (
        <section
          className="workout-section"
          aria-labelledby="workout-exercises-title"
        >
          <h2 id="workout-exercises-title">Упражнения</h2>
          <ul className="workout-exercises">
            {exercises.map((exercise) => (
              <li key={exercise.name}>
                <strong>{exercise.name}</strong>
                <span>
                  {exercise.sets
                    .map(
                      (setItem) =>
                        `${setItem.reps} × ${setItem.weight_kg} кг`,
                    )
                    .join(', ')}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {workout.notes ? (
        <section className="workout-section" aria-labelledby="workout-notes-title">
          <h2 id="workout-notes-title">Заметки</h2>
          <p className="workout-notes">{workout.notes}</p>
        </section>
      ) : null}
    </div>
  )
}
