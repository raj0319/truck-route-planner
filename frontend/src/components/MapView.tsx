import L from 'leaflet'
import { memo, useEffect, useMemo, useRef } from 'react'
import { CircleMarker, MapContainer, Marker, Pane, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import type { Checkpoint, Heatmap, Plan, RouteOption } from '../lib/api'
import { formatDateTime } from '../lib/format'
import { HeatCanvasLayer } from '../lib/heatCanvas'
import { riskColor, type HeatLayer } from '../lib/risk'

type Props = {
  plan: Plan | null
  selectedId: string | null
  onSelect: (id: string) => void
  heatmap: Heatmap | null
  heatLayer: HeatLayer
  hour: number
  focus: Checkpoint | null
}

const US_CENTER: L.LatLngTuple = [39.5, -98.35]

export default function MapView({ plan, selectedId, onSelect, heatmap, heatLayer, hour, focus }: Props) {
  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null

  return (
    <MapContainer center={US_CENTER} zoom={4} className="map" preferCanvas zoomControl={false}>
      <TileLayer
        attribution="Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ"
        url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
        maxZoom={16}
      />
      <TileLayer
        url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
        maxZoom={16}
        pane="shadowPane"
      />
      <ZoomControl />
      <HeatmapOverlay heatmap={heatmap} cellDeg={plan?.corridor.cell_deg ?? 0.25} layer={heatLayer} hour={hour} />
      {plan && <FitToPlan plan={plan} />}
      {focus && <FlyTo checkpoint={focus} />}
      {plan && <RouteLayers plan={plan} selectedId={selectedId} onSelect={onSelect} />}
      {plan && selected && heatmap && (
        <TruckMarker route={selected} departure={plan.departure} hourStart={heatmap.start} hour={hour} />
      )}
    </MapContainer>
  )
}

const toLatLngs = (route: RouteOption) => route.path.map(([lat, lon]) => [lat, lon] as L.LatLngTuple)

/** Everything that doesn't depend on the forecast hour, so slider moves skip it entirely. */
const RouteLayers = memo(function RouteLayers({
  plan,
  selectedId,
  onSelect,
}: {
  plan: Plan
  selectedId: string | null
  onSelect: (id: string) => void
}) {
  const lines = useMemo(() => new Map(plan.routes.map((r) => [r.id, toLatLngs(r)])), [plan])
  const selected = plan.routes.find((r) => r.id === selectedId)

  return (
    <>
      {plan.routes
        .filter((r) => r.id !== selectedId)
        .map((route) => (
          <Polyline
            key={route.id}
            positions={lines.get(route.id)!}
            pathOptions={{ color: '#5b6472', weight: 5, opacity: 0.45, dashArray: '2 9', lineCap: 'round' }}
            eventHandlers={{ click: () => onSelect(route.id) }}
          >
            <Tooltip sticky>Route {route.id}: click to inspect</Tooltip>
          </Polyline>
        ))}

      {selected && (
        <>
          <RiskColoredRoute route={selected} positions={lines.get(selected.id)!} />
          <Pane name="checkpoints" style={{ zIndex: 450 }}>
            {selected.checkpoints.map((cp, i) => (
              <CheckpointMarker key={i} checkpoint={cp} index={i} />
            ))}
          </Pane>
          <EndpointMarkers route={selected} />
        </>
      )}
    </>
  )
})

function ZoomControl() {
  const map = useMap()
  useEffect(() => {
    const control = L.control.zoom({ position: 'topright' }).addTo(map)
    return () => {
      control.remove()
    }
  }, [map])
  return null
}

type OverlayProps = { heatmap: Heatmap | null; cellDeg: number; layer: HeatLayer; hour: number }

function HeatmapOverlay({ heatmap, cellDeg, layer, hour }: OverlayProps) {
  const map = useMap()
  const ref = useRef<HeatCanvasLayer | null>(null)

  useEffect(() => {
    const overlay = new HeatCanvasLayer().addTo(map)
    ref.current = overlay
    return () => {
      overlay.remove()
      ref.current = null
    }
  }, [map])

  useEffect(() => ref.current?.setCells(heatmap?.cells ?? [], cellDeg), [heatmap, cellDeg])
  useEffect(() => ref.current?.setKind(layer), [layer])
  useEffect(() => ref.current?.setHour(hour), [hour])
  return null
}

function FitToPlan({ plan }: { plan: Plan }) {
  const map = useMap()
  useEffect(() => {
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => r.path.map(([lat, lon]) => [lat, lon] as L.LatLngTuple)))
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40] })
  }, [plan, map])
  return null
}

function FlyTo({ checkpoint }: { checkpoint: Checkpoint }) {
  const map = useMap()
  useEffect(() => {
    map.flyTo([checkpoint.lat, checkpoint.lon], Math.max(map.getZoom(), 8), { duration: 0.6 })
  }, [checkpoint, map])
  return null
}

