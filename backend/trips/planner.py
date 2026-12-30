"""Plan a trip: routes, the weather along them, and which one to take.

This takes two calls, because the browser fetches the weather in between:
1. find_trip_routes returns a draft (roads, checkpoints and heatmap cells) and the
   weather it needs.
2. score_trip takes the draft back with the weather, and picks a route.
The server keeps nothing between the two.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import groupby
from zoneinfo import ZoneInfo

from . import open_meteo, tomtom
from .checkpoints import Checkpoint, TrackPoint, cut_track, place_checkpoints
from .corridor import MAX_CELLS, build_cells
from .detours import detour_points, keep_distinct, turns_back
from .ranking import rank_routes, score_route, why_none_recommended
from .risk import Level, assess
from .simplify import simplify

ROUTES_WANTED = 3
# Open-Meteo allows each driver 600 places a minute. Checkpoints come first, since they decide
# the route; the heatmap uses what is left, with bigger cells if it must.
MAX_PLACES = 595
MAX_CHECKPOINTS = 450
MAX_DAYS_AHEAD = 10  # the forecast runs 16 days, which leaves room for any US trip
SLIDER_HOURS = 49  # 0 to 48
LONG_DRIVE_HOURS = 11  # the most a US driver may drive before resting
PAST_GRACE = timedelta(minutes=10)


class InvalidTrip(Exception):
    """The trip can't be planned as asked. The message is shown to the driver."""


@dataclass(frozen=True)
class Trip:
    origin: tuple  # (lat, lon)
    destination: tuple
    departure_local: datetime  # no time zone: it is the origin's clock
    origin_timezone: str
    load_lb: float
    spacing_miles: int


def find_trip_routes(trip):
    departure = _departure_utc(trip.departure_local, trip.origin_timezone)
    routes = _choose_routes(trip, departure)
    stops = [place_checkpoints(r.track, trip.spacing_miles, departure) for r in routes]
    stop_count = sum(map(len, stops))
    if stop_count > MAX_CHECKPOINTS:
        raise InvalidTrip(
            "This trip is too long to plan. Try a shorter one."
            if trip.spacing_miles == 50
            else "This trip has too many checkpoints. Choose a wider spacing."
        )
    cell_degrees, cells = build_cells(
        [route.track for route in routes], min(MAX_CELLS, MAX_PLACES - stop_count)
    )
    last_arrival = max(route_stops[-1].eta for route_stops in stops)
    last_hour = max(departure + timedelta(hours=SLIDER_HOURS), last_arrival)
    return {
        "draft": {
            "departure": int(departure.timestamp()),
            "origin_timezone": trip.origin_timezone,
            "load_lb": trip.load_lb,
            "cell_degrees": cell_degrees,
            "cells": cells,
            "routes": [_draft_route(*pair) for pair in zip(routes, stops)],
        },
        "weather": {
            "places": open_meteo.places_needed(_points(stops, cells)),
            **open_meteo.hours_needed(departure, last_hour),
        },
    }


def score_trip(draft, sent_forecasts):
    try:
        departure, load_lb, routes, stops, cells = _read_draft(draft)
        places = open_meteo.places_needed(_points(stops, cells))
        forecasts = dict(
            zip(places, map(open_meteo.read_forecast, sent_forecasts), strict=True)
        )
        origin_timezone, cell_degrees = str(draft["origin_timezone"]), draft["cell_degrees"]
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as error:
        raise InvalidTrip("The trip data is damaged. Plan the trip again.") from error

    def forecast_for(lat, lon):
        return forecasts[open_meteo.place_key(lat, lon)]

    assessed = [
        [_assess_stop(stop, forecast_for(stop.lat, stop.lon), load_lb) for stop in route_stops]
        for route_stops in stops
    ]
    scores = [
        score_route(
            [(item["level"], stop.covers_miles) for item, stop in zip(items, route_stops)],
            round(route.duration_seconds / 60),
        )
        for route, route_stops, items in zip(routes, stops, assessed)
    ]
    order = rank_routes(scores)
    refusal = why_none_recommended(scores)
    best = None if refusal else order[0]

    return {
        "departure_utc": _iso(departure),
        "origin_timezone": origin_timezone,
        "recommended_route_id": None if best is None else _route_id(best),
        "recommendation": refusal or _recommend(scores, best),
        "warnings": _warnings(scores, best),
        "routes": [
            _route_json(i, routes[i], stops[i], assessed[i], scores, order)
            for i in range(len(routes))
        ],
        "heatmap": {
            "start_utc": _iso(departure),
            "hours": SLIDER_HOURS,
            "cell_degrees": cell_degrees,
            "cells": [
                {
                    "lat": lat,
                    "lon": lon,
                    "levels": _cell_levels(forecast_for(lat, lon), departure, load_lb),
                }
                for lat, lon in cells
            ],
        },
    }


