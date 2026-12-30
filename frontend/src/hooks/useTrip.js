import { useCallback, useRef, useState } from 'react'
import { fetchHeatmap, planTrip } from '../api.js'
import { gridPoints } from '../lib/heatmap.js'

const EMPTY = { status: 'idle', plan: null, heatmap: null, error: null, heatmapError: null }

/**
 * Plans a trip, then loads its heatmap so routes appear without waiting for it.
 * A failed trip clears the previous one: its advice is not for these places.
 */
export function useTrip() {
  const [state, setState] = useState(EMPTY)
  const [selectedId, setSelectedId] = useState(null)
  const controller = useRef(null)

  const submit = useCallback(async (trip) => {
    controller.current?.abort()
    const { signal } = (controller.current = new AbortController())
    const update = (patch) => {
      if (!signal.aborted) setState((current) => ({ ...current, ...patch }))
    }

    update({ status: 'planning', error: null, heatmapError: null })
    let plan
    try {
      plan = await planTrip(trip, signal)
    } catch (error) {
      update({ status: 'failed', error, plan: null, heatmap: null })
      return
    }
    if (signal.aborted) return
    setSelectedId(plan.routes[0].id)
    update({ status: 'ready', plan, heatmap: null })

    try {
      const query = {
        points: gridPoints(plan.heatmap_grid),
        departure: plan.departure,
        load_lb: plan.load_lb,
      }
      update({ heatmap: await fetchHeatmap(query, signal) })
    } catch (error) {
      update({ heatmapError: error })
    }
  }, [])

  return { ...state, selectedId, select: setSelectedId, submit }
}
