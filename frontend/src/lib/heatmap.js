/**
 * Paints the corridor heatmap onto a small canvas that the map stretches over
 * the trip.
 *
 * The server sends conditions at grid nodes for every hour. Which nodes affect
 * a pixel never changes, so those weights are computed once per trip. Moving
 * through time is then only a weighted sum per pixel, cheap enough to run on
 * every animation frame.
 */
import { RISK_LEVELS } from './risk.js'

const PIXELS_PER_CELL = 10
const MAX_SIDE = 420
const LUT_STEPS_PER_LEVEL = 32
const MAX_ALPHA = 0.8
// Share of a level after which its colour starts to blend into the next one.
const BLEND_FROM = 0.85

const mercatorY = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
const latitudeFrom = (y) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90

const parseHex = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))

/**
 * Colour for every position on the 0-5 severity scale, where the whole part is
 * the risk level. Colours hold through most of a level and blend around its
 * threshold; within Low, opacity grows with the value so calm areas recede.
 */
function buildColorTable() {
  const colors = RISK_LEVELS.map((level) => parseHex(level.color))
  const size = colors.length * LUT_STEPS_PER_LEVEL + 1
  const table = new Uint8ClampedArray(size * 4)
  for (let i = 0; i < size; i++) {
    const position = i / LUT_STEPS_PER_LEVEL
    const level = Math.min(Math.floor(position), colors.length - 1)
    const within = position - level
    // Blend over the last and first part of a level, on either side of a threshold.
    let other = level
    let mix = 0
    if (within > BLEND_FROM && level < colors.length - 1) {
      other = level + 1
      mix = (within - BLEND_FROM) / 0.3
    } else if (within < 1 - BLEND_FROM && level > 0) {
      other = level - 1
      mix = (1 - BLEND_FROM - within) / 0.3
    }
    for (let c = 0; c < 3; c++) {
      table[i * 4 + c] = colors[level][c] * (1 - mix) + colors[other][c] * mix
    }
    table[i * 4 + 3] = 255 * MAX_ALPHA * Math.min(0.2 + position * 0.6, 1)
  }
  return table
}

const COLOR_TABLE = buildColorTable()

/**
 * Place a measured value on the severity scale using the risk thresholds. A
 * value on a threshold takes the higher level, except on the last one when No
 * Travel starts only above it.
 */
export function severityOf(value, thresholds, noTravelAboveLimit = false) {
  const top = thresholds.length - 1
  if (noTravelAboveLimit && value === thresholds[top]) return top + BLEND_FROM
  let level = 0
  while (level < thresholds.length && value >= thresholds[level]) level++
  if (level === thresholds.length) return level + 0.5
  const lower = level ? thresholds[level - 1] : 0
  return level + (value - lower) / (thresholds[level] - lower)
}

/** Corner coordinates of the grid in the order MapLibre expects. */
export function gridCorners(grid) {
  const [south, west] = grid.origin
  const north = south + grid.step[0] * (grid.rows - 1)
  const east = west + grid.step[1] * (grid.cols - 1)
  return [
    [west, north],
    [east, north],
    [east, south],
    [west, south],
  ]
}

/** The grid node positions, in the order the heatmap API returns its series. */
export const gridPoints = (grid) =>
  grid.nodes.map(([row, col]) => ({
    lat: grid.origin[0] + row * grid.step[0],
    lon: grid.origin[1] + col * grid.step[1],
  }))

/**
 * For each canvas pixel inside the corridor: its four surrounding nodes, their
 * bilinear weights, and how much of that weight has data. Coverage falls to
 * zero across the outermost cells, which gives the corridor its soft edge.
 */