def _points(stops, cells):
    return [*((stop.lat, stop.lon) for route_stops in stops for stop in route_stops), *cells]


def _draft_route(route, stops):
    line = simplify([(point.lon, point.lat, point.mile) for point in route.track])
    return {
        "label": route.label,
        "distance_miles": route.distance_miles,
        "duration_seconds": route.duration_seconds,
        "line": [[round(lon, 5), round(lat, 5), round(mile, 3)] for lon, lat, mile in line],
        "stops": [
            [
                round(stop.mile, 3),
                round(stop.lat, 5),
                round(stop.lon, 5),
                int(stop.eta.timestamp()),
                round(stop.covers_from, 3),
                round(stop.covers_to, 3),
            ]
            for stop in stops
        ],
    }


def _read_draft(draft):
    """Undo _draft_route. The draft has been through the browser, so check it."""
    routes, stops = [], []
    for item in draft["routes"]:
        # Arrival times are already in the checkpoints, so the line needs no seconds.
        track = [
            TrackPoint(float(lat), float(lon), float(mile), 0) for lon, lat, mile in item["line"]
        ]
        if len(track) < 2 or not item["stops"]:
            raise ValueError("A route needs a line and checkpoints")
        routes.append(
            tomtom.Route(
                str(item["label"]),
                float(item["distance_miles"]),
                float(item["duration_seconds"]),
                track,
            )
        )
        stops.append(
            [
                Checkpoint(
                    float(mile), float(lat), float(lon), _from_timestamp(eta), float(a), float(b)
                )
                for mile, lat, lon, eta, a, b in item["stops"]
            ]
        )
    if not 1 <= len(routes) <= ROUTES_WANTED:
        raise ValueError("Wrong number of routes")
    cells = [(float(lat), float(lon)) for lat, lon in draft["cells"]]
    return _from_timestamp(draft["departure"]), float(draft["load_lb"]), routes, stops, cells


def _from_timestamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc)


def _now():
    return datetime.now(timezone.utc)


def _departure_utc(departure_local, zone):
    try:
        zone = ZoneInfo(zone)
    except (KeyError, ValueError, OSError) as error:
        raise InvalidTrip("The origin's time zone isn't known.") from error
    departure = departure_local.replace(tzinfo=zone).astimezone(timezone.utc)
    now = _now()
    if departure < now - PAST_GRACE:
        raise InvalidTrip("The departure time has passed. Choose a later one.")
    if departure > now + timedelta(days=MAX_DAYS_AHEAD):
        raise InvalidTrip(f"Choose a departure within the next {MAX_DAYS_AHEAD} days.")
    # "Leave now" is a little in the past by the time it gets here.
    return max(departure, now.replace(microsecond=0))


def _choose_routes(trip, departure):
    ends = [trip.origin, trip.destination]
    found = tomtom.find_routes(ends, departure, trip.load_lb)
    routes = keep_distinct(found, ROUTES_WANTED)
    if len(routes) >= ROUTES_WANTED:
        return routes

    def try_detour(place):
        try:
            via = [trip.origin, place, trip.destination]
            detour = tomtom.find_routes(via, departure, trip.load_lb, alternatives=0)[0]
        except (tomtom.NoRouteFound, tomtom.RoutingUnavailable):
            return None  # a detour is a bonus, so the plan goes on without it
        return None if turns_back(detour.track, place) else detour

    places = detour_points(routes[0].track)
    with ThreadPoolExecutor(2) as pool:
        detours = [detour for detour in pool.map(try_detour, places) if detour]
    return keep_distinct([*routes, *detours], ROUTES_WANTED)


def _assess_stop(stop, forecast, load_lb):
    weather = forecast.at(stop.eta) if forecast else None
    result = assess(weather, load_lb)
    return {
        "level": result.level,
        "reason": result.reason,
        "weather": weather,
        "timezone": forecast.timezone if forecast else None,
    }


def _cell_levels(forecast, departure, load_lb):
    if forecast is None:
        return [None] * SLIDER_HOURS
    hours = (departure + timedelta(hours=hour) for hour in range(SLIDER_HOURS))
    return [assess(forecast.at(hour), load_lb).level for hour in hours]


