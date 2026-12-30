import json
import zlib
from datetime import datetime
from functools import wraps
from math import isfinite

from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from . import tomtom
from .planner import InvalidTrip, Trip, find_trip_routes, score_trip

MAX_LOAD_LB = 45_000
SPACINGS = (10, 25, 50)
MAX_QUERY_LENGTH = 200
MAX_JSON_BYTES = 4_000_000  # the largest real plan is under 1 MB
GZIP_FORMAT = 31  # tells zlib to expect a gzip header

# The first match wins, so each "limit" error comes before its parent class.
ERRORS = (
    (InvalidTrip, 400, "invalid_trip"),
    (tomtom.NoRouteFound, 422, "no_route"),
    (tomtom.RoutingLimitReached, 429, "limit_reached"),
    (tomtom.RoutingUnavailable, 503, "service_down"),
)


def explain_errors(view):
    """Turn the errors we expect into a JSON answer the browser can show."""

    @wraps(view)
    def wrapper(request):
        try:
            return view(request)
        except tuple(kind for kind, _, _ in ERRORS) as error:
            status, code = next((s, c) for kind, s, c in ERRORS if isinstance(error, kind))
            return JsonResponse({"code": code, "message": str(error)}, status=status)

    return wrapper


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


@require_GET
@explain_errors
def geocode(request):
    query = request.GET.get("q", "").strip()
    if not 2 <= len(query) <= MAX_QUERY_LENGTH:
        raise InvalidTrip("Enter a city or address.")
    return JsonResponse(tomtom.search_address(query), safe=False)


@require_POST
@explain_errors
def routes(request):
    """Step 1: the roads, and which weather the browser should fetch."""
    return JsonResponse(find_trip_routes(_read_trip(_read_json(request))))


@require_POST
@explain_errors
def plan(request):
    """Step 2: the same draft back with its weather, scored and ranked."""
    data = _read_json(request)
    return JsonResponse(score_trip(data.get("draft"), data.get("forecasts")))


def _read_json(request):
    body = request.body
    try:
        if request.headers.get("Content-Encoding") == "gzip":
            # Stops early, so a tiny upload can't unpack into something huge.
            body = zlib.decompressobj(GZIP_FORMAT).decompress(body, MAX_JSON_BYTES)
        data = json.loads(body)
    except (ValueError, zlib.error):
        data = None
    if not isinstance(data, dict):
        raise InvalidTrip("The request isn't valid JSON.")
    return data


def _read_trip(data):
    origin = _read_place(data.get("origin"), "origin")
    destination = _read_place(data.get("destination"), "destination")
    if origin == destination:
        raise InvalidTrip("The origin and destination are the same.")

    load = data.get("load_lb")
    if not _is_number(load) or not 0 <= load <= MAX_LOAD_LB:
        raise InvalidTrip(f"Enter a load from 0 to {MAX_LOAD_LB:,} lb.")

    spacing = data.get("spacing_miles", 25)
    if not _is_number(spacing) or spacing not in SPACINGS:
        raise InvalidTrip("Checkpoint spacing must be 10, 25 or 50 miles.")

    zone = data.get("origin_timezone")
    if not isinstance(zone, str) or not zone:
        raise InvalidTrip("The origin's time zone is missing.")

    departure = _read_time(data.get("departure_local"))
    return Trip(origin, destination, departure, zone, load, int(spacing))


def _read_place(place, name):
    lat, lon = (place.get("lat"), place.get("lon")) if isinstance(place, dict) else (None, None)
    if not (_is_number(lat) and _is_number(lon) and abs(lat) <= 90 and abs(lon) <= 180):
        raise InvalidTrip(f"Choose the {name} from the search results.")
    return lat, lon


def _read_time(text):
    try:
        when = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        when = None
    if when is None or when.tzinfo:
        raise InvalidTrip("Enter the departure date and time.")
    return when


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)
