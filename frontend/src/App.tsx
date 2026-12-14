import { useCallback, useRef, useState } from 'react'
import CheckpointTable from './components/CheckpointTable'
import ForecastBar from './components/ForecastBar'
import MapView from './components/MapView'
import RouteList from './components/RouteList'
import TripForm from './components/TripForm'
import { fetchHeatmap, planTrip, type Checkpoint, type Heatmap, type Plan, type PlanRequest } from './lib/api'
import { formatLoad } from './lib/format'
import type { HeatLayer } from './lib/risk'

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null)
  const [heatLoading, setHeatLoading] = useState(false)
  const [hour, setHour] = useState(0)
  const [layer, setLayer] = useState<HeatLayer>('risk')
  const [playing, setPlaying] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [focus, setFocus] = useState<Checkpoint | null>(null)
  // Ignore responses from an older request if the user re-planned in the meantime.
  const requestId = useRef(0)

  const submit = async (req: PlanRequest) => {
    const id = ++requestId.current
    setLoading(true)
    setError(null)
    setPlaying(false)
    try {
      const result = await planTrip(req)
      if (id !== requestId.current) return
      setPlan(result)
      setSelectedId(result.recommended)
      setFocus(null)
      setHour(0)
      setHeatmap(null)
      loadHeatmap(id, result, req.departure)
    } catch (e) {
      if (id === requestId.current) setError((e as Error).message)
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }

  const loadHeatmap = async (id: number, result: Plan, departure: string) => {
    setHeatLoading(true)
    try {
      const data = await fetchHeatmap(result.corridor.points, departure, result.load_lb)
      if (id === requestId.current) setHeatmap(data)
    } catch (e) {
      if (id === requestId.current) setError(`Heatmap: ${(e as Error).message}`)
    } finally {
      if (id === requestId.current) setHeatLoading(false)
    }
  }

  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null
  const onHour = useCallback((h: number) => setHour(h), [])

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <h1>Truck Weather Router</h1>
          <p>Compare routes by forecast weather risk at the time you'll actually be there.</p>
        </header>

        <TripForm loading={loading} onSubmit={submit} />
        {error && (
          <div className="alert" role="alert">
            {error}
          </div>
        )}

        {plan && (
          <>
            <div className="plan-meta muted">
              {formatLoad(plan.load_lb)} · checkpoints every {plan.interval_mi} mi · times in your local zone
            </div>
            <RouteList plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
            {selected && <CheckpointTable route={selected} onFocus={setFocus} />}
          </>
        )}
      </aside>

      <main className="map-area">
        <MapView
          plan={plan}
          selectedId={selectedId}
          onSelect={setSelectedId}
          heatmap={heatmap}
          heatLayer={layer}
          hour={hour}
          focus={focus}
        />
        {!plan && !loading && (
          <div className="map-hint">Enter a trip to compare three routes and their weather.</div>
        )}
        {loading && <div className="map-hint">Finding routes and pulling forecasts…</div>}
        {plan && (
          <ForecastBar
            start={heatmap?.start ?? plan.departure}
            hours={heatmap?.hours ?? 48}
            hour={hour}
            onHour={onHour}
            layer={layer}
            onLayer={setLayer}
            playing={playing}
            onPlaying={setPlaying}
            loading={heatLoading}
          />
        )}
      </main>
    </div>
  )
}
