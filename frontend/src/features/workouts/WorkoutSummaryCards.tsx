import type { ReactNode } from 'react'
import {
  buildSparkline,
  formatSummaryCalories,
  formatSummaryCount,
  formatSummaryDistance,
  formatSummaryDuration,
  type SummaryCardValue,
} from './workoutStats'
import type { WorkoutSummary } from './types'

interface MetricCard {
  id: string
  label: string
  accent: 'blue' | 'amber' | 'rose' | 'violet'
  icon: ReactNode
  value: SummaryCardValue
  series: number[]
}

function ActivityIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M3 12h3l2.5-6 4 12 2.5-6H21" />
    </svg>
  )
}

function RouteIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M12 21s7-5.2 7-11a7 7 0 1 0-14 0c0 5.8 7 11 7 11Z" />
      <circle cx="12" cy="10" r="2.5" />
    </svg>
  )
}

function FlameIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M12 22c4 0 7-2.7 7-7 0-3.5-2.3-6.4-4.2-8.6C13.6 5 12.6 3.2 12.2 2c-.3 3.4-2.8 5.1-4.2 7.3C6.3 11.5 5 13.2 5 15.6 5 19 8 22 12 22Z" />
      <path d="M12 18.5c1.7 0 3-1.2 3-3.1 0-1.4-.8-2.5-1.9-3.5-.5 1.2-1.3 1.7-2.1 2.5-.8.7-1 1.4-1 2.1 0 1.2 1 2 2 2Z" />
    </svg>
  )
}

function ClockIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  )
}

function Sparkline({ values, label }: { values: number[]; label: string }) {
  const geometry = buildSparkline(values, 200, 38, 4)
  return (
    <svg
      className="workout-sparkline"
      viewBox="0 0 200 38"
      role="img"
      aria-label={`${label} за 6 месяцев: ${values.join(', ')}`}
      preserveAspectRatio="none"
    >
      <title>Динамика за 6 месяцев</title>
      {geometry.area ? (
        <path d={geometry.area} className="workout-sparkline-area" />
      ) : null}
      {geometry.line ? (
        <path d={geometry.line} className="workout-sparkline-line" />
      ) : null}
      {geometry.last ? (
        <circle
          cx={geometry.last.x}
          cy={geometry.last.y}
          r="2.4"
          className="workout-sparkline-dot"
        />
      ) : null}
    </svg>
  )
}

export function WorkoutSummaryCards({
  summary,
}: {
  summary: WorkoutSummary
}) {
  const cards: MetricCard[] = [
    {
      id: 'workouts',
      label: 'Тренировок',
      accent: 'blue',
      icon: <ActivityIcon />,
      value: formatSummaryCount(summary.totals.workouts_count),
      series: summary.monthly.map((item) => item.workouts_count),
    },
    {
      id: 'distance',
      label: 'Дистанция',
      accent: 'amber',
      icon: <RouteIcon />,
      value: formatSummaryDistance(summary.totals.distance_km),
      series: summary.monthly.map((item) => item.distance_km),
    },
    {
      id: 'calories',
      label: 'Калории',
      accent: 'rose',
      icon: <FlameIcon />,
      value: formatSummaryCalories(summary.totals.calories),
      series: summary.monthly.map((item) => item.calories),
    },
    {
      id: 'duration',
      label: 'Время',
      accent: 'violet',
      icon: <ClockIcon />,
      value: formatSummaryDuration(summary.totals.duration_minutes),
      series: summary.monthly.map((item) => item.duration_minutes),
    },
  ]

  return (
    <section
      className="workout-metric-grid"
      aria-label="Сводка тренировок"
    >
      {cards.map((card) => (
        <article
          key={card.id}
          className={`workout-metric-card workout-metric-card--${card.accent}`}
        >
          <div className="workout-metric-head">
            <span className="workout-metric-icon">{card.icon}</span>
            <span className="workout-metric-label">{card.label}</span>
            <span className="workout-metric-period">всего</span>
          </div>
          <p className="workout-metric-value">
            {card.value.value}
            {card.value.unit ? (
              <span className="workout-metric-unit">{card.value.unit}</span>
            ) : null}
          </p>
          <Sparkline values={card.series} label={card.label} />
        </article>
      ))}
    </section>
  )
}
