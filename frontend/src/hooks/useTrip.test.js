// @vitest-environment jsdom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError, fetchHeatmap, planTrip } from '../api.js'
import { useTrip } from './useTrip.js'

vi.mock('../api.js', async (original) => ({
  ...(await original()),
  planTrip: vi.fn(),
  fetchHeatmap: vi.fn(),
}))

const plan = {
  departure: '2026-12-30T11:00:00Z',
  load_lb: 42000,
  routes: [{ id: 7 }],
  heatmap_grid: { origin: [40, -100], step: [1, 1], rows: 1, cols: 1, nodes: [[0, 0]] },
}

beforeEach(() => {
  planTrip.mockReset().mockResolvedValue(plan)
  fetchHeatmap.mockReset().mockResolvedValue({ risk: [[0]] })
})
afterEach(cleanup)

it('selects the best route and loads its heatmap', async () => {
  const { result } = renderHook(() => useTrip())
  await act(() => result.current.submit({}))
  expect(result.current).toMatchObject({ status: 'ready', plan, selectedId: 7, heatmap: { risk: [[0]] } })
})

it('clears the previous trip when a new one fails', async () => {
  const { result } = renderHook(() => useTrip())
  await act(() => result.current.submit({}))
  const error = new ApiError('No drivable route connects these places.')
  planTrip.mockRejectedValue(error)
  await act(() => result.current.submit({}))
  expect(result.current).toMatchObject({ status: 'failed', error, plan: null, heatmap: null })
})

it('keeps the routes when only the heatmap fails', async () => {
  const error = new ApiError('Open-Meteo is limiting requests.')
  fetchHeatmap.mockRejectedValue(error)
  const { result } = renderHook(() => useTrip())
  await act(() => result.current.submit({}))
  expect(result.current).toMatchObject({ status: 'ready', plan, heatmapError: error })
})
