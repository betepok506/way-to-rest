import { formatRating, formatShortDate } from './rankingFormat'
import type { RankingHistoryPoint } from './types'
import './rankings.css'

interface RatingChartProps {
  points: RankingHistoryPoint[]
  ariaLabel: string
}

const WIDTH = 640
const HEIGHT = 220
const PADDING = { top: 18, right: 18, bottom: 34, left: 54 }

export function RatingChart({ points, ariaLabel }: RatingChartProps) {
  if (points.length < 2) {
    return (
      <figure className="rating-chart">
        <div className="rating-chart-empty">
          Недостаточно данных для графика.
        </div>
      </figure>
    )
  }

  const times = points.map((point) => Date.parse(`${point.date}T00:00:00Z`))
  const values = points.map((point) => point.rating)
  const minTime = Math.min(...times)
  const maxTime = Math.max(...times)
  const minValue = Math.min(...values)
  const maxValue = Math.max(...values)
  const low = minValue === maxValue ? Math.max(0, minValue - 1) : minValue
  const high = minValue === maxValue ? maxValue + 1 : maxValue
  const spanX = maxTime - minTime || 1
  const spanY = high - low || 1
  const innerWidth = WIDTH - PADDING.left - PADDING.right
  const innerHeight = HEIGHT - PADDING.top - PADDING.bottom

  const toX = (time: number) =>
    PADDING.left + ((time - minTime) / spanX) * innerWidth
  const toY = (value: number) =>
    PADDING.top + innerHeight - ((value - low) / spanY) * innerHeight
  const path = points
    .map(
      (point, index) =>
        `${index === 0 ? 'M' : 'L'} ${toX(times[index]).toFixed(1)} ${toY(point.rating).toFixed(1)}`,
    )
    .join(' ')
  const middleIndex = Math.floor((points.length - 1) / 2)
  const xTicks = [0, middleIndex, points.length - 1]
  const yTicks = [low, low + (high - low) / 2, high]

  return (
    <figure className="rating-chart">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={ariaLabel}
        className="rating-chart-svg"
      >
        {yTicks.map((value) => (
          <g key={value}>
            <line
              x1={PADDING.left}
              x2={WIDTH - PADDING.right}
              y1={toY(value)}
              y2={toY(value)}
              className="rating-chart-grid"
            />
            <text
              x={PADDING.left - 10}
              y={toY(value) + 4}
              textAnchor="end"
              className="rating-chart-tick"
            >
              {formatRating(value)}
            </text>
          </g>
        ))}
        {xTicks.map((index) => (
          <text
            key={points[index].date}
            x={toX(times[index])}
            y={HEIGHT - 10}
            textAnchor={index === 0 ? 'start' : index === points.length - 1 ? 'end' : 'middle'}
            className="rating-chart-tick"
          >
            {formatShortDate(points[index].date)}
          </text>
        ))}
        <path
          d={path}
          className="rating-chart-line"
        />
      </svg>
    </figure>
  )
}
