import { useSyncExternalStore } from 'react'
import { LAST_HOUR } from '../lib/clock.js'
import { formatDateTime } from '../lib/format.js'
import { RISK_LEVELS } from '../lib/risk.js'

const HOUR = 3_600_000
const TICKS = [0, 12, 24, 36, 48]
const LAYERS = [
  { id: 'risk', label: 'Risk' },
  { id: 'wind', label: 'Wind', unit: 'mph' },
  { id: 'rain', label: 'Rain', unit: 'in/hr' },
  { id: 'snow', label: 'Snow', unit: 'in/hr' },
]

/** Weather risk the truck meets, laid out along the same 48 hours as the slider. */
function TripStrip({ route, departure }) {
  const start = new Date(departure).getTime()
  const hours = route.checkpoints.map((point) => (new Date(point.eta).getTime() - start) / HOUR)
  const position = (hour) => (Math.min(hour, LAST_HOUR) / LAST_HOUR) * 100
  return (
    <div className="trip-strip" aria-hidden="true">
      {route.checkpoints.map((point, i) => {
        const from = position(i ? (hours[i - 1] + hours[i]) / 2 : 0)
        const to = position(i < hours.length - 1 ? (hours[i] + hours[i + 1]) / 2 : hours[i])
        return (
          <span
            key={point.mile}
            style={{ left: `${from}%`, width: `${to - from}%`, background: RISK_LEVELS[point.risk].color }}
          />
        )
      })}
    </div>
  )
}

function Legend({ layer, heatmap }) {
  const bounds = heatmap?.thresholds[layer.id]
  const range = (level) => {
    if (level === 0) return `under ${bounds[0]}`
    const isAbove = level === bounds.length && heatmap.no_travel_above_limit.includes(layer.id)
    return isAbove ? `over ${bounds[level - 1]}` : `${bounds[level - 1]}+`
  }
  return (
    <ul className="legend" aria-label={`${layer.label} colours`}>
      {RISK_LEVELS.map(({ label, color }, level) => (
        <li key={label}>
          <span className="risk-dot" style={{ background: color }} />
          {label}
          {bounds && <small>{range(level)} {layer.unit}</small>}
        </li>
      ))}
    </ul>
  )
}

export default function ForecastBar({ clock, trip, route, layerId, onLayerChange }) {
  const { hour, playing } = useSyncExternalStore(clock.subscribe, clock.get)
  const { plan, heatmap, heatmapError } = trip
  const layer = LAYERS.find((item) => item.id === layerId)
  const time = formatDateTime(new Date(plan.departure).getTime() + hour * HOUR)

  return (
    <section className="forecast" aria-label="Forecast">
      <div className="forecast-row">
        <button
          type="button"
          className="play"
          onClick={playing ? clock.pause : clock.play}
          aria-label={playing ? 'Pause forecast' : 'Play forecast'}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d={playing ? 'M4 3h3v10H4zM9 3h3v10H9z' : 'M5 3l8 5-8 5z'} />
          </svg>
        </button>
        <p className="forecast-time">
          <b>{time}</b>
          <span>{Math.round(hour)} h after departure</span>
        </p>
        <div className="segmented" role="group" aria-label="Heatmap layer">
          {LAYERS.map(({ id, label }) => (
            <label key={id}>
              <input type="radio" name="layer" checked={id === layerId} onChange={() => onLayerChange(id)} />
              <span>{label}</span>
            </label>
          ))}
        </div>
      </div>
      <div className="timeline">
        <TripStrip route={route} departure={plan.departure} />
        <input
          type="range"
          min="0"
          max={LAST_HOUR}
          step="0.25"
          value={hour}
          onChange={(event) => clock.seek(Number(event.target.value))}
          aria-label="Forecast hour"
          aria-valuetext={time}
        />
        <div className="ticks" aria-hidden="true">
          {TICKS.map((tick) => <span key={tick}>{tick} h</span>)}
        </div>
      </div>
      {heatmapError ? (
        <p className="field-error" role="alert">Heatmap unavailable. {heatmapError.message}</p>
      ) : (
        <Legend layer={layer} heatmap={heatmap} />
      )}
      {!heatmap && !heatmapError && <p className="field-note" role="status">Loading heatmap…</p>}
    </section>
  )
}
