import {
  formatMonthAxisLabel,
  formatMonthTitle,
  workoutCountLabel,
} from './workoutStats'
import type { WorkoutMonthlySummary } from './types'

export function WorkoutMonthlyChart({
  monthly,
}: {
  monthly: WorkoutMonthlySummary[]
}) {
  const max = Math.max(1, ...monthly.map((item) => item.workouts_count))
  const total = monthly.reduce((sum, item) => sum + item.workouts_count, 0)
  const lastIndex = monthly.length - 1

  return (
    <section
      className="workout-panel workout-monthly-panel"
      aria-labelledby="workout-monthly-title"
    >
      <div className="workout-panel-heading">
        <div>
          <h2 id="workout-monthly-title">Тренировки по месяцам</h2>
          <p className="workout-panel-subtitle">
            Количество за последние 6 месяцев
          </p>
        </div>
        <span className="workout-panel-total">
          {workoutCountLabel(total)}
        </span>
      </div>
      {monthly.length === 0 ? (
        <p className="workout-panel-empty">Пока нет данных для графика.</p>
      ) : (
        <ul
          className="workout-month-bars"
          aria-label="Количество тренировок по месяцам"
        >
          {monthly.map((item, index) => {
            const height =
              item.workouts_count === 0
                ? 0
                : Math.max(6, (item.workouts_count / max) * 100)
            return (
              <li
                key={item.month}
                title={`${formatMonthTitle(item.month)}: ${workoutCountLabel(item.workouts_count)}`}
              >
                <span className="workout-month-value">
                  {item.workouts_count}
                </span>
                <span className="workout-month-track" aria-hidden="true">
                  <span
                    className={
                      index === lastIndex
                        ? 'workout-month-bar workout-month-bar--current'
                        : 'workout-month-bar'
                    }
                    style={{ height: `${height}%` }}
                  />
                </span>
                <span className="workout-month-label">
                  {formatMonthAxisLabel(item.month)}
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
