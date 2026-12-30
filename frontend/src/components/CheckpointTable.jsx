import { formatDateTime, formatPrecipitation, formatWind } from '../lib/format.js'
import RiskBadge from './RiskBadge.jsx'

export default function CheckpointTable({ route, onFocus }) {
  return (
    <section aria-label="Checkpoints">
      <h2>Checkpoints on route {route.rank}</h2>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th className="number">Mile</th>
              <th>ETA</th>
              <th>Risk</th>
              <th className="number">Wind<small>mph</small></th>
              <th className="number">Rain<small>in/hr</small></th>
              <th className="number">Snow<small>in/hr</small></th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((point, index) => (
              <tr key={point.mile} onClick={() => onFocus({ routeId: route.id, index })}>
                <td className="number">
                  <button type="button" className="link" aria-label={`Show mile ${Math.round(point.mile)} on the map`}>
                    {Math.round(point.mile)}
                  </button>
                </td>
                <td>{formatDateTime(point.eta)}</td>
                <td><RiskBadge level={point.risk} /></td>
                <td className="number">{formatWind(point.wind_mph)}</td>
                <td className="number">{formatPrecipitation(point.rain_in_hr)}</td>
                <td className="number">{formatPrecipitation(point.snow_in_hr)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
