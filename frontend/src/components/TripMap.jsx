import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AttributionControl,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  ScaleControl,
  setWorkerUrl,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import 'maplibre-gl/dist/maplibre-gl.css'
import { buildPixels, buildSeverities, gridCorners, paint } from '../lib/heatmap.js'
import { buildTruckPath, truckPosition } from '../lib/truck.js'
import {
  addTripLayers,
  checkpointCard,
  drawTrip,
  labelPosition,
  routeLabel,
  tripBounds,
} from './tripLayers.js'

setWorkerUrl(workerUrl)

const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron'
const STYLE_TIMEOUT = 10_000
// Used when the background map cannot load: the routes still need a surface.
const PLAIN_STYLE = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eef3f4' } }],
}
const UNITED_STATES = [[-125, 24.5], [-66.5, 49.5]]

// Room for route labels above the line and the forecast bar below it.
const FIT_PADDING = { top: 80, right: 60, bottom: 230, left: 60 }

const hasWebGL = () => Boolean(document.createElement('canvas').getContext('webgl2'))

/**
 * Create the map once; `map` is null until its style is ready. If the background
 * cannot load, the map is `plain` and shows only the trip.
 */
function useMap(container) {
  const [map, setMap] = useState(null)
  const [plain, setPlain] = useState(false)
  const [supported] = useState(hasWebGL)
  useEffect(() => {
    if (!supported) return
    const instance = new MapLibreMap({
      container: container.current,
      style: STYLE_URL,
      bounds: UNITED_STATES,
      fitBoundsOptions: { padding: 20 },
      dragRotate: false,
      pitchWithRotate: false,
      attributionControl: false,
    })
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    instance.addControl(new ScaleControl({ unit: 'imperial' }), 'top-right')
    instance.addControl(new AttributionControl({ compact: true }), 'top-left')
    const usePlainStyle = () => {
      stopWaiting()
      setPlain(true)
      instance.setStyle(PLAIN_STYLE, { diff: false })
    }
    const timer = setTimeout(usePlainStyle, STYLE_TIMEOUT)
    const stopWaiting = () => {
      clearTimeout(timer)
      instance.off('error', usePlainStyle)
    }
    instance.on('error', usePlainStyle)
    // 'load' would also wait for every map tile, delaying the routes.
    instance.once('style.load', () => {
      stopWaiting()
      addTripLayers(instance)
      setMap(instance)
    })
    return () => {
      stopWaiting()
      instance.remove()
      setMap(null)
      setPlain(false)
    }
  }, [container, supported])
  return { map, plain, supported }
}

function useHeatmapLayer(map, plan, heatmap, layerId, clock) {
  // The canvas and pixel weights depend only on the trip, not on layer or time.
  const surface = useMemo(() => {
    if (!heatmap) return null
    const pixels = buildPixels(plan.heatmap_grid)
    const canvas = document.createElement('canvas')
    canvas.width = pixels.width
    canvas.height = pixels.height
    const context = canvas.getContext('2d')
    return { pixels, canvas, context, image: context.createImageData(pixels.width, pixels.height) }
  }, [plan, heatmap])

  useEffect(() => {
    if (!map || !surface) return
    map.addSource('heatmap', {
      type: 'canvas',
      canvas: surface.canvas,
      coordinates: gridCorners(plan.heatmap_grid),
      animate: false,
    })
    map.addLayer(
      { id: 'heatmap', type: 'raster', source: 'heatmap', paint: { 'raster-fade-duration': 0 } },
      'route-outline',
    )
    return () => {
      if (!map.style) return // the map itself was removed
      map.removeLayer('heatmap')
      map.removeSource('heatmap')
    }
  }, [map, plan, surface])

  useEffect(() => {
    if (!map || !surface) return
    const { pixels, context, image } = surface
    const source = map.getSource('heatmap')
    const severities = buildSeverities(heatmap, layerId)
    let frame = 0
    const draw = () => {
      frame = 0
      paint(image.data, pixels, severities, clock.get().hour)
      context.putImageData(image, 0, 0)
      // A paused canvas source uploads its texture once when toggled.
      source.play()
      source.pause()
      map.triggerRepaint()
    }
    const schedule = () => {
      frame ||= requestAnimationFrame(draw)
    }
    schedule()
    const unsubscribe = clock.subscribe(schedule)
    return () => {
      unsubscribe()
      cancelAnimationFrame(frame)
    }
  }, [surface, heatmap, layerId, clock, map])
}

