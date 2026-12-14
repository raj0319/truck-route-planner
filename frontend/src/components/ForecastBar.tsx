import { useEffect } from 'react'
import { formatDateTime } from '../lib/format'
import { LEVELS, SCALES, scaleColor, type HeatLayer } from '../lib/risk'

type Props = {
  start: number
  hours: number
  hour: number
  onHour: (h: number) => void
  layer: HeatLayer
  onLayer: (l: HeatLayer) => void
  playing: boolean
  onPlaying: (p: boolean) => void
  loading: boolean
}

const LAYERS: { key: HeatLayer; label: string }[] = [
  { key: 'risk', label: 'Risk' },
  { key: 'wind', label: 'Wind' },
  { key: 'precip', label: 'Rain + snow' },
]

const PLAY_STEP_MS = 350

export default function ForecastBar(props: Props) {
  const { start, hours, hour, onHour, layer, onLayer, playing, onPlaying, loading } = props

  useEffect(() => {
    if (!playing) return
    const timer = window.setInterval(() => onHour(hour >= hours ? 0 : hour + 1), PLAY_STEP_MS)
    return () => window.clearInterval(timer)
  }, [playing, hour, hours, onHour])

  return (
    <div className="forecast-bar">
      <div className="forecast-top">
        <button
          type="button"
          className="play"
          onClick={() => onPlaying(!playing)}
          aria-label={playing ? 'Pause forecast' : 'Play forecast'}
          disabled={loading}
        >
          {playing ? '❚❚' : '▶'}
        </button>
        <div className="forecast-time">
          <strong>{formatDateTime(start + hour * 3600)}</strong>
          <span className="muted">+{hour}h from departure</span>
        </div>
        <div className="layer-toggle" role="radiogroup" aria-label="Heatmap layer">
          {LAYERS.map((l) => (
            <button
              key={l.key}
              type="button"
              role="radio"
              aria-checked={layer === l.key}
              className={layer === l.key ? 'on' : undefined}
              onClick={() => onLayer(l.key)}
            >
              {l.label}
            </button>
          ))}
        </div>
      </div>
      <input
        type="range"
        min={0}
        max={hours}
        step={1}
        value={hour}
        disabled={loading}
        onChange={(e) => {
          onPlaying(false)
          onHour(Number(e.target.value))
        }}
        aria-label="Forecast hour"
      />
      <div className="slider-ticks" aria-hidden>
        {[0, 12, 24, 36, 48].map((t) => (
          <span key={t}>{t}h</span>
        ))}
      </div>
      <Legend layer={layer} />
      {loading && <div className="forecast-loading">Loading corridor forecast…</div>}
    </div>
  )
}

function Legend({ layer }: { layer: HeatLayer }) {
  if (layer === 'risk') {
    return (
      <div className="legend">
        {LEVELS.map((l) => (
          <span key={l.key}>
            <i style={{ background: l.color }} />
            {l.label}
          </span>
        ))}
      </div>
    )
  }
  const scale = SCALES[layer]
  const max = scale.stops[scale.stops.length - 1][0]
  const gradient = Array.from({ length: 11 }, (_, i) => {
    const [r, g, b] = scaleColor(layer, (max * i) / 10)
    return `rgb(${r},${g},${b}) ${i * 10}%`
  }).join(', ')
  const label = (v: number) => (layer === 'precip' ? (v / 100).toFixed(2) : String(v))
  return (
    <div className="legend gradient">
      <div className="gradient-scale">
        <div className="gradient-bar" style={{ background: `linear-gradient(90deg, ${gradient})` }} />
        <div className="gradient-ticks">
          {scale.ticks.map((t) => (
            <span key={t} style={{ left: `${(t / max) * 100}%` }}>
              {label(t)}
            </span>
          ))}
        </div>
      </div>
      <span className="unit">{scale.unit}</span>
    </div>
  )
}
