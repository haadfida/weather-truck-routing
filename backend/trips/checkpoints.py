"""Place checkpoints along a route, each with its arrival time."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta

# A checkpoint closer than this to the destination would only repeat it.
MIN_GAP_MILES = 0.01


@dataclass(frozen=True)
class TrackPoint:
    """A point on the route line, with miles and seconds since the start."""

    lat: float
    lon: float
    mile: float
    seconds: float


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    lat: float
    lon: float
    eta: datetime
    covers_from: float
    covers_to: float

    @property
    def covers_miles(self):
        return self.covers_to - self.covers_from


def point_at(track, mile):
    """Find where the truck is, and when, after a number of miles."""
    if mile <= track[0].mile:
        return track[0]
    if mile >= track[-1].mile:
        return track[-1]
    index = bisect_left(track, mile, key=lambda point: point.mile)
    before, after = track[index - 1], track[index]
    share = (mile - before.mile) / (after.mile - before.mile)

    def between(start, end):
        return start + (end - start) * share

    return TrackPoint(
        lat=between(before.lat, after.lat),
        lon=between(before.lon, after.lon),
        mile=mile,
        seconds=between(before.seconds, after.seconds),
    )


def checkpoint_miles(total_miles, spacing_miles):
    """Every multiple of the spacing, plus the start and the destination."""
    miles = [0.0]
    while miles[-1] + spacing_miles < total_miles - MIN_GAP_MILES:
        miles.append(miles[-1] + spacing_miles)
    return [*miles, total_miles]


def place_checkpoints(track, spacing_miles, departure_utc):
    """Each checkpoint covers the road halfway to its neighbours."""
    miles = checkpoint_miles(track[-1].mile, spacing_miles)
    halfway = [(a + b) / 2 for a, b in zip(miles, miles[1:])]
    starts = [0.0, *halfway]
    ends = [*halfway, miles[-1]]

    checkpoints = []
    for mile, start, end in zip(miles, starts, ends):
        point = point_at(track, mile)
        eta = departure_utc + timedelta(seconds=point.seconds)
        checkpoints.append(Checkpoint(mile, point.lat, point.lon, eta, start, end))
    return checkpoints


def cut_track(track, start_mile, end_mile):
    """The part of the route line between two mile marks."""
    first = bisect_right(track, start_mile, key=lambda point: point.mile)
    last = bisect_left(track, end_mile, key=lambda point: point.mile)
    inside = track[first:last]
    return [point_at(track, start_mile), *inside, point_at(track, end_mile)]
