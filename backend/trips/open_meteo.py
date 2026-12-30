"""Say which Open-Meteo forecasts a plan needs, and read the ones we are sent.

The browser makes the calls. Open-Meteo counts requests by address, and hosted
servers share theirs with strangers who can use up the day's allowance.
"""

from dataclasses import dataclass, field
from datetime import timedelta, timezone

from .risk import Weather

# The browser sends each place's values in this order (see frontend/src/weather.ts).
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
HOUR = 3600


@dataclass(frozen=True)
class Forecast:
    """One place's hourly values, looked up by UTC timestamp."""

    timezone: str
    hours: dict = field(repr=False)  # timestamp -> values in FIELDS order

    def at(self, when):
        """Weather for the hour in which the truck arrives.

        Steady wind is a reading at the start of the hour. Gusts, rain and snow
        cover the hour before their timestamp, so they come from its end.
        """
        start = int(when.timestamp()) // HOUR * HOUR
        nothing = (None,) * len(FIELDS)
        wind = self.hours.get(start, nothing)[0]
        _, gust, rain, showers, snow = self.hours.get(start + HOUR, nothing)
        # Rounding stops float errors such as 0.1 + 0.2 from crossing an edge.
        total_rain = None if None in (rain, showers) else round(rain + showers, 3)
        return Weather(wind, gust, total_rain, snow)


def place_key(lat, lon):
    # About half a mile, well inside one forecast square. The same route can come
    # back a few metres different, and this lets the browser reuse its weather.
    return round(lat, 2), round(lon, 2)


def places_needed(points):
    """Each place once, in a fixed order, so the forecasts can come back as a list."""
    return list(dict.fromkeys(place_key(lat, lon) for lat, lon in points))


def hours_needed(start_utc, end_utc):
    """The API reads start_hour and end_hour as each place's local time.

    US local time is up to 10 hours behind UTC, so start early enough for them all.
    """
    start = start_utc.astimezone(timezone.utc) - timedelta(hours=10)
    # One hour for the part-hour this drops, one because gusts and rain are read
    # from the end of the hour.
    end = end_utc.astimezone(timezone.utc) + timedelta(hours=2)
    return {
        "start_hour": start.strftime("%Y-%m-%dT%H:00"),
        "end_hour": end.strftime("%Y-%m-%dT%H:00"),
    }


def read_forecast(sent):
    """Turn {timezone, start, values} from the browser into a Forecast.

    None means that place's weather never arrived. Bad data raises KeyError,
    TypeError or ValueError.
    """
    if sent is None:
        return None
    columns = [[None if v is None else float(v) for v in column] for column in sent["values"]]
    if len(columns) != len(FIELDS):
        raise ValueError("Wrong number of weather fields")
    start = int(sent["start"])
    rows = zip(*columns)
    return Forecast(str(sent["timezone"]), {start + i * HOUR: row for i, row in enumerate(rows)})
