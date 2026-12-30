import 'maplibre-gl/dist/maplibre-gl.css'
import './RouteMap.css'

import {
  type ExpressionSpecification,
  type GeoJSONSource,
  LngLatBounds,
  Map,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

import type { Checkpoint, Plan } from '../api'
import { formatDuration, hourToTime } from '../format'
import { pointAlong, truckPosition, wholeLine } from '../geo'
import { LEVELS } from '../levels'
import { cellFeatures, cellLevel, checkpointFeatures, routeFeatures } from '../mapData'
import StopDetails from './StopDetails'

// MapLibre prepares map data in a background worker, which Vite must bundle.
setWorkerUrl(workerUrl)

const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron'
// The TomTom wording is what their Copyright API returns.
const CREDITS =
  'Routes <a href="https://www.tomtom.com/en-gb/legal/product-attributions/">©TomTom</a> | ' +
  'Weather by <a href="https://open-meteo.com/">Open-Meteo.com</a>'
const TRUCK_ICON =
  '<svg viewBox="0 0 24 24" fill="#fff" aria-hidden="true"><path d="M20 8h-3V4H3a2 2 0 0 0-2 2v11h2a3 3 0 0 0 6 0h6a3 3 0 0 0 6 0h2v-5zM6 18.5a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3m13.500-9 1.960 2.500H17V9.500zm-1.500 9a1.500 1.500 0 1 1 0-3 1.500 1.500 0 0 1 0 3"/></svg>'

const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }

const LEVEL_COLOR = [
  'match',
  ['get', 'level'],
  ...LEVELS.flatMap((level) => [level.name, level.color]),
  '#8b959a',
] as unknown as ExpressionSpecification

// Cells carry a level number that the slider changes. Low stays faint.
const CELL_LEVEL = ['coalesce', ['feature-state', 'level'], -1]
const CELL_COLOR = [
  'match',
  CELL_LEVEL,
  ...LEVELS.flatMap((level, number) => [number, level.color]),
  '#ffffff',
] as unknown as ExpressionSpecification
const CELL_OPACITY = [
  'match', CELL_LEVEL, -1, 0, 0, 0.14, 5, 0.3, 0.42,
] as unknown as ExpressionSpecification

type Props = {
  plan: Plan | null
  selectedId: string | null
  hour: number
  onSelect: (id: string) => void
}

