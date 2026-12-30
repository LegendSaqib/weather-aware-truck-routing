import { expect, it } from 'vitest'
import { buildTruckPath, interpolate, truckPosition } from './truck.js'

const departure = '2030-01-01T00:00:00Z'
const route = {
  segments: [
    { coordinates: [[-100, 0], [-99, 0]] },
    { coordinates: [[-99, 0], [-96, 0]] },
  ],
  checkpoints: [
    { mile: 0, eta: departure },
    { mile: 50, eta: '2030-01-01T02:00:00Z' }, // slow first half
    { mile: 100, eta: '2030-01-01T03:00:00Z' },
  ],
}

it('interpolates and clamps', () => {
  expect([-1, 5, 15, 99].map((x) => interpolate([0, 10, 20], [0, 1, 3], x))).toEqual([0, 0.5, 2, 3])
})

it('moves the truck according to checkpoint arrival times', () => {
  const path = buildTruckPath(route, departure)
  expect(path.coordinates).toHaveLength(3)
  const longitudes = [0, 1, 2, 2.5, 3, 48].map((hour) => truckPosition(path, hour)[0])
  const expected = [-100, -99, -98, -97, -96, -96]
  longitudes.forEach((lon, i) => expect(lon).toBeCloseTo(expected[i]))
})
