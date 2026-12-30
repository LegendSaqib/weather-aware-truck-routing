import { useState } from 'react'
import { nextFullHour, timeZoneName, toLocalInputValue } from '../lib/format.js'
import PlaceInput from './PlaceInput.jsx'

const INTERVALS = [10, 25, 50]
const MAX_LOAD_LB = 100_000

function validate({ origin, destination, departure, load }) {
  const errors = {}
  if (!origin) errors.origin = 'Choose a starting place from the list.'
  if (!destination) errors.destination = 'Choose a destination from the list.'
  if (!departure) errors.departure = 'Enter a departure date and time.'
  if (load === '' || Number(load) < 0 || Number(load) > MAX_LOAD_LB) {
    errors.load_lb = `Enter a weight from 0 to ${MAX_LOAD_LB.toLocaleString()} lb.`
  }
  return errors
}

export default function TripForm({ onSubmit, planning, serverErrors }) {
  const [trip, setTrip] = useState(() => ({
    origin: null,
    destination: null,
    departure: toLocalInputValue(nextFullHour()),
    load: '42000',
    interval: 25,
  }))
  const [errors, setErrors] = useState({})
  const shown = { ...serverErrors, ...errors }
  const set = (field) => (value) => setTrip((current) => ({ ...current, [field]: value }))

  const handleSubmit = (event) => {
    event.preventDefault()
    const found = validate(trip)
    setErrors(found)
    if (Object.keys(found).length) return
    const point = ({ lat, lon }) => ({ lat, lon })
    onSubmit({
      origin: point(trip.origin),
      destination: point(trip.destination),
      departure: new Date(trip.departure).toISOString(),
      load_lb: Number(trip.load),
      interval_miles: trip.interval,
    })
  }

  return (
    <form className="trip-form" onSubmit={handleSubmit} noValidate>
      <PlaceInput
        label="Origin"
        placeholder="City or address"
        value={trip.origin}
        onChange={set('origin')}
        error={shown.origin}
      />
      <PlaceInput
        label="Destination"
        placeholder="City or address"
        value={trip.destination}
        onChange={set('destination')}
        error={shown.destination}
      />
      <div className="field">
        <label htmlFor="departure">Departure</label>
        <input
          id="departure"
          type="datetime-local"
          value={trip.departure}
          onChange={(event) => set('departure')(event.target.value)}
          aria-invalid={Boolean(shown.departure)}
          aria-describedby="departure-note"
        />
        <p id="departure-note" className={shown.departure ? 'field-error' : 'field-note'}>
          {shown.departure ?? timeZoneName()}
        </p>
      </div>
      <div className="field">
        <label htmlFor="load">Load weight (lb)</label>
        <input
          id="load"
          type="number"
          inputMode="numeric"
          min="0"
          max={MAX_LOAD_LB}
          step="500"
          value={trip.load}
          onChange={(event) => set('load')(event.target.value)}
          aria-invalid={Boolean(shown.load_lb)}
          aria-describedby={shown.load_lb ? 'load-error' : undefined}
        />
        {shown.load_lb && <p id="load-error" className="field-error">{shown.load_lb}</p>}
      </div>
      <fieldset className="field wide">
        <legend>Check weather every</legend>
        <div className="segmented">
          {INTERVALS.map((miles) => (
            <label key={miles}>
              <input
                type="radio"
                name="interval"
                checked={trip.interval === miles}
                onChange={() => set('interval')(miles)}
              />
              <span>{miles} mi</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button className="primary wide" type="submit" disabled={planning}>
        {planning ? 'Checking routes and weather…' : 'Compare routes'}
      </button>
    </form>
  )
}
