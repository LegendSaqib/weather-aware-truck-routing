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
import { MAP_VIEWS } from './mapViews.js'
import {
  addTripLayers,
  checkpointCard,
  drawTrip,
  labelPosition,
  routeLabel,
  tripBounds,
} from './tripLayers.js'

setWorkerUrl(workerUrl)

const STYLE_TIMEOUT = 10_000
// Used when the background map cannot load: the routes still need a surface.
const PLAIN_STYLE = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eef3f4' } }],
}
const UNITED_STATES = [[-125, 24.5], [-66.5, 49.5]]

const NOT_READY = { map: null, view: null, plain: false }

// Room for route labels above the line and the forecast bar below it.
const FIT_PADDING = { top: 80, right: 60, bottom: 230, left: 60 }

const hasWebGL = () => Boolean(document.createElement('canvas').getContext('webgl2'))

/**
 * Create the map once, and give it the background of the chosen view.
 *
 * Changing the background drops every layer, so `styledMap` is null until the
 * new one is ready: hooks that own layers then remove and add them again. `map`
 * stays the same throughout, for markers, popups and the camera. If a background
 * cannot load, the map is `plain` and shows only the trip.
 */
function useMap(container, view) {
  const instance = useRef(null)
  const [ready, setReady] = useState(NOT_READY)
  const [supported] = useState(hasWebGL)

  useEffect(() => {
    if (!supported) return
    const map = new MapLibreMap({
      container: container.current,
      bounds: UNITED_STATES,
      fitBoundsOptions: { padding: 20 },
      dragRotate: false,
      pitchWithRotate: false,
      attributionControl: false,
    })
    map.touchZoomRotate.disableRotation()
    map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    map.addControl(new ScaleControl({ unit: 'imperial' }), 'top-right')
    map.addControl(new AttributionControl({ compact: true }), 'top-left')
    instance.current = map
    return () => {
      map.remove()
      instance.current = null
      setReady(NOT_READY)
    }
  }, [container, supported])

  useEffect(() => {
    const map = instance.current
    if (!map) return
    let plain = false
    const usePlainStyle = () => {
      stopWaiting()
      plain = true
      map.setStyle(PLAIN_STYLE, { diff: false })
    }
    const timer = setTimeout(usePlainStyle, STYLE_TIMEOUT)
    const stopWaiting = () => {
      clearTimeout(timer)
      map.off('error', usePlainStyle)
    }
    // 'load' would also wait for every map tile, delaying the routes.
    const finish = () => {
      stopWaiting()
      addTripLayers(map, view.isDark && !plain)
      setReady({ map, view, plain })
    }
    map.on('error', usePlainStyle)
    map.once('style.load', finish)
    map.setStyle(view.url, {
      diff: false,
      transformStyle: view.transform && ((_, next) => view.transform(next)),
    })
    return () => {
      stopWaiting()
      map.off('style.load', finish)
    }
  }, [container, supported, view])

  const { map, plain } = ready
  const isReady = ready.view === view
  return { map, styledMap: isReady ? map : null, plain: isReady && plain, supported }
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
      {
        id: 'heatmap',
        type: 'raster',
        source: 'heatmap',
        paint: {
          'raster-fade-duration': 0,
          // Close up, one weather cell fills the screen: let the map show through.
          'raster-opacity': ['interpolate', ['linear'], ['zoom'], 8, 1, 12, 0.35],
        },
      },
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
  const [view, setView] = useState(MAP_VIEWS[0])
  const { map, styledMap, plain, supported } = useMap(container, view)
  const { plan, heatmap, selectedId } = trip

  useEffect(() => {
    if (map && plan) map.fitBounds(tripBounds(plan), { padding: FIT_PADDING, duration: 900 })
  }, [map, plan])

  useEffect(() => {
    if (styledMap) drawTrip(styledMap, plan, selectedId)
  }, [styledMap, plan, selectedId])

  useEffect(() => {
    if (!map || !plan) return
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

  useHeatmapLayer(styledMap, plan, heatmap, layerId, clock)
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
      {supported && (
        <div className="segmented map-views" role="group" aria-label="Map view">
          {MAP_VIEWS.map((item) => (
            <label key={item.id}>
              <input type="radio" name="map-view" checked={item === view} onChange={() => setView(item)} />
              <span>{item.label}</span>
            </label>
          ))}
        </div>
      )}
      {plain && (
        <p className="map-notice" role="status">This map view could not load. Routes and weather are still shown.</p>
      )}
    </>
  )
}