def _recommend(scores, best):
    """Say why this route, and what the choice costs in time."""
    chosen = scores[best]
    fastest_minutes = min(score.duration_minutes for score in scores)
    fastest = next(s for s in scores if s.duration_minutes == fastest_minutes)
    if chosen.duration_minutes == fastest_minutes:
        if len(scores) == 1:
            return "The only route found."
        if any(score.has_unknown for score in scores):
            return "The fastest route, and the safest of those with full weather data."
        return "The fastest route, and no other route has less weather risk."

    extra = _duration_text(chosen.duration_minutes - fastest_minutes)
    text = f"{_what_it_avoids(chosen, fastest)} Takes {extra} longer than the fastest."
    # The ranking puts time last, so it can cost hours to avoid mild weather.
    # Follow it, but give the driver what they need to disagree.
    bad_miles = sum(
        fastest.miles_by_level[level] for level in (Level.HIGH, Level.SEVERE, Level.NO_TRAVEL)
    )
    if not (bad_miles or fastest.has_unknown or fastest.has_no_travel):
        text += " The fastest route has no High or worse miles."
    return text


def _what_it_avoids(chosen, fastest):
    if fastest.has_unknown:
        return "The fastest route is missing weather data."
    for level in (Level.NO_TRAVEL, Level.SEVERE, Level.HIGH):
        fewer = fastest.miles_by_level[level] - chosen.miles_by_level[level]
        if fewer > 0:
            return f"Avoids {fewer} {level.label} {'mile' if fewer == 1 else 'miles'}."
        if level == Level.NO_TRAVEL and fastest.has_no_travel:
            return "Avoids a short No Travel stretch."
    return f"Lower average risk ({chosen.average_risk:.2f} against {fastest.average_risk:.2f})."


def _warnings(scores, best):
    warnings = []
    severe = scores[best].miles_by_level[Level.SEVERE] if best is not None else 0
    if severe:
        warnings.append(
            f"The recommended route still has {severe} Severe {'mile' if severe == 1 else 'miles'}. "
            "Consider leaving at another time."
        )
    if len(scores) < ROUTES_WANTED:
        found = "Only 1 route was" if len(scores) == 1 else f"Only {len(scores)} routes were"
        warnings.append(f"{found} found for this trip.")
    if any(score.duration_minutes > LONG_DRIVE_HOURS * 60 for score in scores):
        warnings.append(
            "Arrival times assume non-stop driving. Rest stops will change them, "
            "and the weather you meet."
        )
    if any(score.has_unknown for score in scores):
        warnings.append("Some checkpoints have no weather data and are marked Unknown.")
    return warnings


def _route_json(index, route, stops, assessed, scores, order):
    score = scores[index]
    fastest = min(s.duration_minutes for s in scores)
    return {
        "id": _route_id(index),
        "rank": order.index(index) + 1,
        "label": route.label,
        "summary": _summary(score),
        "distance_miles": round(route.distance_miles),
        "duration_minutes": score.duration_minutes,
        "minutes_vs_fastest": score.duration_minutes - fastest,
        "average_risk": score.average_risk,
        "miles_by_level": {_level_name(k): v for k, v in score.miles_by_level.items()},
        "segments": _segments(route.track, stops, assessed),
        "checkpoints": [_stop_json(*pair) for pair in zip(stops, assessed)],
    }


def _summary(score):
    risky = [
        f"{score.miles_by_level[level]} {level.label}"
        for level in (Level.NO_TRAVEL, Level.SEVERE, Level.HIGH, Level.MODERATE)
        if score.miles_by_level[level]
    ]
    if risky:
        return f"Miles at risk: {', '.join(risky)}"
    if score.has_no_travel:
        return "Has a short No Travel stretch"
    return "Some weather data is missing" if score.has_unknown else "Low risk all the way"


def _segments(track, stops, assessed):
    """Join neighbouring stretches of the same level into one line."""
    pairs = zip(stops, assessed)
    segments = []
    for level, group in groupby(pairs, key=lambda pair: pair[1]["level"]):
        group = list(group)
        piece = cut_track(track, group[0][0].covers_from, group[-1][0].covers_to)
        segments.append(
            {
                "level": _level_name(level),
                "line": [[round(point.lon, 5), round(point.lat, 5)] for point in piece],
            }
        )
    return segments


def _stop_json(stop, item):
    weather = item["weather"]
    return {
        "mile": round(stop.mile, 1),
        "lat": round(stop.lat, 5),
        "lon": round(stop.lon, 5),
        "eta_utc": _iso(stop.eta),
        "timezone": item["timezone"],
        "level": _level_name(item["level"]),
        "reason": item["reason"],
        "wind_mph": weather and weather.wind_mph,
        "gust_mph": weather and weather.gust_mph,
        "rain_in_hr": weather and weather.rain_in_hr,
        "snow_in_hr": weather and weather.snow_in_hr,
    }


def _route_id(index):
    return "abc"[index]


def _level_name(level):
    return "unknown" if level is None else level.name.lower()


def _iso(when):
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _duration_text(minutes):
    hours, rest = divmod(minutes, 60)
    parts = [f"{hours} h"] if hours else []
    return " ".join([*parts, f"{rest} min"] if rest or not hours else parts)
