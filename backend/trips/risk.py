"""Turn the weather at one checkpoint into a risk level."""

from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self):
        return self.name.replace("_", " ").title()


# Gusts are what push a trailer over, and US wind warnings line up with them.
# Set to False to classify on steady wind instead.
USE_GUSTS = True

# Where Moderate, High, Severe and No Travel begin. A value on an edge takes the
# higher level, except No Travel for rain and snow, which must be exceeded.
WIND_EDGES = (25, 35, 45, 55)
RAIN_EDGES = (0.10, 0.25, 0.50, 1.00)
SNOW_EDGES = (0.5, 1.0, 2.0, 3.0)

SEVERE_LOAD_LB = 40_000  # above this, High wind becomes Severe
NO_TRAVEL_LOAD_LB = 30_000  # above this, Severe wind becomes No Travel


@dataclass(frozen=True)
class Weather:
    """Conditions at one place and hour. None means the forecast had no value."""

    wind_mph: float | None
    gust_mph: float | None
    rain_in_hr: float | None
    snow_in_hr: float | None

    @property
    def is_complete(self):
        values = (self.wind_mph, self.gust_mph, self.rain_in_hr, self.snow_in_hr)
        return None not in values


@dataclass(frozen=True)
class Assessment:
    level: Level | None  # None means Unknown
    reason: str


def wind_level(mph, load_lb):
    level = Level(sum(mph >= edge for edge in WIND_EDGES))
    if level == Level.SEVERE and load_lb > NO_TRAVEL_LOAD_LB:
        return Level.NO_TRAVEL
    if level == Level.HIGH and load_lb > SEVERE_LOAD_LB:
        return Level.SEVERE
    return level


def rain_level(inches_per_hour):
    return _precipitation_level(inches_per_hour, RAIN_EDGES)


def snow_level(inches_per_hour):
    return _precipitation_level(inches_per_hour, SNOW_EDGES)


def _precipitation_level(amount, edges):
    *lower_edges, no_travel_edge = edges
    if amount > no_travel_edge:
        return Level.NO_TRAVEL
    return Level(sum(amount >= edge for edge in lower_edges))


def assess(weather, load_lb):
    """Overall level is the worst of wind, rain and snow. Any gap means Unknown."""
    if weather is None or not weather.is_complete:
        return Assessment(None, "Weather data is missing here")

    wind = max(weather.wind_mph, weather.gust_mph) if USE_GUSTS else weather.wind_mph
    base_wind_level = wind_level(wind, load_lb=0)
    loaded_wind_level = wind_level(wind, load_lb)

    wind_name = "Gusts" if USE_GUSTS and weather.gust_mph >= weather.wind_mph else "Wind"
    wind_reason = f"{wind_name} of {wind:.1f} mph"
    if loaded_wind_level > base_wind_level:
        wind_reason += f" with a {load_lb:,.0f} lb load"

    # max() keeps the first of equals, so wind explains a tie before rain or snow.
    level, reason = max(
        (loaded_wind_level, wind_reason),
        (rain_level(weather.rain_in_hr), f"Rain of {weather.rain_in_hr:.2f} in/hr"),
        (snow_level(weather.snow_in_hr), f"Snow of {weather.snow_in_hr:.2f} in/hr"),
        key=lambda item: item[0],
    )
    if level == Level.LOW:
        reason = "No significant wind, rain or snow"
    return Assessment(level, reason)
