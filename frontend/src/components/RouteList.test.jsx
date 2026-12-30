// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import RouteList from './RouteList.jsx'

afterEach(cleanup)

const route = {
  id: 1,
  rank: 1,
  roads: ['I-5'],
  duration_seconds: 3600,
  distance_miles: 60,
  arrival: '2026-12-30T12:00:00Z',
  miles_by_risk: [60, 0, 0, 0, 0],
  worst_risk: 0,
  average_risk: 0,
}

const show = (plan) =>
  render(
    <RouteList
      plan={{
        routes: [route],
        recommendation: { route_id: 1, reason: 'It is the fastest.' },
        truck_times: true,
        has_all_routes: true,
        ...plan,
      }}
      selectedId={1}
      onSelect={() => {}}
    />,
  )

it('recommends the first route', () => {
  show()
  expect(screen.getByRole('status').textContent).toBe('Take I-5. It is the fastest.')
  expect(screen.queryByText(/car driving times/)).toBeNull()
})

it('warns when the times are for cars', () => {
  show({ truck_times: false })
  expect(screen.getByText(/car driving times/)).toBeTruthy()
})

it('advises against departing when every route is closed', () => {
  show({ recommendation: { route_id: null, reason: 'Every route crosses No Travel conditions.' } })
  expect(screen.getByRole('status').textContent).toContain('Do not depart as planned.')
  expect(screen.queryByText('Recommended')).toBeNull()
})
