import { expect, it, vi } from 'vitest'
import { drawTrip } from './tripLayers.js'

it('clears the routes and checkpoints when there is no plan', () => {
  const sources = { routes: { setData: vi.fn() }, checkpoints: { setData: vi.fn() } }
  drawTrip({ getSource: (id) => sources[id] }, null, 1)
  for (const { setData } of Object.values(sources)) {
    expect(setData).toHaveBeenCalledWith({ type: 'FeatureCollection', features: [] })
  }
})