/** The selected route drawn in pieces, each coloured by the checkpoint that covers it. */
function RiskColoredRoute({ route, positions }: { route: RouteOption; positions: L.LatLngTuple[] }) {
  const pieces = useMemo(() => splitByCheckpoint(route), [route])
  return (
    <>
      <Polyline
        positions={positions}
        pathOptions={{ color: '#1d2733', weight: 9, opacity: 0.85, lineCap: 'round', lineJoin: 'round' }}
        interactive={false}
      />
      {pieces.map((piece, i) => (
        <Polyline
          key={i}
          positions={piece.points}
          pathOptions={{ color: riskColor(piece.level), weight: 5, opacity: 1, lineCap: 'round', lineJoin: 'round' }}
          interactive={false}
        />
      ))}
    </>
  )
}

function splitByCheckpoint(route: RouteOption) {
  const cps = route.checkpoints
  if (!cps.length) return []
  const start = cps[0].eta
  // A checkpoint covers the road from halfway-after the previous one to halfway-before the next.
  const bounds = cps.slice(1).map((cp, i) => ((cps[i].eta + cp.eta) / 2 - start) / 3600)

  const pieces: { level: number; points: L.LatLngTuple[] }[] = []
  let cpIndex = 0
  for (const [lat, lon, hours] of route.path) {
    while (cpIndex < bounds.length && hours > bounds[cpIndex]) cpIndex++
    const level = cps[cpIndex].risk
    const last = pieces[pieces.length - 1]
    if (last && last.level === level) {
      last.points.push([lat, lon])
    } else {
      // Start the new piece from the previous point so there's no gap in the line.
      const prev = last?.points[last.points.length - 1]
      pieces.push({ level, points: prev ? [prev, [lat, lon]] : [[lat, lon]] })
    }
  }
  return pieces
}

function CheckpointMarker({ checkpoint: cp, index }: { checkpoint: Checkpoint; index: number }) {
  const color = riskColor(cp.risk)
  return (
    <CircleMarker
      center={[cp.lat, cp.lon]}
      radius={cp.risk >= 2 ? 7 : 5}
      pathOptions={{ color: '#fff', weight: 2, fillColor: color, fillOpacity: 1 }}
    >
      {/* Explicit pane: inside the checkpoints pane the popup would sit under the map labels. */}
      <Popup pane="popupPane">
        <div className="cp-popup">
          <div className="cp-popup-head">
            <strong>Checkpoint {index + 1}</strong>
            <span className="risk-chip" style={{ background: color }}>{cp.risk_label}</span>
          </div>
          <div>Mile {Math.round(cp.mile)} · ETA {formatDateTime(cp.eta)}</div>
          <table>
            <tbody>
              <tr><td>Wind</td><td>{cp.wind_mph} mph (gusts {cp.gust_mph})</td></tr>
              <tr><td>Rain</td><td>{cp.rain_in.toFixed(2)} in/hr</td></tr>
              <tr><td>Snow</td><td>{cp.snow_in.toFixed(2)} in/hr</td></tr>
              <tr><td>Temp</td><td>{cp.temp_f}°F</td></tr>
            </tbody>
          </table>
          {cp.drivers.length > 0 && <div className="cp-popup-note">Driven by {cp.drivers.join(' + ')}</div>}
        </div>
      </Popup>
    </CircleMarker>
  )
}

const truckIcon = L.divIcon({
  className: 'truck-icon',
  html: '<div class="truck-dot"><svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M3 6h11v9H3zM14 9h4l3 3v3h-7zM6.5 18.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zm11 0a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z"/></svg></div>',
  iconSize: [28, 28],
  iconAnchor: [14, 14],
})

function TruckMarker({ route, departure, hourStart, hour }: { route: RouteOption; departure: number; hourStart: number; hour: number }) {
  const hoursIn = (hourStart + hour * 3600 - departure) / 3600
  const position = positionAt(route, hoursIn)
  if (!position) return null
  return (
    <Marker position={position} icon={truckIcon} interactive={false} zIndexOffset={1000} />
  )
}

function positionAt(route: RouteOption, hours: number): L.LatLngTuple | null {
  const path = route.path
  if (hours < 0 || !path.length) return null
  if (hours >= path[path.length - 1][2]) return [path[path.length - 1][0], path[path.length - 1][1]]
  let lo = 0
  let hi = path.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (path[mid][2] <= hours) lo = mid
    else hi = mid
  }
  const [lat0, lon0, h0] = path[lo]
  const [lat1, lon1, h1] = path[hi]
  const t = h1 === h0 ? 0 : (hours - h0) / (h1 - h0)
  return [lat0 + (lat1 - lat0) * t, lon0 + (lon1 - lon0) * t]
}

function EndpointMarkers({ route }: { route: RouteOption }) {
  const first = route.path[0]
  const last = route.path[route.path.length - 1]
  return (
    <>
      <CircleMarker center={[first[0], first[1]]} radius={8} pathOptions={{ color: '#1d2733', weight: 3, fillColor: '#fff', fillOpacity: 1 }}>
        <Tooltip direction="top">Origin</Tooltip>
      </CircleMarker>
      <CircleMarker center={[last[0], last[1]]} radius={8} pathOptions={{ color: '#fff', weight: 3, fillColor: '#1d2733', fillOpacity: 1 }}>
        <Tooltip direction="top">Destination</Tooltip>
      </CircleMarker>
    </>
  )
}
