from datetime import datetime, timezone
from unittest.mock import Mock, patch

import requests
from django.test import SimpleTestCase, override_settings

from trips.checkpoints import place_checkpoints
from trips.tomtom import (
    NoRouteFound,
    RoutingLimitReached,
    RoutingUnavailable,
    find_routes,
    search_address,
)

DEPARTURE = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
PLACES = [(40.0, -90.0), (40.0, -94.0)]
MILE = 1609.344


def road(*names):
    return [
        {
            "sectionType": "IMPORTANT_ROAD_STRETCH",
            "importantRoadStretchIndex": i,
            "roadNumbers": [{"text": name}],
        }
        for i, name in enumerate(names)
    ]


def route(legs=((-90, -91, -92, -93, -94),), progress=None, sections=()):
    """A hand-written 200 mile, 4 hour route heading west."""
    return {
        "summary": {"lengthInMeters": 200 * MILE, "travelTimeInSeconds": 14400},
        "legs": [
            {"points": [{"latitude": 40.0, "longitude": lon} for lon in leg]} for leg in legs
        ],
        "progress": progress
        or [
            {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
            {"pointIndex": 4, "distanceInMeters": 200 * MILE, "travelTimeInSeconds": 14400},
        ],
        "sections": list(sections),
    }


def reply(data, status=200):
    response = Mock(status_code=status)
    response.json.return_value = data
    return response


@override_settings(TOMTOM_API_KEY="test-key")
class TomTomTests(SimpleTestCase):
    def setUp(self):
        patcher = patch("trips.tomtom.requests.get")
        self.get = patcher.start()
        self.addCleanup(patcher.stop)

    def find(self, *routes, load_lb=45_000):
        self.get.return_value = reply({"routes": list(routes)})
        return find_routes(PLACES, DEPARTURE, load_lb)

    def test_asks_for_a_loaded_truck(self):
        self.find(route())
        params = self.get.call_args.kwargs["params"]
        self.assertEqual(params["travelMode"], "truck")
        self.assertEqual(params["vehicleWeight"], 36287)  # 80,000 lb in kg
        self.assertEqual(params["departAt"], "2027-01-02T12:00:00Z")
        self.assertIn("40.000000,-90.000000:40.000000,-94.000000", self.get.call_args.args[0])

    def test_every_road_point_gets_miles_and_time(self):
        track = self.find(route())[0].track
        self.assertEqual([round(p.mile) for p in track], [0, 50, 100, 150, 200])
        self.assertEqual([round(p.seconds) for p in track], [0, 3600, 7200, 10800, 14400])
        self.assertEqual([p.lon for p in track], [-90, -91, -92, -93, -94])

    def test_checkpoints_use_the_timing_between_points(self):
        slow_start = [
            {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
            {"pointIndex": 2, "distanceInMeters": 100 * MILE, "travelTimeInSeconds": 10800},
            {"pointIndex": 4, "distanceInMeters": 200 * MILE, "travelTimeInSeconds": 14400},
        ]
        track = self.find(route(progress=slow_start))[0].track
        etas = [c.eta for c in place_checkpoints(track, 50, DEPARTURE)]
        minutes = [round((eta - DEPARTURE).total_seconds() / 60) for eta in etas]
        self.assertEqual(minutes, [0, 90, 180, 210, 240])

    def test_a_detour_point_does_not_break_the_line(self):
        # The point where two legs meet appears in both.
        two_legs = route(
            legs=((-90, -91, -92), (-92, -93, -94)),
            progress=[
                {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
                {"pointIndex": 5, "distanceInMeters": 200 * MILE, "travelTimeInSeconds": 14400},
            ],
        )
        miles = [round(p.mile) for p in self.find(two_legs)[0].track]
        self.assertEqual(miles, [0, 50, 100, 100, 150, 200])

    def test_label_uses_the_main_roads(self):
        both_ways = road("I-80 W", "I-80 E", "I-76 W", "US-6")
        self.assertEqual(self.find(route(sections=both_ways))[0].label, "via I-80, I-76")
        self.assertEqual(self.find(route())[0].label, "Local roads")

    def test_no_route(self):
        for code in ("NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"):
            self.get.return_value = reply({"detailedError": {"code": code}}, 400)
            with self.subTest(code=code), self.assertRaises(NoRouteFound):
                find_routes(PLACES, DEPARTURE, 0)

    def test_limit_reached(self):
        self.get.return_value = reply({}, 429)
        with self.assertRaises(RoutingLimitReached):
            find_routes(PLACES, DEPARTURE, 0)

    def test_other_failures(self):
        for answer in (reply({}, 403), reply({}, 500), reply({}), reply({"routes": [{}]})):
            self.get.return_value = answer
            with self.subTest(status=answer.status_code), self.assertRaises(RoutingUnavailable):
                find_routes(PLACES, DEPARTURE, 0)

    def test_errors_never_carry_the_key(self):
        self.get.side_effect = requests.ConnectionError("https://example.test?key=test-key")
        with self.assertRaises(RoutingUnavailable) as caught:
            find_routes(PLACES, DEPARTURE, 0)
        self.assertNotIn("test-key", str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)

    def test_address_search(self):
        denver = {
            "address": {"freeformAddress": "Denver, CO"},
            "position": {"lat": 39.74, "lon": -104.99},
        }
        self.get.return_value = reply({"results": [denver, denver]})  # it does repeat places
        self.assertEqual(
            search_address("denver / co"), [{"label": "Denver, CO", "lat": 39.74, "lon": -104.99}]
        )
        self.assertIn("denver%20%2F%20co.json", self.get.call_args.args[0])
        self.assertEqual(self.get.call_args.kwargs["params"]["countrySet"], "US")
