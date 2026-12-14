export type Place = { label: string; lat: number; lon: number }

export type Checkpoint = {
  mile: number
  lat: number
  lon: number
  eta: number
  covers_mi: number
  risk: number
  risk_label: string
  drivers: string[]
  wind_mph: number
  gust_mph: number
  rain_in: number
  snow_in: number
  temp_f: number
}

export type MilesByLevel = {
  low: number
  moderate: number
  high: number
  severe: number
  no_travel: number
}

export type RouteOption = {
  id: string
  distance_mi: number
  duration_h: number
  arrival: number
  avg_risk: number
  worst: number
  worst_label: string
  miles_by_level: MilesByLevel
  /** [lat, lon, hours from departure] */
  path: [number, number, number][]
  checkpoints: Checkpoint[]
}

export type Plan = {
  departure: number
  load_lb: number
  interval_mi: number
  recommended: string
  reason: string
  ranking: string[]
  routes: RouteOption[]
  corridor: { cell_deg: number; points: [number, number][] }
}

export type HeatCell = {
  lat: number
  lon: number
  /** risk score x10, 0-40 */
  risk: number[]
  wind: number[]
  /** hundredths of an inch per hour */
  precip: number[]
}

export type Heatmap = { start: number; hours: number; cells: HeatCell[] }

export type PlanRequest = {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  interval_mi: number
}

export class ApiError extends Error {}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let resp: Response
  try {
    resp = await fetch(url, init)
  } catch {
    throw new ApiError('Could not reach the server. Check your connection.')
  }
  const body = await resp.json().catch(() => null)
  if (!resp.ok) throw new ApiError(errorMessage(body) ?? `Request failed (${resp.status})`)
  return body as T
}

function errorMessage(body: unknown): string | null {
  if (!body || typeof body !== 'object') return null
  const obj = body as Record<string, unknown>
  if (typeof obj.detail === 'string') return obj.detail
  // DRF field errors: { field: ["message"] }
  const first = Object.entries(obj)[0]
  if (!first) return null
  const [field, value] = first
  const msg = Array.isArray(value) ? value[0] : value
  return typeof msg === 'string' ? `${field.replace('_', ' ')}: ${msg}` : null
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export function searchPlaces(q: string, signal?: AbortSignal) {
  return request<{ results: Place[] }>(`/api/geocode?q=${encodeURIComponent(q)}`, { signal }).then(
    (r) => r.results,
  )
}

export function planTrip(body: PlanRequest) {
  return request<Plan>('/api/plan', json(body))
}

export function fetchHeatmap(points: [number, number][], start: string, load_lb: number) {
  return request<Heatmap>('/api/heatmap', json({ points, start, load_lb }))
}
