from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from trips.checkpoints import TrackPoint, cut_track, place_checkpoints, point_at
from trips.corridor import MAX_CELLS, build_cells, distance_miles

DEPARTURE = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)


def straight_track(miles, mph=60, points=8):
    """A route heading west from Chicago at a steady speed."""
    return [
        TrackPoint(41.9, -87.6 - m / 51, m, m / mph * 3600)
        for m in (miles * i / (points - 1) for i in range(points))
    ]


class CheckpointTests(SimpleTestCase):
    def place(self, miles, spacing):
        return place_checkpoints(straight_track(miles), spacing, DEPARTURE)

    def test_spacing_with_a_short_last_stretch(self):
        self.assertEqual([c.mile for c in self.place(60, 25)], [0, 25, 50, 60])

    def test_exact_multiple_does_not_repeat_the_destination(self):
        self.assertEqual([c.mile for c in self.place(50, 25)], [0, 25, 50])

    def test_trip_shorter_than_the_spacing(self):
        self.assertEqual([c.mile for c in self.place(8, 25)], [0, 8])

    def test_covered_miles_add_up_to_the_route(self):
        for miles in (8, 50, 61.3, 1003.7):
            for spacing in (10, 25, 50):
                with self.subTest(miles=miles, spacing=spacing):
                    covered = sum(c.covers_miles for c in self.place(miles, spacing))
                    self.assertAlmostEqual(covered, miles)

    def test_each_covers_halfway_to_its_neighbours(self):
        covers = [(c.covers_from, c.covers_to) for c in self.place(60, 25)]
        self.assertEqual(covers, [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)])

    def test_arrival_times(self):
        etas = [c.eta for c in self.place(130, 50)]
        self.assertEqual(etas[0], DEPARTURE)
        self.assertAlmostEqual(etas[1], DEPARTURE + timedelta(minutes=50), delta=timedelta(seconds=1))
        self.assertTrue(all(a < b for a, b in zip(etas, etas[1:])))

    def test_uses_the_routes_own_timing(self):
        slow_then_fast = [
            TrackPoint(40, -90, 0, 0),
            TrackPoint(40, -91, 50, 7200),
            TrackPoint(40, -92, 100, 9000),
        ]
        self.assertEqual(point_at(slow_then_fast, 25).seconds, 3600)
        self.assertEqual(point_at(slow_then_fast, 75).seconds, 8100)

    def test_cut_track_keeps_the_bends(self):
        piece = cut_track(straight_track(70), 5, 25)
        self.assertEqual([round(p.mile) for p in piece], [5, 10, 20, 25])


class CorridorTests(SimpleTestCase):
    def test_cells_stay_near_the_road_and_cover_it(self):
        track = straight_track(150)
        size, cells = build_cells([track])
        self.assertEqual(size, 0.25)
        for cell in cells:
            nearest = min(
                distance_miles(*cell, point_at(track, m).lat, point_at(track, m).lon)
                for m in range(0, 151, 2)
            )
            self.assertLess(nearest, 21)
        for mile in range(0, 151, 5):
            point = point_at(track, mile)
            self.assertTrue(
                any(
                    abs(point.lat - lat) <= size / 2 and abs(point.lon - lon) <= size / 2
                    for lat, lon in cells
                )
            )

    def test_long_trips_use_bigger_cells(self):
        size, cells = build_cells([straight_track(2500)])
        self.assertGreater(size, 0.25)
        self.assertLessEqual(len(cells), MAX_CELLS)
