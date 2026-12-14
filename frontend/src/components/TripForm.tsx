import { useState } from 'react'
import type { Place, PlanRequest } from '../lib/api'
import { nextHour, toLocalInput } from '../lib/format'
import PlaceInput from './PlaceInput'

const INTERVALS = [10, 25, 50] as const

type Props = {
  loading: boolean
  onSubmit: (req: PlanRequest) => void
}

export default function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(() => toLocalInput(nextHour()))
  const [load, setLoad] = useState('40000')
  const [spacing, setSpacing] = useState<number>(25)
  const [error, setError] = useState<string | null>(null)

  const loadLb = Number(load)
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!origin || !destination) return setError('Pick an origin and destination from the suggestions.')
    if (!departure) return setError('Choose a departure time.')
    if (!Number.isFinite(loadLb) || loadLb < 0 || loadLb > 80000) {
      return setError('Load weight must be between 0 and 80,000 lb.')
    }
    setError(null)
    onSubmit({
      origin,
      destination,
      departure: new Date(departure).toISOString(),
      load_lb: Math.round(loadLb),
      interval_mi: spacing,
    })
  }

  const swap = () => {
    setOrigin(destination)
    setDestination(origin)
  }

  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <div className="place-pair">
        <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="e.g. Chicago, IL" />
        <button type="button" className="swap" onClick={swap} disabled={!origin || !destination} title="Swap origin and destination" aria-label="Swap origin and destination">
          ⇅
        </button>
        <PlaceInput label="Destination" value={destination} onChange={setDestination} placeholder="e.g. Denver, CO" />
      </div>

      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input id="departure" type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} />
        </div>
        <div className="field load-field">
          <label htmlFor="load">Load weight</label>
          <div className="suffix-input">
            <input
              id="load"
              type="number"
              inputMode="numeric"
              min={0}
              max={80000}
              step={500}
              value={load}
              onChange={(e) => setLoad(e.target.value)}
            />
            <span>lb</span>
          </div>
        </div>
      </div>

      <div className="field">
        <span className="label">Weather checkpoints every</span>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint spacing">
          {INTERVALS.map((mi) => (
            <button
              key={mi}
              type="button"
              role="radio"
              aria-checked={spacing === mi}
              className={spacing === mi ? 'on' : undefined}
              onClick={() => setSpacing(mi)}
            >
              {mi} mi
            </button>
          ))}
        </div>
      </div>

      {error && <p className="form-error">{error}</p>}
      <button className="primary" type="submit" disabled={loading}>
        {loading ? 'Planning…' : 'Plan routes'}
      </button>
    </form>
  )
}