export function buildPixels(grid) {
  const scale = Math.min(PIXELS_PER_CELL, MAX_SIDE / Math.max(grid.rows, grid.cols))
  const width = Math.max(Math.round((grid.cols - 1) * scale), 1)
  const height = Math.max(Math.round((grid.rows - 1) * scale), 1)

  const nodeAt = new Int32Array(grid.rows * grid.cols).fill(-1)
  grid.nodes.forEach(([row, col], index) => {
    nodeAt[row * grid.cols + col] = index
  })

  const south = grid.origin[0]
  const top = mercatorY(south + grid.step[0] * (grid.rows - 1))
  const bottom = mercatorY(south)

  const offsets = []
  const nodes = []
  const weights = []
  const coverage = []
  for (let y = 0; y < height; y++) {
    // Map tiles are Mercator, so pixel rows are not evenly spaced in latitude.
    const lat = latitudeFrom(top + ((bottom - top) * (y + 0.5)) / height)
    const rowPosition = (lat - south) / grid.step[0]
    const row = Math.min(Math.floor(rowPosition), grid.rows - 2)
    const v = rowPosition - row
    for (let x = 0; x < width; x++) {
      const colPosition = ((x + 0.5) / width) * (grid.cols - 1)
      const col = Math.min(Math.floor(colPosition), grid.cols - 2)
      const u = colPosition - col
      const corners = [
        [nodeAt[row * grid.cols + col], (1 - u) * (1 - v)],
        [nodeAt[row * grid.cols + col + 1], u * (1 - v)],
        [nodeAt[(row + 1) * grid.cols + col], (1 - u) * v],
        [nodeAt[(row + 1) * grid.cols + col + 1], u * v],
      ]
      const covered = corners.reduce((sum, [node, w]) => (node < 0 ? sum : sum + w), 0)
      if (covered < 0.02) continue
      offsets.push(y * width + x)
      coverage.push(covered * covered * (3 - 2 * covered))
      for (const [node, w] of corners) {
        nodes.push(Math.max(node, 0))
        weights.push(node < 0 ? 0 : w / covered)
      }
    }
  }
  return {
    width,
    height,
    offsets: Uint32Array.from(offsets),
    nodes: Uint16Array.from(nodes),
    weights: Float32Array.from(weights),
    coverage: Float32Array.from(coverage),
  }
}

/** Severity (0-5) of each node for one layer, indexed [node * hours + hour]. */
export function buildSeverities(heatmap, layer) {
  const series = heatmap[layer]
  const hours = series[0].length
  const thresholds = heatmap.thresholds[layer]
  const aboveLimit = heatmap.no_travel_above_limit.includes(layer)
  const values = new Float32Array(series.length * hours)
  series.forEach((nodeSeries, node) => {
    nodeSeries.forEach((value, hour) => {
      // Risk is already a level; draw it at the middle of its band.
      values[node * hours + hour] = layer === 'risk' ? value + 0.5 : severityOf(value, thresholds, aboveLimit)
    })
  })
  return { values, hours }
}

/** Write one moment (fractional hours allowed) into RGBA pixel data. */
export function paint(rgba, pixels, { values, hours }, time) {
  const hour = Math.min(Math.max(Math.floor(time), 0), hours - 1)
  const next = Math.min(hour + 1, hours - 1)
  const mix = Math.min(Math.max(time - hour, 0), 1)
  const { offsets, nodes, weights, coverage } = pixels
  const last = COLOR_TABLE.length / 4 - 1
  for (let i = 0; i < offsets.length; i++) {
    let severity = 0
    for (let k = i * 4; k < i * 4 + 4; k++) {
      const base = nodes[k] * hours
      severity += weights[k] * (values[base + hour] * (1 - mix) + values[base + next] * mix)
    }
    const color = Math.min(Math.round(severity * LUT_STEPS_PER_LEVEL), last) * 4
    const target = offsets[i] * 4
    rgba[target] = COLOR_TABLE[color]
    rgba[target + 1] = COLOR_TABLE[color + 1]
    rgba[target + 2] = COLOR_TABLE[color + 2]
    rgba[target + 3] = COLOR_TABLE[color + 3] * coverage[i]
  }
}
