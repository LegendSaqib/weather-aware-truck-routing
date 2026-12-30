/** Map sources, layers and GeoJSON for a planned trip. */
import {
  formatDateTime,
  formatDuration,
  formatMiles,
  formatPrecipitation,
  formatWind,
  routeName,
} from '../lib/format.js'
import { RISK_LEVELS } from '../lib/risk.js'

const COLORS = RISK_LEVELS.map((level) => level.color)
const riskColor = ['to-color', ['at', ['get', 'risk'], ['literal', COLORS]]]
const isSelected = ['boolean', ['get', 'selected'], false]
const collection = (features) => ({ type: 'FeatureCollection', features })

/** Add empty trip layers above the roads and below the place names of the background. */
export function addTripLayers(map, isDark = false) {
  // The selected route's outline must stand out from the background.
  const [strong, soft] = isDark ? ['#ffffff', '#04303b'] : ['#04303b', '#ffffff']
  map.addSource('routes', { type: 'geojson', data: collection([]) })
  map.addSource('checkpoints', { type: 'geojson', data: collection([]) })

  const { layers } = map.getStyle()
  const firstLabel = layers[layers.findLastIndex((layer) => layer.type !== 'symbol') + 1]?.id
  const line = (id, paint) =>
    map.addLayer({
      id,
      type: 'line',
      source: 'routes',
      layout: {
        'line-join': 'round',
        'line-cap': 'round',
        'line-sort-key': ['case', isSelected, 1, 0],
      },
      paint,
    }, firstLabel)

  line('route-outline', {
    'line-color': ['case', isSelected, strong, soft],
    'line-width': ['interpolate', ['linear'], ['zoom'],
      4, ['case', isSelected, 7, 4.5], 10, ['case', isSelected, 12, 8]],
  })
  line('route-line', {
    'line-color': riskColor,
    'line-width': ['interpolate', ['linear'], ['zoom'],
      4, ['case', isSelected, 4, 2.5], 10, ['case', isSelected, 7, 5]],
  })
  // Invisible and wide, so thin lines are easy to hit.
  line('route-hit', { 'line-color': '#000', 'line-opacity': 0, 'line-width': 20 })

  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    layout: { 'circle-sort-key': ['case', isSelected, 1, 0] },
    paint: {
      'circle-color': riskColor,
      'circle-stroke-color': ['case', isSelected, strong, soft],
      'circle-stroke-width': 1.5,
      'circle-radius': ['interpolate', ['linear'], ['zoom'],
        4, ['case', isSelected, 4.5, 2.5], 10, ['case', isSelected, 8, 5]],
    },
  })
}

/** Draw every route; without a plan, clear the map. */
export function drawTrip(map, plan, selectedId) {
  const routes = plan?.routes ?? []
  map.getSource('routes').setData(collection(
    routes.flatMap((route) =>
      route.segments.map((segment) => ({
        type: 'Feature',
        properties: { routeId: route.id, risk: segment.risk, selected: route.id === selectedId },
        geometry: { type: 'LineString', coordinates: segment.coordinates },
      })),
    ),
  ))
  map.getSource('checkpoints').setData(collection(
    routes.flatMap((route) =>
      route.checkpoints.map((point, index) => ({
        type: 'Feature',
        properties: { routeId: route.id, index, risk: point.risk, selected: route.id === selectedId },
        geometry: { type: 'Point', coordinates: [point.lon, point.lat] },
      })),
    ),
  ))
}

export function tripBounds(plan) {
  const points = plan.routes.flatMap((r) => r.segments.flatMap((s) => s.coordinates))
  const lons = points.map(([lon]) => lon)
  const lats = points.map(([, lat]) => lat)
  const min = (values) => values.reduce((a, b) => Math.min(a, b))
  const max = (values) => values.reduce((a, b) => Math.max(a, b))
  return [[min(lons), min(lats)], [max(lons), max(lats)]]
}

/** The checkpoint of each route that lies furthest from the other routes. */
export function labelPosition(route, routes) {
  const others = routes
    .filter((other) => other !== route)
    .flatMap((other) => other.checkpoints)
  let best = route.checkpoints[Math.floor(route.checkpoints.length / 2)]
  let bestDistance = -1
  for (const point of route.checkpoints.slice(1, -1)) {
    const nearest = others.reduce(
      (least, other) => Math.min(least, Math.hypot(point.lat - other.lat, point.lon - other.lon)),
      Infinity,
    )
    if (nearest > bestDistance) [best, bestDistance] = [point, nearest]
  }
  return [best.lon, best.lat]
}

const element = (tag, className, text) => {
  const node = document.createElement(tag)
  if (className) node.className = className
  if (text) node.textContent = text
  return node
}

export function routeLabel(route, { selected, recommended, onSelect }) {
  const button = element('button', `route-label${selected ? ' selected' : ''}`)
  button.type = 'button'
  button.setAttribute('aria-label', `Select route ${route.rank}, ${routeName(route)}`)
  button.append(
    element('b', '', `${route.rank}. ${formatDuration(route.duration_seconds)}`),
    element('span', '', `${formatMiles(route.distance_miles)}, worst ${RISK_LEVELS[route.worst_risk].label}`),
  )
  if (recommended) button.append(element('span', 'pick', 'Recommended'))
  button.addEventListener('click', (event) => {
    event.stopPropagation()
    onSelect(route.id)
  })
  return button
}

export function checkpointCard(point) {
  const card = element('div', 'checkpoint-card')
  const { label, color } = RISK_LEVELS[point.risk]
  const title = element('p', 'risk-badge')
  const dot = element('span', 'risk-dot')
  dot.style.background = color
  title.append(dot, element('b', '', label))
  const cause = point.drivers.length
    ? `Because of ${point.drivers.join(' and ')}${point.load_adjusted ? ', raised for load weight' : ''}`
    : null
  const gust = point.gust_mph === null ? '' : `, gusts ${formatWind(point.gust_mph)}`
  card.append(title)
  for (const text of [
    cause,
    `Mile ${Math.round(point.mile)}, ETA ${formatDateTime(point.eta)}`,
    `Wind ${formatWind(point.wind_mph)} mph${gust}`,
    `Rain ${formatPrecipitation(point.rain_in_hr)} in/hr, snow ${formatPrecipitation(point.snow_in_hr)} in/hr`,
  ]) {
    if (text) card.append(element('p', '', text))
  }
  return card
}