export default function RouteMap({ plan, selectedId, hour, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<Map | null>(null)
  const [failed, setFailed] = useState(false)
  const [stop, setStop] = useState<Checkpoint | null>(null)
  const popupContent = useMemo(() => document.createElement('div'), [])
  const latest = useRef({ plan, onSelect })
  latest.current = { plan, onSelect }
  const shownLevels = useRef<number[]>([]) // each heatmap cell's colour right now

  // Create the map once.
  useEffect(() => {
    let created: Map
    try {
      created = new Map({
        container: container.current!,
        style: STYLE_URL,
        center: [-97, 39.5],
        zoom: 3.4,
        attributionControl: { compact: true, customAttribution: CREDITS },
      })
    } catch {
      setFailed(true) // no WebGL
      return
    }
    created.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    created.touchZoomRotate.disableRotation()
    created.on('load', () => {
      addLayers(created)
      setMap(created)
    })

    created.on('click', (event) => {
      const [dot] = created.queryRenderedFeatures(event.point, { layers: ['checkpoints'] })
      const { plan, onSelect } = latest.current
      if (dot) {
        const route = plan?.routes.find((r) => r.id === dot.properties.route)
        setStop(route?.checkpoints[dot.properties.index] ?? null)
        return
      }
      const { x, y } = event.point
      const near: [[number, number], [number, number]] = [[x - 6, y - 6], [x + 6, y + 6]]
      const [line] = created.queryRenderedFeatures(near, { layers: ['routes', 'selected-route'] })
      if (line) onSelect(line.properties.route)
    })
    for (const layer of ['checkpoints', 'routes']) {
      created.on('mouseenter', layer, () => (created.getCanvas().style.cursor = 'pointer'))
      created.on('mouseleave', layer, () => (created.getCanvas().style.cursor = ''))
    }
    return () => {
      created.remove()
      setMap(null)
    }
  }, [])

  // Load a new plan's shapes and fit them on screen.
  useEffect(() => {
    if (!map) return
    setData(map, 'routes', plan ? routeFeatures(plan.routes) : EMPTY)
    setData(map, 'checkpoints', plan ? checkpointFeatures(plan.routes) : EMPTY)
    map.removeFeatureState({ source: 'cells' })
    shownLevels.current = []
    setData(map, 'cells', plan ? cellFeatures(plan.heatmap) : EMPTY)
    setStop(null)
    if (!plan) return
    foldCredits(map)

    const bounds = new LngLatBounds()
    for (const route of plan.routes) {
      for (const { line } of route.segments) for (const point of line) bounds.extend(point)
    }
    map.fitBounds(bounds, { padding: 48, duration: 600 })
  }, [map, plan])

  // Recolour the cells whose level changed at the slider's hour. The data stays put.
  useEffect(() => {
    if (!map) return
    plan?.heatmap.cells.forEach(({ levels }, id) => {
      const level = cellLevel(levels, hour)
      if (level === shownLevels.current[id]) return
      shownLevels.current[id] = level
      map.setFeatureState({ source: 'cells', id }, { level })
    })
  }, [map, plan, hour])

  // Highlight the selected route.
  useEffect(() => {
    if (!map) return
    const isSelected: ExpressionSpecification = ['==', ['get', 'route'], selectedId ?? '']
    map.setFilter('selected-route', isSelected)
    map.setFilter('selected-route-edge', isSelected)
    map.setPaintProperty('checkpoints', 'circle-radius', ['case', isSelected, 6, 3.5])
    map.setLayoutProperty('checkpoints', 'circle-sort-key', ['case', isSelected, 1, 0])
  }, [map, selectedId])

  // Name each route on the map.
  useEffect(() => {
    if (!map || !plan) return
    const labels = plan.routes.map((route) => {
      const element = document.createElement('button')
      element.className = 'route-label'
      element.textContent = `${route.label.replace(/^via /, '')}, ${formatDuration(route.duration_minutes)}`
      element.setAttribute('aria-pressed', String(route.id === selectedId))
      element.onclick = (event) => {
        event.stopPropagation()
        latest.current.onSelect(route.id)
      }
      return new Marker({ element, anchor: 'bottom', offset: [0, -10] })
        .setLngLat(pointAlong(wholeLine(route), 0.5))
        .addTo(map)
    })
    return () => labels.forEach((label) => label.remove())
  }, [map, plan, selectedId])

  // Move the truck along the selected route.
  const route = plan?.routes.find((r) => r.id === selectedId)
  const line = useMemo(() => (route ? wholeLine(route) : null), [route])
  const truck = useRef<Marker | null>(null)
  useEffect(() => {
    if (!map || !plan || !route || !line) return
    const position = truckPosition(route, line, hourToTime(plan.departure_utc, hour))
    if (!truck.current) {
      const element = document.createElement('div')
      element.className = 'truck'
      element.innerHTML = TRUCK_ICON
      truck.current = new Marker({ element })
    }
    truck.current.setLngLat(position).addTo(map)
  }, [map, plan, route, line, hour])

  useEffect(() => {
    if (!map || !stop) return
    const popup = new Popup({ maxWidth: '280px', offset: 8 })
      .setLngLat([stop.lon, stop.lat])
      .setDOMContent(popupContent)
      .addTo(map)
    const forget = () => setStop(null)
    popup.on('close', forget)
    keepInView(map, popup)
    return () => {
      popup.off('close', forget)
      popup.remove()
    }
  }, [map, stop, popupContent])

  return (
    <>
      <div ref={container} style={{ position: 'absolute', inset: 0 }} />
      {failed && <p style={{ padding: 24 }}>This browser can't show the map. The routes still work.</p>}
      {stop && createPortal(<StopDetails stop={stop} />, popupContent)}
    </>
  )
}

/** Slide the map just enough to show the whole popup. */
function keepInView(map: Map, popup: Popup) {
  const box = popup.getElement().getBoundingClientRect()
  const view = map.getContainer().getBoundingClientRect()
  const margin = 10
  const x = Math.min(0, box.left - view.left - margin) || Math.max(0, box.right - view.right + margin)
  const y = Math.min(0, box.top - view.top - margin) || Math.max(0, box.bottom - view.bottom + margin)
  if (x || y) map.panBy([x, y], { duration: 250 })
}

/** On small screens the open credits would cover a route. The "i" button reopens them. */
function foldCredits(map: Map) {
  const credits = map.getContainer().querySelector('.maplibregl-ctrl-attrib')
  credits?.classList.remove('maplibregl-compact-show')
  credits?.removeAttribute('open')
}

function setData(map: Map, source: string, data: GeoJSON.FeatureCollection) {
  ;(map.getSource(source) as GeoJSONSource).setData(data)
}

function addLayers(map: Map) {
  // Below the place names, so towns stay readable.
  const firstName = map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id
  for (const source of ['cells', 'routes', 'checkpoints']) {
    map.addSource(source, { type: 'geojson', data: EMPTY })
  }
  map.addLayer(
    {
      id: 'cells',
      type: 'fill',
      source: 'cells',
      paint: { 'fill-color': CELL_COLOR, 'fill-opacity': CELL_OPACITY, 'fill-antialias': false },
    },
    firstName,
  )
  const round = { 'line-cap': 'round', 'line-join': 'round' } as const
  map.addLayer({
    id: 'routes',
    type: 'line',
    source: 'routes',
    layout: round,
    paint: { 'line-color': LEVEL_COLOR, 'line-width': 3, 'line-opacity': 0.75 },
  }, firstName)
  map.addLayer({
    id: 'selected-route-edge',
    type: 'line',
    source: 'routes',
    layout: round,
    paint: { 'line-color': '#0b3d4a', 'line-width': 9 },
  }, firstName)
  map.addLayer({
    id: 'selected-route',
    type: 'line',
    source: 'routes',
    layout: round,
    paint: { 'line-color': LEVEL_COLOR, 'line-width': 5 },
  }, firstName)
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    paint: {
      'circle-color': LEVEL_COLOR,
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 1.5,
      'circle-radius': 4,
    },
  })
}
