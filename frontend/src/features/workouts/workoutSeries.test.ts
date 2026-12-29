import { describe, expect, it } from 'vitest'
import { buildChartSeries } from './workoutSeries'

describe('buildChartSeries', () => {
  it('строит точки по дистанции, если она есть', () => {
    const series = buildChartSeries(
      {
        time_s: [0, 10, 20],
        distance_m: [0, 500, 1000],
        elevation_m: [100, null, 120],
      },
      'elevation_m',
    )
    expect(series.xLabel).toBe('Дистанция, км')
    expect(series.points).toEqual([
      { x: 0, y: 100 },
      { x: 1, y: 120 },
    ])
  })

  it('переходит на время, если дистанции нет', () => {
    const series = buildChartSeries(
      {
        time_s: [0, 60, 120],
        heart_rate: [140, 150, 160],
      },
      'heart_rate',
    )
    expect(series.xLabel).toBe('Время, мин')
    expect(series.points).toEqual([
      { x: 0, y: 140 },
      { x: 1, y: 150 },
      { x: 2, y: 160 },
    ])
  })
})
