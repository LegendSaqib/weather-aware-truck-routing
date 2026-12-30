import { formatDateTime, formatDuration, formatMiles, routeName } from '../lib/format.js'
import { RISK_LEVELS } from '../lib/risk.js'
import RiskBadge from './RiskBadge.jsx'

/** Share of the route at each risk level. */
function RiskBar({ route }) {
  const present = RISK_LEVELS.map((level, i) => ({ ...level, miles: route.miles_by_risk[i] }))
    .filter((level) => level.miles > 0)
  return (
    <>
      <div className="risk-bar" aria-hidden="true">
        {present.map(({ label, color, miles }) => (
          <span key={label} style={{ background: color, flexGrow: miles }} />
        ))}
      </div>
      <p className="risk-miles">
        {present.map(({ label, miles }) => `${label} ${formatMiles(miles)}`).join(', ')}
      </p>
    </>
  )
}

export default function RouteList({ plan, selectedId, onSelect }) {
  const { route_id: recommendedId, reason } = plan.recommendation
  return (
    <section aria-label="Routes">
      <p className={`verdict ${recommendedId === null ? 'blocked' : ''}`} role="status">
        <strong>{recommendedId === null ? 'Do not depart as planned.' : `Take ${routeName(plan.routes[0])}.`}</strong>{' '}
        {reason}
      </p>
      {!plan.truck_times && (
        <p className="notice">
          <strong>These are car driving times.</strong> A truck will usually arrive later and may meet
          different weather. Truck limits on these roads were not checked.
        </p>
      )}
      {!plan.has_all_routes && (
        <p className="field-note">Fewer than three distinct routes exist for this trip.</p>
      )}
      <ol className="routes">
        {plan.routes.map((route) => (
          <li key={route.id}>
            <button
              type="button"
              className="route"
              aria-pressed={route.id === selectedId}
              onClick={() => onSelect(route.id)}
            >
              <span className="route-head">
                <span className="route-rank">{route.rank}</span>
                <span className="route-name">{routeName(route)}</span>
                {route.id === recommendedId && <span className="tag">Recommended</span>}
              </span>
              <span className="route-facts">
                <b>{formatDuration(route.duration_seconds)}</b>
                <span>{formatMiles(route.distance_miles)}</span>
                <span>Arrives {formatDateTime(route.arrival)}</span>
              </span>
              <RiskBar route={route} />
              <span className="route-facts">
                <span className="worst">Worst <RiskBadge level={route.worst_risk} /></span>
                <span>Average risk {route.average_risk.toFixed(2)} of 4</span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
