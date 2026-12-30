from datetime import datetime, timezone

from django.test import SimpleTestCase

from trips.open_meteo import hours_needed, places_needed, read_forecast
from trips.risk import Level, Weather, assess

START = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
END = datetime(2027, 1, 2, 18, tzinfo=timezone.utc)
TWO = datetime(2027, 1, 2, 14, tzinfo=timezone.utc)


def sent(first_hour=START, zone="America/Chicago", hours=10, rain=None, showers=None):
    """One place's weather from the browser. Values count up by hour so mix-ups show."""
    return {
        "timezone": zone,
        "start": int(first_hour.timestamp()),
        "values": [
            [10 + i for i in range(hours)],
            [20 + i for i in range(hours)],
            rain or [i / 100 for i in range(hours)],
            showers or [0] * hours,
            [i / 10 for i in range(hours)],
        ],
    }


class ReadForecastTests(SimpleTestCase):
    def test_arrival_inside_an_hour(self):
        weather = read_forecast(sent()).at(TWO.replace(minute=20))
        # Steady wind from 14:00 (12); the rest from 15:00.
        self.assertEqual(weather, Weather(12, 23, 0.03, 0.3))

    def test_rain_includes_showers_without_float_errors(self):
        weather = read_forecast(sent(rain=[0.1] * 10, showers=[0.15] * 10)).at(TWO)
        self.assertEqual(weather.rain_in_hr, 0.25)
        self.assertEqual(assess(weather, 0).level, Level.HIGH)

    def test_places_whose_data_starts_at_different_hours(self):
        chicago = read_forecast(sent())
        denver = read_forecast(sent(START.replace(hour=13), "America/Denver"))
        self.assertEqual(chicago.at(TWO).wind_mph, 12)
        self.assertEqual(denver.at(TWO).wind_mph, 11)
        self.assertEqual(denver.timezone, "America/Denver")

    def test_gaps_become_unknown(self):
        weather = read_forecast(sent(showers=[None] * 10)).at(TWO)
        self.assertIsNone(assess(weather, 0).level)

    def test_hours_outside_the_forecast_are_unknown(self):
        self.assertFalse(read_forecast(sent(hours=2)).at(END).is_complete)

    def test_weather_that_never_arrived(self):
        self.assertIsNone(read_forecast(None))


class WeatherNeededTests(SimpleTestCase):
    def test_nearby_points_share_a_place(self):
        points = [(41.9, -87.6), (39.7, -105.0), (41.9001, -87.5999)]
        self.assertEqual(places_needed(points), [(41.9, -87.6), (39.7, -105.0)])

    def test_hours_reach_every_us_time_zone(self):
        self.assertEqual(
            hours_needed(START, END.replace(minute=30)),
            {"start_hour": "2027-01-02T02:00", "end_hour": "2027-01-02T20:00"},
        )
