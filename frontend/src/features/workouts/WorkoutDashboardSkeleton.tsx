export function WorkoutDashboardSkeleton() {
  return (
    <div
      className="workouts-dashboard workouts-dashboard--loading"
      role="status"
      aria-busy="true"
    >
      <span className="workout-sr-only">Загружаем сводку тренировок…</span>
      <div className="workout-metric-grid" aria-hidden="true">
        {['one', 'two', 'three', 'four'].map((key) => (
          <div
            key={key}
            className="workout-metric-card workout-metric-card--skeleton"
          >
            <span className="workout-skeleton-line workout-skeleton-line--short" />
            <span className="workout-skeleton-line workout-skeleton-line--value" />
            <span className="workout-skeleton-line" />
          </div>
        ))}
      </div>
      <div
        className="workout-panel workout-kind-panel workout-skeleton-panel"
        aria-hidden="true"
      >
        <span className="workout-skeleton-line workout-skeleton-line--short" />
        <span className="workout-skeleton-donut" />
      </div>
      <div
        className="workout-panel workout-monthly-panel workout-skeleton-panel"
        aria-hidden="true"
      >
        <span className="workout-skeleton-line workout-skeleton-line--short" />
        <div className="workout-skeleton-bars">
          {['one', 'two', 'three', 'four', 'five', 'six'].map(
            (key, index) => (
            <span
              key={key}
              className="workout-skeleton-bar"
              style={{ height: `${30 + (index % 3) * 22}%` }}
            />
            ),
          )}
        </div>
      </div>
      <div
        className="workout-panel workout-breakdown-panel workout-skeleton-panel"
        aria-hidden="true"
      >
        <span className="workout-skeleton-line workout-skeleton-line--short" />
        {['one', 'two', 'three', 'four'].map((key) => (
          <span
            key={key}
            className="workout-skeleton-line workout-skeleton-line--row"
          />
        ))}
      </div>
    </div>
  )
}
