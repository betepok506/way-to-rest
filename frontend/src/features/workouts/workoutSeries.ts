import type { WorkoutSamples } from './types'

export type SampleChannel = Exclude<keyof WorkoutSamples, 'time_s'>

export interface ChartPoint {
  x: number
  y: number
}

export interface ChartSeries {
  points: ChartPoint[]
  xLabel: string
}

function channelHasData(values: (number | null)[] | undefined): boolean {
  return values !== undefined && values.some((value) => value !== null)
}

export function buildChartSeries(
  samples: WorkoutSamples,
  channel: SampleChannel,
): ChartSeries {
  const time = samples.time_s ?? []
  const distance = samples.distance_m
  const values = samples[channel] ?? []
  const useDistance = channelHasData(distance)
  const length = Math.min(
    time.length,
    values.length,
    useDistance ? (distance?.length ?? 0) : time.length,
  )
  const points: ChartPoint[] = []
  for (let index = 0; index < length; index += 1) {
    const value = values[index]
    if (value === null || value === undefined) {
      continue
    }
    const rawX = useDistance ? distance?.[index] : time[index]
    if (rawX === null || rawX === undefined) {
      continue
    }
    points.push({
      x: useDistance ? rawX / 1000 : rawX / 60,
      y: value,
    })
  }
  return {
    points,
    xLabel: useDistance ? 'Дистанция, км' : 'Время, мин',
  }
}
