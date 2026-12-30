/** Where the truck is along a route at a given moment. */

const HOUR = 3_600_000

/** Precompute distances and times so lookups during playback stay cheap. */
export function buildTruckPath(route, departure) {
  const coordinates = route.segments.flatMap((segment, i) =>
    i ? segment.coordinates.slice(1) : segment.coordinates,
  )
  const lonScale = Math.cos((coordinates[0][1] * Math.PI) / 180)
  const distances = [0]
  for (let i = 1; i < coordinates.length; i++) {
    const [lon1, lat1] = coordinates[i - 1]
    const [lon2, lat2] = coordinates[i]
    distances.push(distances[i - 1] + Math.hypot((lon2 - lon1) * lonScale, lat2 - lat1))
  }
  const start = new Date(departure).getTime()
  return {
    coordinates,
    distances,
    indexes: distances.map((_, i) => i),
    miles: route.checkpoints.map((point) => point.mile),
    hours: route.checkpoints.map((point) => (new Date(point.eta).getTime() - start) / HOUR),
  }
}

/** Interpolate `ys` at `x`, where `xs` is ascending. Clamps at both ends. */
export function interpolate(xs, ys, x) {
  if (x <= xs[0]) return ys[0]
  const last = xs.length - 1
  if (x >= xs[last]) return ys[last]
  let low = 0
  let high = last
  while (high - low > 1) {
    const middle = (low + high) >> 1
    if (xs[middle] <= x) low = middle
    else high = middle
  }
  const t = (x - xs[low]) / (xs[high] - xs[low] || 1)
  return ys[low] + (ys[high] - ys[low]) * t
}

export function truckPosition(path, hour) {
  const mile = interpolate(path.hours, path.miles, hour)
  const total = path.miles[path.miles.length - 1]
  const distance = (mile / total) * path.distances[path.distances.length - 1]
  const index = interpolate(path.distances, path.indexes, distance)
  const i = Math.min(Math.floor(index), path.coordinates.length - 2)
  const t = index - i
  const [a, b] = [path.coordinates[i], path.coordinates[i + 1]]
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
}
