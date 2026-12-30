import { expect, it } from 'vitest'
import { overSatellite } from './mapViews.js'

it('keeps only names and borders above the photos', () => {
  const style = {
    version: 8,
    sources: { streets: { type: 'vector' } },
    layers: [
      { id: 'background', type: 'background' },
      { id: 'road', type: 'line', paint: { 'line-color': '#ccc' } },
      { id: 'boundary_state', type: 'line', paint: { 'line-width': 2 } },
      { id: 'city', type: 'symbol', paint: { 'text-color': '#000' } },
    ],
  }
  const { sources, layers } = overSatellite(style)
  expect(Object.keys(sources)).toEqual(['streets', 'satellite'])
  expect(layers.map((layer) => layer.id)).toEqual(['satellite', 'boundary_state', 'city'])
  expect(layers[1].paint).toMatchObject({ 'line-width': 2, 'line-color': '#ffffff' })
  expect(layers[2].paint['text-color']).toBe('#ffffff')
})
