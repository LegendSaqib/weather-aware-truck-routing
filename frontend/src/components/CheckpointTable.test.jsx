// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import CheckpointTable from './CheckpointTable.jsx'
import { checkpointCard } from './tripLayers.js'

afterEach(cleanup)

// Each value is just under a limit, so the risk is Low.
const point = {
  mile: 25,
  eta: '2026-12-30T15:00:00Z',
  risk: 0,
  drivers: [],
  load_adjusted: false,
  wind_mph: 24.9,
  gust_mph: 31.2,
  rain_in_hr: 0.099,
  snow_in_hr: 0.499,
}

it('never rounds a value up to the next risk limit', () => {
  render(<CheckpointTable route={{ id: 1, rank: 1, checkpoints: [point] }} onFocus={() => {}} />)
  const cells = screen.getAllByRole('cell').map((cell) => cell.textContent)
  expect(cells.slice(2)).toEqual(['Low', '24.9', '0.099', '0.499'])
})

it('shows the same values in the map popup', () => {
  const text = checkpointCard(point).textContent
  expect(text).toContain('Wind 24.9 mph, gusts 31.2')
  expect(text).toContain('Rain 0.099 in/hr, snow 0.499 in/hr')
})
