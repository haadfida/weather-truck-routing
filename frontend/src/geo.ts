import type { Route } from './api'

type Position = [number, number]

/** The whole road. Neighbouring segments share a point, so skip the repeats. */
export function wholeLine(route: Route): Position[] {
  return route.segments.flatMap((segment, i) => (i ? segment.line.slice(1) : segment.line))
}

/** Where the truck is at a moment: at the start before it leaves, at the end after. */
export function truckPosition(route: Route, line: Position[], time: number): Position {
  const stops = route.checkpoints
  const next = stops.findIndex((stop) => Date.parse(stop.eta_utc) > time)
  if (next === 0) return line[0]
  if (next === -1) return line[line.length - 1]

  const from = stops[next - 1]
  const to = stops[next]
  const start = Date.parse(from.eta_utc)
  const share = (time - start) / (Date.parse(to.eta_utc) - start)
  const mile = from.mile + (to.mile - from.mile) * share
  return pointAlong(line, mile / stops[stops.length - 1].mile)
}

/** The point a share (0 to 1) of the way along a line. */
export function pointAlong(line: Position[], share: number): Position {
  const lengths = line.slice(1).map((point, i) => distance(line[i], point))
  let left = lengths.reduce((sum, length) => sum + length, 0) * share
  for (let i = 0; i < lengths.length; i++) {
    if (left <= lengths[i] && lengths[i] > 0) {
      const part = left / lengths[i]
      const [a, b] = [line[i], line[i + 1]]
      return [a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part]
    }
    left -= lengths[i]
  }
  return line[line.length - 1]
}

/** Good enough for sharing out a line; a degree of longitude shrinks up north. */
function distance(a: Position, b: Position) {
  const shrink = Math.cos((((a[1] + b[1]) / 2) * Math.PI) / 180)
  return Math.hypot((b[0] - a[0]) * shrink, b[1] - a[1])
}
