// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { createClock } from '../lib/clock.js'
import ForecastBar from './ForecastBar.jsx'

afterEach(cleanup)

const trip = {
  plan: { departure: '2026-12-30T11:00:00Z' },
  heatmap: {
    thresholds: { wind: [25, 35, 45, 55], rain: [0.1, 0.25, 0.5, 1], snow: [0.5, 1, 2, 3] },
    no_travel_above_limit: ['rain', 'snow'],
  },
}

it.each([
  ['wind', '55+ mph'],
  ['rain', 'over 1 in/hr'],
  ['snow', 'over 3 in/hr'],
])('shows where No Travel starts for %s', (layerId, expected) => {
  render(
    <ForecastBar
      clock={createClock()}
      trip={trip}
      route={{ checkpoints: [] }}
      layerId={layerId}
      onLayerChange={() => {}}
    />,
  )
  expect(screen.getByText('No Travel').textContent).toBe(`No Travel${expected}`)
})
