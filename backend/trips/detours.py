"""Pick routes that are really different, and suggest detours when there are too few."""

from math import cos, hypot, radians

from .checkpoints import point_at
from .corridor import MILES_PER_DEGREE, distance_miles

SLOWEST_VS_FASTEST = 1.5
MOST_OVERLAP = 0.9
SAME_ROAD_MILES = 0.5
SIDEWAYS_SHARE = 0.15  # of the straight-line trip distance

# How far each side of a detour point to look for the truck turning back.
TURN_BACK_MILES = 15


class RoadIndex:
    """Answers "is this point on that road?" quickly by sorting points into boxes."""

    BOX_DEGREES = 0.02  # over a mile, so the same road is always in a touching box

    def __init__(self, points):
        self.boxes = {}
        for point in points:
            self.boxes.setdefault(self._box(point), []).append(point)

    def _box(self, point):
        return int(point.lat // self.BOX_DEGREES), int(point.lon // self.BOX_DEGREES)

    def is_near(self, point):
        row, col = self._box(point)
        return any(
            distance_miles(point.lat, point.lon, other.lat, other.lon) < SAME_ROAD_MILES
            for r in (row - 1, row, row + 1)
            for c in (col - 1, col, col + 1)
            for other in self.boxes.get((r, c), ())
        )


def _every(track, step, start=0.0, end=None):
    end = track[-1].mile if end is None else min(end, track[-1].mile)
    start = max(start, 0.0)
    return [point_at(track, start + i * step) for i in range(int((end - start) // step) + 1)]


def overlap(track, other):
    """The share of one route that runs along another, checked every mile."""
    index = RoadIndex(_every(other, 0.25))
    points = _every(track, 1)
    return sum(index.is_near(point) for point in points) / len(points)


def keep_distinct(routes, limit=3):
    """Fastest first, without routes that are far slower or nearly the same."""
    kept = []
    for route in sorted(routes, key=lambda r: r.duration_seconds):
        if len(kept) == limit:
            break
        if kept and route.duration_seconds > kept[0].duration_seconds * SLOWEST_VS_FASTEST:
            break
        if all(overlap(route.track, other.track) <= MOST_OVERLAP for other in kept):
            kept.append(route)
    return kept


def detour_points(track):
    """A point on each side of the route's middle, level with it across the trip."""
    start, end = track[0], track[-1]
    middle = point_at(track, end.mile / 2)
    shrink = cos(radians(middle.lat))  # a degree of longitude is shorter up north
    north = end.lat - start.lat
    east = (end.lon - start.lon) * shrink
    length = hypot(north, east)
    if not length:
        return []
    shift = SIDEWAYS_SHARE * distance_miles(start.lat, start.lon, end.lat, end.lon)
    shift /= MILES_PER_DEGREE
    return [
        (
            middle.lat + side * east / length * shift,
            middle.lon - side * north / length * shift / shrink,
        )
        for side in (1, -1)
    ]


def turns_back(track, place):
    """Whether the truck drives to a detour point and returns the way it came."""
    via = min(track, key=lambda p: distance_miles(p.lat, p.lon, *place)).mile
    way_in = RoadIndex(_every(track, 0.25, via - TURN_BACK_MILES, via))
    # Skip the first 2 miles, where any road is still close to the detour point.
    way_out = _every(track, 1, via + 2, via + TURN_BACK_MILES)
    return sum(way_in.is_near(point) for point in way_out) >= 2
