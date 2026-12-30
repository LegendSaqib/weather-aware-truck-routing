// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react'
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

it('draws on a plain surface when the background map fails', () => {
  const map = show()
  act(() => map.emit('error', new Error('offline')))
  expect(map.setStyle).toHaveBeenCalledOnce()
  expect(screen.getByRole('status').textContent).toContain('background map could not load')
  act(() => map.emit('style.load'))
  expect(map.addSource).toHaveBeenCalledWith('routes', expect.anything())
})

it('does not wait forever for the background map', () => {
  const map = show()
  act(() => vi.advanceTimersByTime(10_000))
  expect(map.setStyle).toHaveBeenCalledOnce()
})

it('keeps the background map when it loads in time', () => {
  const map = show()
  act(() => map.emit('style.load'))
  act(() => vi.advanceTimersByTime(60_000))
  expect(map.setStyle).not.toHaveBeenCalled()
  expect(screen.queryByRole('status')).toBeNull()
})
