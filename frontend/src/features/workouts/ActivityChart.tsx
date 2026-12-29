import type { ChartPoint } from './workoutSeries'

interface ActivityChartProps {
  title: string
  unit: string
  points: ChartPoint[]
  xLabel: string
  color: string
  ariaLabel: string
}

const WIDTH = 640
const HEIGHT = 220
const PADDING = { top: 18, right: 18, bottom: 38, left: 52 }

function formatAxisValue(value: number): string {
  return new Intl.NumberFormat('ru-RU', {
    maximumFractionDigits: 1,
  }).format(value)
}

export function ActivityChart({
  title,
  unit,
  points,
  xLabel,
  color,
  ariaLabel,
}: ActivityChartProps) {
  if (points.length < 2) {
    return (
      <figure className="workout-chart">
        <figcaption>{title}</figcaption>
        <div className="workout-chart-empty">
          Недостаточно данных для графика.
        </div>
      </figure>
    )
  }

  const xs = points.map((point) => point.x)
  const ys = points.map((point) => point.y)
  const minX = Math.min(...xs)
  const maxX = Math.max(...xs)
  const minY = Math.min(...ys)
  const maxY = Math.max(...ys)
  const spanX = maxX - minX || 1
  const spanY = maxY - minY || 1
  const innerWidth = WIDTH - PADDING.left - PADDING.right
  const innerHeight = HEIGHT - PADDING.top - PADDING.bottom
  const toX = (value: number) =>
    PADDING.left + ((value - minX) / spanX) * innerWidth
  const toY = (value: number) =>
    PADDING.top + innerHeight - ((value - minY) / spanY) * innerHeight
  const path = points
    .map(
      (point, index) =>
        `${index === 0 ? 'M' : 'L'} ${toX(point.x).toFixed(1)} ${toY(point.y).toFixed(1)}`,
    )
    .join(' ')
  const xTicks = [minX, minX + spanX / 2, maxX]
  const yTicks = [minY, minY + spanY / 2, maxY]

  return (
    <figure className="workout-chart">
      <figcaption>{title}</figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={ariaLabel}
        className="workout-chart-svg"
      >
        <line
          x1={PADDING.left}
          y1={PADDING.top + innerHeight}
          x2={WIDTH - PADDING.right}
          y2={PADDING.top + innerHeight}
          className="workout-chart-axis"
        />
        <line
          x1={PADDING.left}
          y1={PADDING.top}
          x2={PADDING.left}
          y2={PADDING.top + innerHeight}
          className="workout-chart-axis"
        />
        {yTicks.map((tick) => (
          <text
            key={`y-${tick}`}
            x={PADDING.left - 8}
            y={toY(tick) + 4}
            textAnchor="end"
            className="workout-chart-tick"
          >
            {formatAxisValue(tick)}
          </text>
        ))}
        {xTicks.map((tick, index) => (
          <text
            key={`x-${tick}-${index}`}
            x={toX(tick)}
            y={HEIGHT - 12}
            textAnchor={index === 0 ? 'start' : index === 2 ? 'end' : 'middle'}
            className="workout-chart-tick"
          >
            {formatAxisValue(tick)}
          </text>
        ))}
        <path
          d={path}
          fill="none"
          stroke={color}
          strokeWidth={2.5}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        <text
          x={PADDING.left + innerWidth / 2}
          y={HEIGHT - 2}
          textAnchor="middle"
          className="workout-chart-label"
        >
          {xLabel}
        </text>
        <text
          x={12}
          y={PADDING.top + innerHeight / 2}
          textAnchor="middle"
          transform={`rotate(-90 12 ${PADDING.top + innerHeight / 2})`}
          className="workout-chart-label"
        >
          {unit}
        </text>
      </svg>
    </figure>
  )
}
