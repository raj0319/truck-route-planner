import type { Checkpoint, RouteOption } from '../lib/api'
import { formatTime } from '../lib/format'
import { riskColor } from '../lib/risk'

type Props = {
  route: RouteOption
  onFocus: (cp: Checkpoint) => void
}

export default function CheckpointTable({ route, onFocus }: Props) {
  return (
    <section className="checkpoints">
      <h2>
        Route {route.id} checkpoints <span className="muted">({route.checkpoints.length})</span>
      </h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mile</th>
              <th>ETA</th>
              <th>Risk</th>
              <th title="Sustained wind, mph">Wind</th>
              <th title="Rain, in/hr">Rain</th>
              <th title="Snow, in/hr">Snow</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((cp, i) => (
              <tr key={i} onClick={() => onFocus(cp)} className={cp.risk >= 3 ? 'danger' : undefined}>
                <td>{Math.round(cp.mile)}</td>
                <td>{formatTime(cp.eta)}</td>
                <td>
                  <span className="risk-chip" style={{ background: riskColor(cp.risk) }}>
                    {cp.risk_label}
                  </span>
                </td>
                <td className={cp.drivers.includes('wind') ? 'driver' : undefined}>{Math.round(cp.wind_mph)}</td>
                <td className={cp.drivers.includes('rain') ? 'driver' : undefined}>{cp.rain_in.toFixed(2)}</td>
                <td className={cp.drivers.includes('snow') ? 'driver' : undefined}>{cp.snow_in.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
