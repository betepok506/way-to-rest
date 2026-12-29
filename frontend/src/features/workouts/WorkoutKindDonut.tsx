import { workoutKindLabel } from './workoutFormat'
import {
  WORKOUT_KIND_COLORS,
  buildDonutSegments,
  formatShare,
  workoutCountLabel,
  workoutCountWord,
} from './workoutStats'
import type { WorkoutKindSummary } from './types'

const RADIUS = 42
const CIRCUMFERENCE = 2 * Math.PI * RADIUS
const STROKE_WIDTH = 12

export function WorkoutKindDonut({
  kinds,
}: {
  kinds: WorkoutKindSummary[]
}) {
  const total = kinds.reduce((sum, item) => sum + item.workouts_count, 0)
  const segments = buildDonutSegments(kinds)
  const gap = segments.length > 1 ? 2 : 0
  const summaryLabel = kinds
    .map((item) => `${workoutKindLabel(item.kind)} — ${item.workouts_count}`)
    .join(', ')

  return (
    <section
      className="workout-panel workout-kind-panel"
      aria-labelledby="workout-kinds-title"
    >
      <h2 id="workout-kinds-title">Активность по видам</h2>
      {kinds.length === 0 ? (
        <p className="workout-panel-empty">Пока нет тренировок для диаграммы.</p>
      ) : (
        <div className="workout-kind-panel-body">
          <div className="workout-donut">
            <svg
              className="workout-donut-svg"
              viewBox="0 0 120 120"
              role="img"
              aria-label={`Распределение тренировок по видам: ${summaryLabel}`}
            >
              <circle
                cx="60"
                cy="60"
                r={RADIUS}
                fill="none"
                strokeWidth={STROKE_WIDTH}
                className="workout-donut-track"
              />
              {segments.map((segment) => {
                const visible = Math.max(
                  segment.share * CIRCUMFERENCE - gap,
                  0.6,
                )
                return (
                  <circle
                    key={segment.kind}
                    cx="60"
                    cy="60"
                    r={RADIUS}
                    fill="none"
                    stroke={WORKOUT_KIND_COLORS[segment.kind]}
                    strokeWidth={STROKE_WIDTH}
                    strokeDasharray={`${visible} ${CIRCUMFERENCE - visible}`}
                    strokeDashoffset={-segment.start * CIRCUMFERENCE}
                    transform="rotate(-90 60 60)"
                    className="workout-donut-segment"
                  />
                )
              })}
            </svg>
            <div className="workout-donut-center" aria-hidden="true">
              <strong>{total}</strong>
              <span>{workoutCountWord(total)}</span>
            </div>
          </div>
          <ul
            className="workout-donut-legend"
            aria-label="Виды тренировок"
          >
            {kinds.map((item) => (
              <li key={item.kind}>
                <span
                  className="workout-donut-dot"
                  style={{
                    backgroundColor: WORKOUT_KIND_COLORS[item.kind],
                  }}
                  aria-hidden="true"
                />
                <span className="workout-donut-name">
                  {workoutKindLabel(item.kind)}
                </span>
                <span
                  className="workout-donut-count"
                  title={workoutCountLabel(item.workouts_count)}
                >
                  {item.workouts_count}
                </span>
                <span className="workout-donut-share">
                  {formatShare(item.workouts_count, total)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
