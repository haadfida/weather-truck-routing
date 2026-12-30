"""Choose the grid cells that cover the area around the routes."""

from math import asin, cos, floor, radians, sin, sqrt

from .checkpoints import point_at

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE = 69.0
REACH_MILES = 20
SAMPLE_MILES = 5
SMALLEST_CELL_DEGREES = 0.25
MAX_CELLS = 240


def distance_miles(lat1, lon1, lat2, lon2):
    """Straight-line (great-circle) distance."""
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    a = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(a))


def build_cells(tracks, max_cells=MAX_CELLS):
    """Return (cell size, cell centres), doubling the size until they fit."""
    samples = [
        (point.lat, point.lon) for track in tracks for point in _sample(track)
    ]
    size = SMALLEST_CELL_DEGREES
    while len(cells := _cells_near(samples, size)) > max_cells:
        size *= 2
    return size, [((row + 0.5) * size, (col + 0.5) * size) for row, col in sorted(cells)]


def _sample(track):
    total = track[-1].mile
    steps = max(1, int(total // SAMPLE_MILES))
    return [point_at(track, total * step / steps) for step in range(steps + 1)]


def _cells_near(samples, size):
    cells = set()
    for lat, lon in samples:
        # The cell the road runs through always counts, however large it is.
        cells.add((floor(lat / size), floor(lon / size)))
        lat_reach = REACH_MILES / MILES_PER_DEGREE
        lon_reach = lat_reach / cos(radians(lat))
        for row in range(floor((lat - lat_reach) / size), floor((lat + lat_reach) / size) + 1):
            for col in range(floor((lon - lon_reach) / size), floor((lon + lon_reach) / size) + 1):
                centre = ((row + 0.5) * size, (col + 0.5) * size)
                if distance_miles(lat, lon, *centre) <= REACH_MILES:
                    cells.add((row, col))
    return cells
