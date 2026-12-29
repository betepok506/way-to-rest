import { formatDurationMinutes, workoutKindLabel } from './workoutFormat'
import { WORKOUT_KIND_COLORS, formatShare } from './workoutStats'
import type { WorkoutKindSummary } from './types'

export function WorkoutKindBreakdown({
  kinds,
}: {
  kinds: WorkoutKindSummary[]
}) {
  const totalDuration = kinds.reduce(
    (sum, item) => sum + item.duration_minutes,
    0,
  )
  const sorted = [...kinds].sort(
    (left, right) => right.duration_minutes - left.duration_minutes,
  )

  return (
    <section
      className="workout-panel workout-breakdown-panel"
      aria-labelledby="workout-breakdown-title"
    >
      <div className="workout-panel-heading">
        <div>
          <h2 id="workout-breakdown-title">Время по видам</h2>
          <p className="workout-panel-subtitle">
            Доля длительности тренировок
          </p>
        </div>
      </div>
      {sorted.length === 0 ? (
        <p className="workout-panel-empty">Пока нет тренировок.</p>
      ) : (
        <ul
          className="workout-breakdown-list"
          aria-label="Длительность по видам"
        >
          {sorted.map((item) => (
            <li key={item.kind}>
              <div className="workout-breakdown-row">
                <span
                  className="workout-breakdown-dot"
                  style={{
                    backgroundColor: WORKOUT_KIND_COLORS[item.kind],
                  }}
                  aria-hidden="true"
                />
                <span className="workout-breakdown-name">
                  {workoutKindLabel(item.kind)}
                </span>
                <span className="workout-breakdown-value">
                  {formatDurationMinutes(item.duration_minutes)}
                </span>
                <span className="workout-breakdown-share">
                  {formatShare(item.duration_minutes, totalDuration)}
                </span>
              </div>
              <div className="workout-breakdown-track" aria-hidden="true">
                <span
                  className="workout-breakdown-bar"
                  style={{
                    width: `${
                      totalDuration > 0
                        ? (item.duration_minutes / totalDuration) * 100
                        : 0
                    }%`,
                    backgroundColor: WORKOUT_KIND_COLORS[item.kind],
                  }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
