"""Find truck routes and look up addresses with TomTom.

Results are never stored: TomTom's terms don't allow it.
"""

from dataclasses import dataclass, field
from urllib.parse import quote

import requests
from django.conf import settings

from .checkpoints import TrackPoint
from .corridor import distance_miles

BASE_URL = "https://api.tomtom.com"
TIMEOUT_SECONDS = 20
METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237

EMPTY_TRUCK_LB = 35_000
# Without a cap TomTom plans trucks at over 70 mph on open roads. This is 65 mph.
MAX_SPEED_KMH = 105
ALTERNATIVES = 2  # besides the main route
NO_ROUTE_CODES = {"NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"}


class RoutingUnavailable(Exception):
    """TomTom couldn't be reached or gave no usable answer."""


class RoutingLimitReached(RoutingUnavailable):
    """TomTom says we've sent too many requests."""


class NoRouteFound(Exception):
    """TomTom answered, but no truck route joins these places."""


@dataclass(frozen=True)
class Route:
    label: str
    distance_miles: float
    duration_seconds: int
    track: list = field(repr=False)  # TrackPoints along the road


def find_routes(places, departure_utc, load_lb, alternatives=ALTERNATIVES):
    """Truck routes through (lat, lon) places, TomTom's preferred one first."""
    path = ":".join(f"{lat:.6f},{lon:.6f}" for lat, lon in places)
    data = _get(
        f"/routing/1/calculateRoute/{path}/json",
        {
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "vehicleWeight": round((EMPTY_TRUCK_LB + load_lb) * KG_PER_LB),
            "vehicleMaxSpeed": MAX_SPEED_KMH,
            "maxAlternatives": alternatives,
            "departAt": departure_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "extendedRouteRepresentation": ["distance", "travelTime"],
            "sectionType": "importantRoadStretch",
        },
    )
    try:
        return [_parse_route(route) for route in data["routes"]]
    except (KeyError, IndexError, TypeError):
        raise RoutingUnavailable("The routing service gave an unexpected answer") from None


def search_address(query, limit=5):
    """US places matching the text, best first."""
    data = _get(
        f"/search/2/geocode/{quote(query, safe='')}.json",
        {"countrySet": "US", "limit": limit},
    )
    try:
        found = {}
        for result in data["results"]:
            label, position = result["address"]["freeformAddress"], result["position"]
            # TomTom can list one place twice; keep the better match.
            found.setdefault(
                label, {"label": label, "lat": position["lat"], "lon": position["lon"]}
            )
        return list(found.values())
    except (KeyError, TypeError):
        raise RoutingUnavailable("The address search gave an unexpected answer") from None


def _parse_route(route):
    points = [
        (point["latitude"], point["longitude"])
        for leg in route["legs"]
        for point in leg["points"]
    ]
    summary = route["summary"]
    return Route(
        label=_label(route.get("sections", [])),
        distance_miles=summary["lengthInMeters"] / METERS_PER_MILE,
        duration_seconds=summary["travelTimeInSeconds"],
        track=_build_track(points, route["progress"]),
    )


def _build_track(points, progress):
    """Give every point on the road its miles and seconds from the start.

    TomTom only times some points, up to 90 miles apart. Between two of them the
    truck is taken to move at a steady speed along the road.
    """
    track = []
    for start, end in zip(progress, progress[1:]):
        stretch = points[start["pointIndex"] : end["pointIndex"] + 1]
        lengths = [0.0]
        for a, b in zip(stretch, stretch[1:]):
            lengths.append(lengths[-1] + distance_miles(*a, *b))
        total = lengths[-1]
        first_mile = start["distanceInMeters"] / METERS_PER_MILE
        miles = end["distanceInMeters"] / METERS_PER_MILE - first_mile
        first_second = start["travelTimeInSeconds"]
        seconds = end["travelTimeInSeconds"] - first_second

        skip = 1 if track else 0  # a stretch begins where the last one ended
        for (lat, lon), length in list(zip(stretch, lengths))[skip:]:
            share = length / total if total else 1.0
            track.append(
                TrackPoint(lat, lon, first_mile + miles * share, first_second + seconds * share)
            )
    return track


def _label(sections):
    """Name a route after its two most important roads, such as "via I-80, I-76"."""
    names = {}
    for section in sections:
        if section.get("sectionType") != "IMPORTANT_ROAD_STRETCH":
            continue
        numbers = section.get("roadNumbers") or [section.get("streetName")]
        name = numbers[0].get("text") if isinstance(numbers[0], dict) else numbers[0]
        if name:
            # "I-80 W" and "I-80 E" are the same road to a driver.
            road, _, direction = name.rpartition(" ")
            name = road if road and direction in ("N", "S", "E", "W") else name
            rank = section.get("importantRoadStretchIndex", len(names))
            names[name] = min(rank, names.get(name, rank))
    best = sorted(names, key=names.get)[:2]
    return f"via {', '.join(best)}" if best else "Local roads"


def _get(path, params):
    # The key is part of the URL and appears in the text of requests' errors, so
    # "from None" keeps it out of the logs.
    try:
        response = requests.get(
            BASE_URL + path,
            params={"key": settings.TOMTOM_API_KEY, **params},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        raise RoutingUnavailable("The routing service isn't responding") from None

    if response.status_code == 429:
        raise RoutingLimitReached("The routing service is busy. Try again in a minute.")
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code == 400 and _error_code(data) in NO_ROUTE_CODES:
        raise NoRouteFound("No truck route joins these places")
    if response.status_code != 200:
        raise RoutingUnavailable(f"The routing service answered {response.status_code}")
    return data


def _error_code(data):
    detail = data.get("detailedError") or {}
    return detail.get("code")
