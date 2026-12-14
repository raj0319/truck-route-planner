import type { MilesByLevel } from './api'

export const LEVELS = [
  { key: 'low', label: 'Low', color: '#2f9e5e' },
  { key: 'moderate', label: 'Moderate', color: '#e2b007' },
  { key: 'high', label: 'High', color: '#ef7d1a' },
  { key: 'severe', label: 'Severe', color: '#d7392e' },
  { key: 'no_travel', label: 'No Travel', color: '#7a1fa2' },
] as const satisfies readonly { key: keyof MilesByLevel; label: string; color: string }[]

export const riskColor = (level: number) => LEVELS[Math.min(Math.max(level, 0), 4)].color

export type HeatLayer = 'risk' | 'wind' | 'precip'

type Stop = [value: number, rgb: [number, number, number]]

const hex = (h: string): [number, number, number] => [
  parseInt(h.slice(1, 3), 16),
  parseInt(h.slice(3, 5), 16),
  parseInt(h.slice(5, 7), 16),
]

// Each scale lines up with the brief's thresholds so colours mean the same thing everywhere.
export const SCALES: Record<HeatLayer, { stops: Stop[]; unit: string; ticks: number[] }> = {
  risk: {
    // score x10: 0-9 Low, 10-19 Moderate, ...
    stops: [
      [0, hex('#2f9e5e')],
      [10, hex('#e2b007')],
      [20, hex('#ef7d1a')],
      [30, hex('#d7392e')],
      [40, hex('#7a1fa2')],
    ],
    unit: '',
    ticks: [],
  },
  wind: {
    stops: [
      [0, hex('#c9e6f2')],
      [15, hex('#5fb0d6')],
      [25, hex('#e2b007')],
      [35, hex('#ef7d1a')],
      [45, hex('#d7392e')],
      [55, hex('#7a1fa2')],
    ],
    unit: 'mph',
    ticks: [0, 25, 35, 45, 55],
  },
  precip: {
    stops: [
      [0, hex('#d6ecf7')],
      [10, hex('#5aa7e0')],
      [25, hex('#2160c4')],
      [50, hex('#4b2aa8')],
      [100, hex('#b0187d')],
    ],
    unit: 'in/hr',
    ticks: [0, 10, 25, 50, 100],
  },
}

export function scaleColor(layer: HeatLayer, value: number): [number, number, number] {
  const stops = SCALES[layer].stops
  if (value <= stops[0][0]) return stops[0][1]
  for (let i = 1; i < stops.length; i++) {
    const [v1, c1] = stops[i]
    if (value <= v1) {
      const [v0, c0] = stops[i - 1]
      const t = (value - v0) / (v1 - v0)
      return [0, 1, 2].map((k) => Math.round(c0[k] + (c1[k] - c0[k]) * t)) as [number, number, number]
    }
  }
  return stops[stops.length - 1][1]
}

/** How strongly a cell shows. Calm weather fades out so the trouble spots stand out. */
export function scaleAlpha(layer: HeatLayer, value: number): number {
  const max = SCALES[layer].stops[SCALES[layer].stops.length - 1][0]
  const t = Math.min(value / max, 1)
  return 0.12 + 0.6 * Math.sqrt(t)
}
