from datetime import datetime, timezone
from unittest.mock import Mock, patch

import requests
from django.test import SimpleTestCase

from trips import open_meteo
from trips.open_meteo import (
    HOUR,
    WeatherLimitReached,
    WeatherUnavailable,
    fetch_forecasts,
)
from trips.risk import Level, Weather, assess

START = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
END = datetime(2027, 1, 2, 18, tzinfo=timezone.utc)
TWO = datetime(2027, 1, 2, 14, tzinfo=timezone.utc)


def answer(first_hour=START, zone="America/Chicago", hours=10, **changes):
    """One place's reply. Values count up by hour so mix-ups show."""
    first = int(first_hour.timestamp())
    hourly = {
        "time": [first + i * HOUR for i in range(hours)],
        "wind_speed_10m": [10 + i for i in range(hours)],
        "wind_gusts_10m": [20 + i for i in range(hours)],
        "rain": [i / 100 for i in range(hours)],
        "showers": [0] * hours,
        "snowfall": [i / 10 for i in range(hours)],
    }
    return {"timezone": zone, "hourly": hourly | changes}


def reply(data, status=200):
    response = Mock(status_code=status)
    response.json.return_value = data
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(str(status))
    return response


class OpenMeteoTests(SimpleTestCase):
    def setUp(self):
        open_meteo._cache.clear()
        patcher = patch("trips.open_meteo.requests.get")
        self.get = patcher.start()
        self.addCleanup(patcher.stop)

    def fetch(self, *places):
        return fetch_forecasts(places or [(41.9, -87.6)], START, END)

    def test_arrival_inside_an_hour(self):
        self.get.return_value = reply(answer())
        weather = self.fetch()[0].at(TWO.replace(minute=20))
        # Steady wind from 14:00 (12); the rest from 15:00.
        self.assertEqual(weather, Weather(12, 23, 0.03, 0.3))

    def test_rain_includes_showers_without_float_errors(self):
        self.get.return_value = reply(answer(rain=[0.1] * 10, showers=[0.15] * 10))
        weather = self.fetch()[0].at(TWO)
        self.assertEqual(weather.rain_in_hr, 0.25)
        self.assertEqual(assess(weather, 0).level, Level.HIGH)

    def test_places_whose_data_starts_at_different_hours(self):
        later = START.replace(hour=13)
        self.get.return_value = reply([answer(), answer(later, "America/Denver")])
        chicago, denver = self.fetch((41.9, -87.6), (39.7, -105.0))
        self.assertEqual(chicago.at(TWO).wind_mph, 12)
        self.assertEqual(denver.at(TWO).wind_mph, 11)
        self.assertEqual(denver.timezone, "America/Denver")

    def test_gaps_become_unknown(self):
        self.get.return_value = reply(answer(showers=[None] * 10))
        self.assertIsNone(assess(self.fetch()[0].at(TWO), 0).level)

    def test_hours_outside_the_forecast_are_unknown(self):
        self.get.return_value = reply(answer(hours=2))
        self.assertFalse(self.fetch()[0].at(END).is_complete)

    def test_splits_into_batches_and_keeps_the_order(self):
        def by_place(url, params, timeout):
            lats = [float(lat) for lat in params["latitude"].split(",")]
            self.assertLessEqual(len(lats), open_meteo.BATCH_SIZE)
            return reply([answer(wind_speed_10m=[lat] * 10) for lat in lats])

        self.get.side_effect = by_place
        places = [(30 + i / 10, -90) for i in range(120)]
        winds = [f.at(TWO).wind_mph for f in self.fetch(*places)]
        self.assertEqual(winds, [round(lat, 4) for lat, _ in places])
        self.assertEqual(self.get.call_count, 3)

    def test_second_plan_reuses_the_weather(self):
        self.get.return_value = reply(answer())
        self.fetch()
        self.fetch()
        self.assertEqual(self.get.call_count, 1)

    def test_retries_once(self):
        self.get.side_effect = [requests.Timeout(), reply(answer())]
        self.assertIsNotNone(self.fetch()[0])

    def test_one_failed_batch_leaves_those_places_unknown(self):
        def first_batch_fails(url, params, timeout):
            lats = params["latitude"].split(",")
            if lats[0] == "30.0":
                raise requests.Timeout()
            return reply([answer() for _ in lats])

        self.get.side_effect = first_batch_fails
        forecasts = self.fetch(*[(30 + i / 10, -90) for i in range(60)])
        self.assertEqual([f is None for f in forecasts], [True] * 50 + [False] * 10)

    def test_total_failure_is_an_error(self):
        self.get.side_effect = requests.ConnectionError()
        with self.assertRaises(WeatherUnavailable):
            self.fetch()

    def test_limit_reached_is_not_retried(self):
        self.get.return_value = reply({}, status=429)
        with self.assertRaises(WeatherLimitReached):
            self.fetch()
        self.assertEqual(self.get.call_count, 1)
