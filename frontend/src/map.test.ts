import { expect, test } from 'vitest'

import { formatDuration, formatTime } from './format'
import { truckPosition, wholeLine } from './geo'
import { LEVELS } from './levels'
import { cellFeatures, cellLevel } from './mapData'
import { makePlan, makeRoute } from './testPlan'

const at = (time: string) => {
  const route = makeRoute()
  return truckPosition(route, wholeLine(route), Date.parse(time))
}

test('the truck follows the arrival times', () => {
  expect(at('2027-01-02T12:00:00Z')).toEqual([-90, 40])
  expect(at('2027-01-02T12:45:00Z')[0]).toBeCloseTo(-90.5)
  expect(at('2027-01-02T13:45:00Z')[0]).toBeCloseTo(-91.5)
  expect(at('2027-01-04T00:00:00Z')).toEqual([-92, 40])
})

test('segments join without repeating the shared point', () => {
  expect(wholeLine(makeRoute())).toEqual([[-90, 40], [-91, 40], [-92, 40]])
})

test('missing heatmap hours are Unknown, never Low', () => {
  expect(LEVELS[cellLevel([0, null], 0)].name).toBe('low')
  expect(LEVELS[cellLevel([0, null], 1)].name).toBe('unknown')
  expect(LEVELS[cellLevel([0], 5)].name).toBe('unknown')
})

test('cells are squares around their centre', () => {
  const [cell] = cellFeatures(makePlan().heatmap).features
  expect(cell.geometry).toMatchObject({ type: 'Polygon' })
  expect((cell.geometry as GeoJSON.Polygon).coordinates[0][0]).toEqual([-91.25, 39.75])
})

test('times use the clock of the place', () => {
  expect(formatTime('2027-01-02T12:00:00Z', 'America/Denver')).toContain('5:00 AM MST')
  expect(formatDuration(937)).toBe('15 h 37 min')
  expect(formatDuration(60)).toBe('1 h')
  expect(formatDuration(5)).toBe('5 min')
})
