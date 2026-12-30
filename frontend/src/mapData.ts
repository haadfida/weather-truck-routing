import type { Heatmap, Route } from './api'
import { UNKNOWN_NUMBER } from './levels'

export function routeFeatures(routes: Route[]): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: routes.flatMap((route) =>
      route.segments.map(({ level, line }) => ({
        type: 'Feature' as const,
        properties: { route: route.id, level },
        geometry: { type: 'LineString' as const, coordinates: line },
      })),
    ),
  }
}

export function checkpointFeatures(routes: Route[]): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: routes.flatMap((route) =>
      route.checkpoints.map((stop, index) => ({
        type: 'Feature' as const,
        properties: { route: route.id, index, level: stop.level },
        geometry: { type: 'Point' as const, coordinates: [stop.lon, stop.lat] },
      })),
    ),
  }
}

/** Squares with an id each, so the slider can recolour them without new data. */
export function cellFeatures({ cells, cell_degrees }: Heatmap): GeoJSON.FeatureCollection {
  const half = cell_degrees / 2
  return {
    type: 'FeatureCollection',
    features: cells.map(({ lat, lon }, id) => {
      const [west, east, south, north] = [lon - half, lon + half, lat - half, lat + half]
      return {
        type: 'Feature' as const,
        id,
        properties: {},
        geometry: {
          type: 'Polygon' as const,
          coordinates: [
            [[west, south], [east, south], [east, north], [west, north], [west, south]],
          ],
        },
      }
    }),
  }
}

/** Missing weather is Unknown, never Low. */
export function cellLevel(levels: (number | null)[], hour: number) {
  return levels[hour] ?? UNKNOWN_NUMBER
}