function useTruck(map, plan, route, clock) {
  useEffect(() => {
    if (!map || !route) return
    const path = buildTruckPath(route, plan.departure)
    const element = document.createElement('div')
    element.className = 'truck'
    element.title = 'Truck position at the selected hour'
    element.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 6h12v10H2zM15 9h4l3 4v3h-7z"/><circle cx="6.5" cy="17.5" r="2"/><circle cx="17.5" cy="17.5" r="2"/></svg>'
    const place = () => marker.setLngLat(truckPosition(path, clock.get().hour))
    const marker = new Marker({ element })
    place()
    marker.addTo(map)
    const unsubscribe = clock.subscribe(place)
    return () => {
      unsubscribe()
      marker.remove()
    }
  }, [map, plan, route, clock])
}

export default function TripMap({ trip, route, layerId, clock, focus, onSelect }) {
  const container = useRef(null)
  const { map, plain, supported } = useMap(container)
  const { plan, heatmap, selectedId } = trip

  useEffect(() => {
    if (map && plan) map.fitBounds(tripBounds(plan), { padding: FIT_PADDING, duration: 900 })
  }, [map, plan])

  useEffect(() => {
    if (!map) return
    drawTrip(map, plan, selectedId)
    if (!plan) return
    const markers = plan.routes.map((item) =>
      new Marker({
        element: routeLabel(item, {
          selected: item.id === selectedId,
          recommended: item.id === plan.recommendation.route_id,
          onSelect,
        }),
        anchor: 'bottom',
        offset: [0, -10],
      })
        .setLngLat(labelPosition(item, plan.routes))
        .addTo(map),
    )
    return () => markers.forEach((marker) => marker.remove())
  }, [map, plan, selectedId, onSelect])

  useHeatmapLayer(map, plan, heatmap, layerId, clock)
  useTruck(map, plan, route, clock)

  useEffect(() => {
    if (!map || !plan) return
    const popup = new Popup({ closeButton: false, offset: 12, maxWidth: '260px' })
    const checkpointAt = (event) => {
      const { routeId, index } = event.features[0].properties
      return plan.routes.find((item) => item.id === routeId).checkpoints[index]
    }
    const showCheckpoint = (event) => {
      const point = checkpointAt(event)
      map.getCanvas().style.cursor = 'pointer'
      popup.setLngLat([point.lon, point.lat]).setDOMContent(checkpointCard(point)).addTo(map)
    }
    const subscriptions = [
      map.on('mousemove', 'checkpoints', showCheckpoint),
      map.on('click', 'checkpoints', showCheckpoint),
      map.on('mouseleave', 'checkpoints', () => popup.remove()),
      map.on('click', 'route-hit', (event) => onSelect(event.features[0].properties.routeId)),
      map.on('mouseenter', 'route-hit', () => (map.getCanvas().style.cursor = 'pointer')),
      map.on('mouseleave', 'route-hit', () => (map.getCanvas().style.cursor = '')),
    ]
    return () => {
      subscriptions.forEach((subscription) => subscription.unsubscribe())
      popup.remove()
    }
  }, [map, plan, onSelect])

  // A checkpoint chosen in the table.
  useEffect(() => {
    const point = plan?.routes.find((item) => item.id === focus?.routeId)?.checkpoints[focus.index]
    if (!map || !point) return
    const position = [point.lon, point.lat]
    // On small screens the table sits below the map.
    container.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    map.easeTo({ center: position, zoom: Math.max(map.getZoom(), 7) })
    const popup = new Popup({ offset: 12, maxWidth: '260px', focusAfterOpen: false })
      .setLngLat(position)
      .setDOMContent(checkpointCard(point))
      .addTo(map)
    return () => popup.remove()
  }, [map, plan, focus])

  return (
    <>
      <div className="map" ref={container} role="region" aria-label="Route map">
        {!supported && <p className="map-error">The map needs WebGL, which this browser has turned off.</p>}
      </div>
      {plain && (
        <p className="map-notice" role="status">The background map could not load. Routes and weather are still shown.</p>
      )}
    </>
  )
}
