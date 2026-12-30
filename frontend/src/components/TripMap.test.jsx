// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import TripMap from './TripMap.jsx'

const maps = vi.hoisted(() => [])

vi.mock('maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url', () => ({ default: '' }))
vi.mock('maplibre-gl', async () => {
  const { EventEmitter } = await import('node:events')
  class Map extends EventEmitter {
    touchZoomRotate = { disableRotation() {} }
    setStyle = vi.fn()
    addSource = vi.fn()
    addLayer = vi.fn()
    addControl() {}
    remove() {}
    getStyle = () => ({ layers: [] })
    getSource = () => ({ setData() {} })
    constructor() {
      super()
      maps.push(this)
    }
  }
  class Control {}
  return {
    Map,
    AttributionControl: Control,
    NavigationControl: Control,
    ScaleControl: Control,
    setWorkerUrl() {},
  }
})

const show = () => {
  render(<TripMap trip={{ plan: null, heatmap: null, selectedId: null }} focus={null} />)
  return maps.at(-1)
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({})
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

const loaded = (map) => act(() => map.emit('style.load'))
const lastStyle = (map) => map.setStyle.mock.lastCall[0]

it('draws on a plain surface when the background map fails', () => {
  const map = show()
  act(() => map.emit('error', new Error('offline')))
  expect(lastStyle(map).sources).toEqual({})
  loaded(map)
  expect(screen.getByRole('status').textContent).toContain('This map view could not load')
  expect(map.addSource).toHaveBeenCalledWith('routes', expect.anything())
})

it('does not wait forever for the background map', () => {
  const map = show()
  act(() => vi.advanceTimersByTime(10_000))
  expect(lastStyle(map).sources).toEqual({})
})

it('keeps the background map when it loads in time', () => {
  const map = show()
  loaded(map)
  act(() => vi.advanceTimersByTime(60_000))
  expect(map.setStyle).toHaveBeenCalledOnce()
  expect(screen.queryByRole('status')).toBeNull()
})

it('draws the trip again after the view changes', () => {
  const map = show()
  loaded(map)
  map.addSource.mockClear()
  fireEvent.click(screen.getByRole('radio', { name: 'Satellite' }))
  expect(map.setStyle.mock.lastCall[1].transformStyle).toBeTypeOf('function')
  expect(map.addSource).not.toHaveBeenCalled()
  loaded(map)
  expect(map.addSource.mock.calls.map(([id]) => id)).toEqual(['routes', 'checkpoints'])
})

it('can leave a view that failed', () => {
  const map = show()
  act(() => map.emit('error', new Error('offline')))
  loaded(map)
  fireEvent.click(screen.getByRole('radio', { name: 'Streets' }))
  loaded(map)
  expect(lastStyle(map)).toContain('liberty')
  expect(screen.queryByRole('status')).toBeNull()
})
