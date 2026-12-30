from django.test import SimpleTestCase

from trips.checkpoints import TrackPoint
from trips.corridor import distance_miles
from trips.detours import detour_points, keep_distinct, overlap, turns_back
from trips.simplify import simplify
from trips.tomtom import Route


def track_through(*corners, mph=60):
    """A road with a point about every mile between (lat, lon) corners."""
    track = [TrackPoint(*corners[0], 0, 0)]
    for (lat1, lon1), (lat2, lon2) in zip(corners, corners[1:]):
        steps = max(1, round(distance_miles(lat1, lon1, lat2, lon2)))
        for i in range(1, steps + 1):
            lat = lat1 + (lat2 - lat1) * i / steps
            lon = lon1 + (lon2 - lon1) * i / steps
            mile = track[-1].mile + distance_miles(track[-1].lat, track[-1].lon, lat, lon)
            track.append(TrackPoint(lat, lon, mile, mile / mph * 3600))
    return track


def route(track, hours):
    return Route("test", track[-1].mile, round(hours * 3600), track)


A, B = (40.0, -90.0), (40.0, -92.0)
STRAIGHT = track_through(A, B)
NORTH = track_through(A, (40.5, -91.0), B)
SOUTH = track_through(A, (39.5, -91.0), B)


class DetourTests(SimpleTestCase):
    def test_overlap(self):
        self.assertEqual(overlap(STRAIGHT, STRAIGHT), 1)
        self.assertLess(overlap(NORTH, STRAIGHT), 0.1)
        half_shared = track_through(A, (40.0, -91.0), (40.5, -92.0))
        self.assertAlmostEqual(overlap(half_shared, STRAIGHT), 0.5, delta=0.05)

    def test_keeps_different_routes_fastest_first(self):
        kept = keep_distinct([route(NORTH, 2.5), route(STRAIGHT, 2), route(SOUTH, 3)])
        self.assertEqual([r.duration_seconds / 3600 for r in kept], [2, 2.5, 3])

    def test_drops_slow_and_repeated_routes(self):
        kept = keep_distinct([route(STRAIGHT, 2), route(STRAIGHT, 2.1), route(NORTH, 3.01)])
        self.assertEqual(len(kept), 1)

    def test_detour_points_sit_either_side_of_the_middle(self):
        north, south = sorted(detour_points(STRAIGHT), reverse=True)
        trip = distance_miles(*A, *B)
        for lat, lon in (north, south):
            self.assertAlmostEqual(lon, -91, places=2)
            self.assertAlmostEqual(distance_miles(lat, lon, 40, -91), trip * 0.15, delta=0.5)
        self.assertGreater(north[0], 40)
        self.assertLess(south[0], 40)

    def test_turning_back_is_noticed(self):
        there_and_back = track_through(A, (40.0, -91.0), (40.3, -91.0), (40.0, -91.0), B)
        self.assertTrue(turns_back(there_and_back, (40.3, -91.0)))
        self.assertFalse(turns_back(NORTH, (40.5, -91.0)))


class SimplifyTests(SimpleTestCase):
    def test_keeps_only_the_bends(self):
        line = [(0, 0), (1, 0.0001), (2, 0), (2, 1), (2, 2)]
        self.assertEqual(simplify(line), [(0, 0), (2, 0), (2, 2)])

    def test_there_and_back_keeps_the_far_end(self):
        self.assertEqual(simplify([(0, 0), (3, 0), (0, 0)]), [(0, 0), (3, 0), (0, 0)])
