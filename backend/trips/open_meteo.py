"""Fetch hourly forecasts from Open-Meteo."""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta, timezone

import requests

from .risk import Weather

URL = "https://api.open-meteo.com/v1/forecast"
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
BATCH_SIZE = 50
PARALLEL_REQUESTS = 6
TIMEOUT_SECONDS = 10
CACHE_SECONDS = 3600
CACHE_MAX_PLACES = 5000
HOUR = 3600


class WeatherUnavailable(Exception):
    """Open-Meteo couldn't be reached or gave no usable answer."""


class WeatherLimitReached(WeatherUnavailable):
    """Open-Meteo says we've sent too many requests."""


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


_cache = {}  # (lat, lon) -> (time fetched, first hour, last hour, Forecast)


def fetch_forecasts(places, start_utc, end_utc):
    """Return one Forecast per (lat, lon), or None where the weather is missing."""
    places = [_key(place) for place in places]
    found = {place: _cached(place, start_utc, end_utc) for place in set(places)}
    missing = [place for place in dict.fromkeys(places) if found[place] is None]
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]

    if batches:
        with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
            results = pool.map(lambda b: _fetch_batch(b, start_utc, end_utc), batches)
            for batch, forecasts in zip(batches, results):
                found.update(zip(batch, forecasts))
        if not any(found.values()):
            raise WeatherUnavailable("The weather service isn't responding")
        _remember({p: found[p] for p in missing if found[p]}, start_utc, end_utc)
    return [found[place] for place in places]


def lookup_timezone(lat, lon):
    params = {"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 1}
    return _get(params)["timezone"]


def _key(place):
    return round(place[0], 4), round(place[1], 4)


def _fetch_batch(places, start_utc, end_utc):
    # The API reads start_hour and end_hour as each place's local time. US local
    # time is up to 10 hours behind UTC, so start early enough to cover them all.
    start = start_utc.astimezone(timezone.utc) - timedelta(hours=10)
    end = end_utc.astimezone(timezone.utc) + timedelta(hours=1)
    params = {
        "latitude": ",".join(str(lat) for lat, _ in places),
        "longitude": ",".join(str(lon) for _, lon in places),
        "hourly": ",".join(FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "auto",
        "start_hour": start.strftime("%Y-%m-%dT%H:00"),
        "end_hour": end.strftime("%Y-%m-%dT%H:00"),
    }
    try:
        data = _get(params)
        answers = data if isinstance(data, list) else [data]
        if len(answers) != len(places):
            raise WeatherUnavailable("The weather service skipped some places")
        return [_parse(answer) for answer in answers]
    except WeatherLimitReached:
        raise
    except (WeatherUnavailable, KeyError, TypeError):
        return [None] * len(places)


def _parse(answer):
    hourly = answer["hourly"]
    rows = zip(*(hourly[name] for name in FIELDS))
    return Forecast(answer["timezone"], dict(zip(hourly["time"], rows)))


def _get(params):
    """Call Open-Meteo, retrying once."""
    for attempt in range(2):
        try:
            response = requests.get(URL, params=params, timeout=TIMEOUT_SECONDS)
            if response.status_code == 429:
                raise WeatherLimitReached("The weather service's limit was reached")
            response.raise_for_status()
            return response.json()
        except requests.RequestException as error:
            if attempt == 1:
                raise WeatherUnavailable("The weather service isn't responding") from error


def _cached(place, start_utc, end_utc):
    entry = _cache.get(place)
    if entry is None:
        return None
    fetched, first, last, forecast = entry
    is_fresh = time.time() - fetched < CACHE_SECONDS
    return forecast if is_fresh and first <= start_utc and end_utc <= last else None


def _remember(forecasts, start_utc, end_utc):
    if len(_cache) + len(forecasts) > CACHE_MAX_PLACES:
        _cache.clear()
    now = time.time()
    for place, forecast in forecasts.items():
        _cache[place] = (now, start_utc, end_utc, forecast)
