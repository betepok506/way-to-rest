import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import {
  formatCalories,
  formatDistance,
  formatDurationMinutes,
  formatVolume,
  formatWorkoutDate,
  workoutKindLabel,
} from '../workouts/workoutFormat'
import {
  isAbortError,
  listWorkouts,
  workoutLoadMessage,
} from '../workouts/workoutsApi'
import type { Workout } from '../workouts/types'

const RECENT_WORKOUTS_LIMIT = 8

interface WorkoutMetric {
  label: string
  value: string
}

function recentWorkoutMetrics(workout: Workout): WorkoutMetric[] {
  if (workout.kind === 'GYM') {
    return [
      { label: 'Объём', value: formatVolume(workout.total_volume_kg) },
      { label: 'Калории', value: formatCalories(workout.calories) },
      {
        label: 'Длительность',
        value: formatDurationMinutes(workout.duration_minutes),
      },
    ]
  }
  return [
    { label: 'Дистанция', value: formatDistance(workout.distance_km) },
    { label: 'Калории', value: formatCalories(workout.calories) },
    {
      label: 'Длительность',
      value: formatDurationMinutes(workout.duration_minutes),
    },
  ]
}

function formatShortDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return new Intl.DateTimeFormat('ru-RU', {
    day: 'numeric',
    month: 'short',
  }).format(date)
}

export function RecentWorkoutsCard() {
  const [items, setItems] = useState<Workout[]>([])
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    listWorkouts({ limit: RECENT_WORKOUTS_LIMIT }, controller.signal)
      .then((page) => {
        setItems(page.items)
        setStatus('ready')
        clientLogger.info('profile.recent_workouts_loaded', {
          count: page.items.length,
        })
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError)) {
          return
        }
        logClientError('profile.recent_workouts_load_failed', loadError)
        setError(workoutLoadMessage(loadError))
        setStatus('error')
      })
    return () => controller.abort()
  }, [reloadKey])

  return (
    <section
      className="profile-recent-workouts"
      aria-labelledby="recent-workouts-title"
    >
      <div className="profile-section-heading">
        <h2 id="recent-workouts-title">Последние тренировки</h2>
        <Link to="/workouts" className="profile-section-link">
          Все тренировки
        </Link>
      </div>

      {status === 'loading' ? (
        <p className="profile-section-state" role="status">
          Загружаем тренировки…
        </p>
      ) : null}

      {status === 'error' ? (
        <div className="profile-section-state profile-section-state--error" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="profile-retry-button"
            onClick={() => {
              setStatus('loading')
              setError(null)
              setReloadKey((value) => value + 1)
            }}
          >
            Повторить
          </button>
        </div>
      ) : null}

      {status === 'ready' && items.length === 0 ? (
        <p className="profile-section-state">
          Пока нет тренировок. Добавьте первую — и она появится здесь.
        </p>
      ) : null}

      {status === 'ready' && items.length > 0 ? (
        <ul className="recent-workouts-list" aria-label="Последние тренировки">
          {items.map((workout) => (
            <li key={workout.id}>
              <Link
                to={`/workouts/${encodeURIComponent(workout.id)}`}
                className="recent-workout-card"
                title={formatWorkoutDate(workout.started_at)}
              >
                <span className="recent-workout-date">
                  {formatShortDate(workout.started_at)}
                </span>
                <span className="recent-workout-kind">
                  {workoutKindLabel(workout.kind)}
                </span>
                {workout.title?.trim() ? (
                  <strong className="recent-workout-title">
                    {workout.title.trim()}
                  </strong>
                ) : null}
                <dl className="recent-workout-metrics">
                  {recentWorkoutMetrics(workout).map((metric) => (
                    <div key={metric.label}>
                      <dt>{metric.label}</dt>
                      <dd>{metric.value}</dd>
                    </div>
                  ))}
                </dl>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}
