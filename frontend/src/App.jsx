import { lazy, Suspense, useCallback, useState } from 'react'
import CheckpointTable from './components/CheckpointTable.jsx'
import ForecastBar from './components/ForecastBar.jsx'
import RouteList from './components/RouteList.jsx'
import TripForm from './components/TripForm.jsx'
import { useTrip } from './hooks/useTrip.js'
import { createClock } from './lib/clock.js'

// The map library is most of the bundle; the form should not wait for it.
const TripMap = lazy(() => import('./components/TripMap.jsx'))

export default function App() {
  const trip = useTrip()
  const [clock] = useState(createClock)
  const [layerId, setLayerId] = useState('risk')
  const [focus, setFocus] = useState(null)
  const { plan, status, error, submit, select } = trip
  const route = plan?.routes.find((item) => item.id === trip.selectedId)

  const handleSubmit = useCallback((request) => {
    clock.seek(0)
    setFocus(null)
    submit(request)
  }, [clock, submit])

  const handleSelect = useCallback((id) => {
    setFocus(null)
    select(id)
  }, [select])

  return (
    <div className="app">
      <aside className="panel">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
        </header>
        <TripForm onSubmit={handleSubmit} planning={status === 'planning'} serverErrors={error?.fields} />
        <div className="results" aria-busy={status === 'planning'}>
          {error && <p className="alert" role="alert">{error.message}</p>}
          {route ? (
            <>
              <RouteList plan={plan} selectedId={trip.selectedId} onSelect={handleSelect} />
              <CheckpointTable route={route} onFocus={setFocus} />
              <p className="field-note">
                Times are in {Intl.DateTimeFormat().resolvedOptions().timeZone}. Travel times from {plan.routing_engine}, without rest stops.
              </p>
            </>
          ) : (
            !error && (
              <p className="empty">
                Enter a trip to compare three routes by the weather you would meet at each point along the way.
              </p>
            )
          )}
        </div>
      </aside>
      <main>
        <Suspense fallback={<div className="map" />}>
          <TripMap trip={trip} route={route} layerId={layerId} clock={clock} focus={focus} onSelect={handleSelect} />
        </Suspense>
        {route && (
          <ForecastBar clock={clock} trip={trip} route={route} layerId={layerId} onLayerChange={setLayerId} />
        )}
      </main>
    </div>
  )
}
