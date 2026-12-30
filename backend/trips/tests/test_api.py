import gzip
import json
from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import patch

from django.test import SimpleTestCase

from trips import tomtom
from trips.open_meteo import HOUR
from trips.tests.test_detours import A, B, NORTH, SOUTH, STRAIGHT, route

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
CALM = (10, 15, 0, 0, 0)


def forecast(values=CALM, changes_at=None, later=None):
    """The same weather every hour, or new weather from an hour onwards."""
    rows = [
        later if changes_at is not None and i >= changes_at else values for i in range(24 * 14)
    ]
    return {
        "timezone": "America/Chicago",
        "start": int(NOW.timestamp()),
        "values": list(zip(*rows)),
    }


def gusts(mph):
    return forecast((10, mph, 0, 0, 0))


class PlanTests(SimpleTestCase):
    """Three routes: straight (2 h), north (2.5 h) and south (3 h)."""

    def setUp(self):
        self.routes = [route(STRAIGHT, 2), route(NORTH, 2.5), route(SOUTH, 3)]
        self.weather = lambda lat, lon: forecast()
        patcher = patch("trips.planner._now", lambda: NOW)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch("trips.tomtom.find_routes", side_effect=lambda *a, **k: self.routes)
        self.find_routes = patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, url, body):
        return self.client.post(url, json.dumps(body), content_type="application/json")

    def ask_routes(self, **changes):
        body = {
            "origin": {"label": "A", "lat": A[0], "lon": A[1]},
            "destination": {"label": "B", "lat": B[0], "lon": B[1]},
            "departure_local": "2027-01-02T06:00",
            "origin_timezone": "America/Chicago",
            "load_lb": 20_000,
            "spacing_miles": 25,
        } | changes
        return self.post("/api/routes", body)

    def plan(self, **changes):
        """Both calls, with self.weather standing in for what the browser fetches."""
        response = self.ask_routes(**changes)
        self.assertEqual(response.status_code, 200, response.content)
        found = response.json()
        self.asked_weather = found["weather"]
        forecasts = [self.weather(*place) for place in self.asked_weather["places"]]
        response = self.post("/api/plan", {"draft": found["draft"], "forecasts": forecasts})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def storm_on_the_straight_road(self, mph):
        """Leaves out both ends, which all three routes share."""
        self.weather = lambda lat, lon: gusts(
            mph if abs(lat - 40) < 0.01 and -91.6 < lon < -90.4 else 15
        )

    def test_full_plan(self):
        plan = self.plan()
        self.assertEqual(plan["departure_utc"], "2027-01-02T12:00:00Z")  # 6 AM in Chicago
        self.assertEqual(plan["recommended_route_id"], "a")
        self.assertIn("fastest route", plan["recommendation"])
        self.assertEqual(plan["warnings"], [])
        self.assertEqual([r["minutes_vs_fastest"] for r in plan["routes"]], [0, 30, 60])
        for item in plan["routes"]:
            stops = item["checkpoints"]
            self.assertEqual(stops[0]["mile"], 0)
            self.assertEqual(stops[0]["eta_utc"], plan["departure_utc"])
            self.assertAlmostEqual(
                sum(item["miles_by_level"].values()), item["distance_miles"], delta=1
            )

    def test_heatmap_has_every_slider_hour_from_departure(self):
        # Calm until 30 hours after departure (which is 24 hours after NOW).
        self.weather = lambda lat, lon: forecast(changes_at=54, later=(10, 50, 0, 0, 0))
        heatmap = self.plan()["heatmap"]
        levels = heatmap["cells"][0]["levels"]
        self.assertEqual(len(levels), 49)
        self.assertEqual(heatmap["hours"], 49)
        # Gusts are read from the end of the hour, so hour 29 already shows them.
        self.assertEqual((levels[28], levels[29], levels[48]), (0, 3, 3))

    def test_weather_hours_cover_the_slider(self):
        self.plan()
        # 12:00 UTC departure, less 10 hours for local time, to 49 + 2 hours later.
        self.assertEqual(self.asked_weather["start_hour"], "2027-01-02T02:00")
        self.assertEqual(self.asked_weather["end_hour"], "2027-01-04T15:00")

    def test_weather_hours_cover_a_long_drive(self):
        slow = [*STRAIGHT[:-1], replace(STRAIGHT[-1], seconds=60 * HOUR)]
        self.routes = [route(slow, 60)]
        self.plan()
        self.assertEqual(self.asked_weather["end_hour"], "2027-01-05T02:00")

    def test_safer_route_says_what_it_avoids_and_costs(self):
        self.storm_on_the_straight_road(38)
        plan = self.plan()
        self.assertEqual(plan["recommended_route_id"], "b")
        self.assertRegex(
            plan["recommendation"],
            r"^Avoids \d+ High miles\. Takes 30 min longer than the fastest\.$",
        )

    def test_says_when_the_fastest_route_is_mild(self):
        self.storm_on_the_straight_road(28)
        text = self.plan()["recommendation"]
        self.assertIn("Lower average risk (0.00 against", text)
        self.assertTrue(text.endswith("The fastest route has no High or worse miles."))

    def test_says_when_the_best_route_still_has_severe_miles(self):
        self.weather = lambda lat, lon: gusts(50)
        plan = self.plan()
        self.assertEqual(plan["recommended_route_id"], "a")
        self.assertRegex(plan["warnings"][0], r"still has \d+ Severe miles")

    def test_heavier_load_raises_the_level(self):
        self.storm_on_the_straight_road(38)
        levels = {c["level"] for c in self.plan(load_lb=45_000)["routes"][0]["checkpoints"]}
        self.assertEqual(levels, {"low", "severe"})

    def test_segments_join_into_the_whole_road(self):
        self.weather = lambda lat, lon: gusts(38 if lon < -91 else 15)
        segments = self.plan()["routes"][0]["segments"]
        self.assertEqual([s["level"] for s in segments], ["low", "high"])
        self.assertEqual(segments[0]["line"][-1], segments[1]["line"][0])
        self.assertEqual(segments[0]["line"][0], [A[1], A[0]])
        self.assertEqual(segments[-1]["line"][-1], [B[1], B[0]])

    def test_no_safe_route(self):
        self.weather = lambda lat, lon: gusts(60)
        plan = self.plan()
        self.assertIsNone(plan["recommended_route_id"])
        self.assertIn("Delay your trip", plan["recommendation"])

    def test_missing_weather_is_unknown_and_not_recommended(self):
        self.weather = lambda lat, lon: None if abs(lat - 40) < 0.01 else forecast()
        plan = self.plan()
        # Every route starts and ends on the 40th parallel, so all have a gap.
        self.assertIsNone(plan["recommended_route_id"])
        self.assertIn("Not enough weather data", plan["recommendation"])
        self.assertEqual(plan["routes"][0]["checkpoints"][0]["level"], "unknown")
        self.assertIsNone(plan["routes"][0]["checkpoints"][0]["gust_mph"])

    def test_detours_fill_in_missing_routes(self):
        answers = [[route(STRAIGHT, 2)], [route(NORTH, 2.5)], [route(SOUTH, 2.8)]]
        self.find_routes.side_effect = answers
        self.assertEqual(len(self.plan()["routes"]), 3)
        self.assertEqual(self.find_routes.call_count, 3)

    def test_failed_detours_are_skipped_with_a_warning(self):
        self.find_routes.side_effect = [
            [route(STRAIGHT, 2)],
            tomtom.NoRouteFound("no"),
            tomtom.RoutingLimitReached("no"),
        ]
        plan = self.plan()
        self.assertEqual(len(plan["routes"]), 1)
        self.assertEqual(plan["warnings"], ["Only 1 route was found for this trip."])

    def test_long_drive_warning(self):
        self.routes = [route(STRAIGHT, 12), route(NORTH, 12.5), route(SOUTH, 13)]
        self.assertIn("non-stop driving", self.plan()["warnings"][0])

    def test_too_many_checkpoints(self):
        with patch("trips.planner.MAX_CHECKPOINTS", 5):
            self.assertIn("wider spacing", self.ask_routes().json()["message"])
            self.assertIn("shorter", self.ask_routes(spacing_miles=50).json()["message"])

    def test_checkpoints_and_cells_share_the_weather_limit(self):
        with patch("trips.planner.MAX_PLACES", 60):
            self.plan(spacing_miles=10)
        self.assertLessEqual(len(self.asked_weather["places"]), 60)

    def test_bad_input(self):
        place = {"label": "A", "lat": A[0], "lon": A[1]}
        cases = (
            {"origin": None},
            {"origin": {"lat": "40", "lon": -90}},
            {"origin": {"lat": 400, "lon": -90}},
            {"destination": place},
            {"load_lb": -1},
            {"load_lb": 45_001},
            {"load_lb": "heavy"},
            {"load_lb": True},
            {"spacing_miles": 30},
            {"spacing_miles": [25]},
            {"departure_local": None},
            {"origin_timezone": None},
            {"origin_timezone": "Mars/Base"},
            {"origin_timezone": "../secrets"},
            {"departure_local": "soon"},
            {"departure_local": "2027-01-02T06:00Z"},
            {"departure_local": "2027-01-01T05:00"},  # an hour ago in Chicago
            {"departure_local": "2027-01-12T06:00"},  # over 10 days ahead
        )
        for changes in cases:
            with self.subTest(changes=changes):
                response = self.ask_routes(**changes)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["code"], "invalid_trip")
        for body in ("", "[]", "{"):
            for url in ("/api/routes", "/api/plan"):
                response = self.client.post(url, body, content_type="application/json")
                self.assertEqual(response.status_code, 400)

    def test_compressed_weather(self):
        found = self.ask_routes().json()
        forecasts = [forecast()] * len(found["weather"]["places"])
        body = json.dumps({"draft": found["draft"], "forecasts": forecasts}).encode()

        def send(data):
            return self.client.post(
                "/api/plan", data, content_type="application/json", headers={"Content-Encoding": "gzip"}
            )

        self.assertEqual(send(gzip.compress(body)).status_code, 200)
        self.assertEqual(send(b"not gzip").status_code, 400)
        with patch("trips.views.MAX_JSON_BYTES", 1000):  # cut short, so not valid JSON
            self.assertEqual(send(gzip.compress(body)).status_code, 400)

    def test_damaged_draft_or_weather(self):
        found = self.ask_routes().json()
        draft = found["draft"]
        good = [forecast()] * len(found["weather"]["places"])
        no_line = {**draft["routes"][0], "line": []}
        cases = (
            (None, good),
            ({}, good),
            (draft | {"routes": []}, good),
            (draft | {"routes": [no_line]}, good),
            (draft | {"departure": "soon"}, good),
            (draft, None),
            (draft, good[1:]),  # one place short
            (draft, [{}, *good[1:]]),
            (draft, [forecast() | {"values": [["windy"]] * 5}, *good[1:]]),
        )
        for sent_draft, forecasts in cases:
            with self.subTest(draft=sent_draft, forecasts=str(forecasts)[:60]):
                response = self.post("/api/plan", {"draft": sent_draft, "forecasts": forecasts})
                self.assertEqual(response.status_code, 400)

    def test_leaving_now_is_allowed(self):
        self.assertEqual(
            self.plan(departure_local="2027-01-01T05:58")["departure_utc"], "2027-01-01T12:00:00Z"
        )

    def test_routing_service_failing(self):
        cases = (
            (tomtom.NoRouteFound("x"), 422),
            (tomtom.RoutingLimitReached("x"), 429),
            (tomtom.RoutingUnavailable("x"), 503),
        )
        for error, status in cases:
            with self.subTest(error=error), patch("trips.tomtom.find_routes", side_effect=error):
                self.assertEqual(self.ask_routes().status_code, status)


class GeocodeTests(SimpleTestCase):
    def test_search(self):
        found = [{"label": "Denver, CO", "lat": 39.7, "lon": -105.0}]
        with patch("trips.tomtom.search_address", return_value=found):
            self.assertEqual(self.client.get("/api/geocode?q=denver").json(), found)

    def test_empty_search(self):
        self.assertEqual(self.client.get("/api/geocode?q=+").status_code, 400)
