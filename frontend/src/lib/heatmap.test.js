import { describe, expect, it } from 'vitest'
import { buildPixels, buildSeverities, gridCorners, paint, severityOf } from './heatmap.js'

// Three by three nodes, with the north-east corner outside the corridor.
const grid = {
  origin: [40, -100],
  step: [1, 1],
  rows: 3,
  cols: 3,
  nodes: [[0, 0], [0, 1], [0, 2], [1, 0], [1, 1], [1, 2], [2, 0], [2, 1]],
}

const heatmap = (wind) => ({
  wind: grid.nodes.map(() => wind),
  risk: grid.nodes.map(() => wind.map(() => 2)),
  thresholds: { wind: [25, 35, 45, 55] },
  no_travel_above_limit: ['rain', 'snow'],
})

const render = (data, layer, time) => {
  const pixels = buildPixels(grid)
  const rgba = new Uint8ClampedArray(pixels.width * pixels.height * 4)
  paint(rgba, pixels, buildSeverities(data, layer), time)
  const at = (x, y) => [...rgba.slice((y * pixels.width + x) * 4, (y * pixels.width + x) * 4 + 4)]
  return { ...pixels, at }
}

describe('severityOf', () => {
  it('changes level exactly at each threshold', () => {
    const wind = [25, 35, 45, 55]
    expect(severityOf(0, wind)).toBe(0)
    expect(severityOf(24.9, wind)).toBeLessThan(1)
    expect(wind.map((mph) => Math.floor(severityOf(mph, wind)))).toEqual([1, 2, 3, 4])
    expect(severityOf(30, wind)).toBe(1.5)
  })

  it('keeps the last limit Severe when No Travel starts above it', () => {
    const rain = [0.1, 0.25, 0.5, 1]
    const levels = [0.5, 1, 1.001].map((inches) => Math.floor(severityOf(inches, rain, true)))
    expect(levels).toEqual([3, 3, 4])
  })
})

describe('buildPixels', () => {
  it('gives every pixel weights that sum to one', () => {
    const { weights } = buildPixels(grid)
    for (let i = 0; i < weights.length; i += 4) {
      const sum = weights[i] + weights[i + 1] + weights[i + 2] + weights[i + 3]
      expect(sum).toBeCloseTo(1, 5)
    }
  })

  it('fades out towards missing nodes', () => {
    const { width, coverage, offsets } = buildPixels(grid)
    const cover = new Map([...offsets].map((offset, i) => [offset, coverage[i]]))
    expect(cover.get(0)).toBeCloseTo(1)
    expect(cover.get(width - 1) ?? 0).toBeLessThan(0.05)
  })
})

describe('paint', () => {
  it('draws a risk level in its own colour', () => {
    expect(render(heatmap([0, 0]), 'risk', 0).at(2, 17).slice(0, 3)).toEqual([0xe3, 0x6a, 0x1e])
  })

  it('blends between hours', () => {
    const data = heatmap([30, 50])
    const [start, middle, end] = [0, 0.5, 1].map((t) => render(data, 'wind', t).at(2, 17))
    expect(start.slice(0, 3)).toEqual([0xf4, 0xc0, 0x33])
    expect(middle.slice(0, 3)).toEqual([0xe3, 0x6a, 0x1e])
    expect(end.slice(0, 3)).toEqual([0xb5, 0x17, 0x2b])
  })

  it('holds the last hour', () => {
    const data = heatmap([30, 50])
    expect(render(data, 'wind', 9).at(2, 17)).toEqual(render(data, 'wind', 1).at(2, 17))
  })
})

it('lists corners clockwise from the north-west', () => {
  expect(gridCorners(grid)).toEqual([[-100, 42], [-98, 42], [-98, 40], [-100, 40]])
})
