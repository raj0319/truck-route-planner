import type { Plan } from '../lib/api'
import { formatDateTime, formatDuration, formatMiles } from '../lib/format'
import { LEVELS, riskColor } from '../lib/risk'

type Props = {
  plan: Plan
  selectedId: string | null
  onSelect: (id: string) => void
}

export default function RouteList({ plan, selectedId, onSelect }: Props) {
  const fastest = Math.min(...plan.routes.map((r) => r.duration_h))

  return (
    <section className="routes">
      <div className="recommendation">
        <span className="eyebrow">Recommended</span>
        <strong>Route {plan.recommended}</strong>
        <p>{plan.reason}</p>
      </div>

      <ul className="route-cards">
        {plan.routes.map((route) => {
          const rank = plan.ranking.indexOf(route.id) + 1
          const extra = route.duration_h - fastest
          return (
            <li key={route.id}>
              <button
                type="button"
                className={`route-card${route.id === selectedId ? ' selected' : ''}`}
                onClick={() => onSelect(route.id)}
                aria-pressed={route.id === selectedId}
              >
                <div className="route-card-top">
                  <span className="route-name">Route {route.id}</span>
                  {route.id === plan.recommended ? (
                    <span className="badge best">Best</span>
                  ) : (
                    <span className="badge">#{rank}</span>
                  )}
                  <span className="worst" style={{ color: riskColor(route.worst) }}>
                    Worst: {route.worst_label}
                  </span>
                </div>
                <div className="route-stats">
                  <span>{formatMiles(route.distance_mi)}</span>
                  <span>
                    {formatDuration(route.duration_h)}
                    {extra > 0.05 && <em> +{formatDuration(extra)}</em>}
                  </span>
                  <span>Arrive {formatDateTime(route.arrival)}</span>
                </div>
                <RiskBar route={route.miles_by_level} total={route.distance_mi} />
                <div className="route-risk-miles">
                  {LEVELS.slice(2).map((l) => (
                    <span key={l.key}>
                      {l.label}: <b>{Math.round(route.miles_by_level[l.key])} mi</b>
                    </span>
                  ))}
                  <span>
                    Avg risk: <b>{route.avg_risk.toFixed(2)}</b>
                  </span>
                </div>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function RiskBar({ route, total }: { route: Plan['routes'][number]['miles_by_level']; total: number }) {
  return (
    <div className="risk-bar" aria-label="Miles by risk level">
      {LEVELS.map((l) =>
        route[l.key] > 0 ? (
          <span
            key={l.key}
            style={{ width: `${(route[l.key] / total) * 100}%`, background: l.color }}
            title={`${l.label}: ${Math.round(route[l.key])} mi`}
          />
        ) : null,
      )}
    </div>
  )
}
