"""Compare routes by the miles they spend at each risk level."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .risk import Level

# Routes are compared on the same rounded numbers the driver sees, so an
# invisible difference can't send them on a much longer drive.
MILES_DECIMALS = 0
AVERAGE_RISK_DECIMALS = 2

DELAY = "No safe route at this time. Delay your trip"
NOT_ENOUGH_DATA = "Not enough weather data to recommend a route"
UNSAFE_OR_UNKNOWN = (
    "No route to recommend: some are unsafe and the others are missing weather data"
)


def round_half_up(value, decimals):
    step = Decimal(1).scaleb(-decimals)
    rounded = Decimal(str(value)).quantize(step, ROUND_HALF_UP)
    return float(rounded) if decimals else int(rounded)


@dataclass(frozen=True)
class RouteScore:
    miles_by_level: dict  # Level, or None for Unknown -> rounded miles
    average_risk: float | None  # None when every mile is Unknown
    duration_minutes: int
    has_no_travel: bool
    has_unknown: bool

    @property
    def can_recommend(self):
        return not (self.has_no_travel or self.has_unknown)

    @property
    def sort_key(self):
        return (
            self.has_unknown,
            self.has_no_travel,
            self.miles_by_level[Level.NO_TRAVEL],
            self.miles_by_level[Level.SEVERE],
            self.miles_by_level[Level.HIGH],
            self.average_risk if self.average_risk is not None else float("inf"),
            self.duration_minutes,
        )


def score_route(stretches, duration_minutes):
    """Score a route from its (level, miles) stretches."""
    miles = {level: 0.0 for level in (*Level, None)}
    for level, length in stretches:
        miles[level] += length

    known_miles = sum(miles[level] for level in Level)
    average = None
    if known_miles:
        weighted = sum(level * miles[level] for level in Level)
        average = round_half_up(weighted / known_miles, AVERAGE_RISK_DECIMALS)

    levels = {level for level, _ in stretches}
    return RouteScore(
        miles_by_level={k: round_half_up(v, MILES_DECIMALS) for k, v in miles.items()},
        average_risk=average,
        duration_minutes=duration_minutes,
        has_no_travel=Level.NO_TRAVEL in levels,
        has_unknown=None in levels,
    )


def rank_routes(scores):
    """Return route positions, best first."""
    return sorted(range(len(scores)), key=lambda i: scores[i].sort_key)


def why_none_recommended(scores):
    """Explain an empty recommendation, or return None if a route can be taken."""
    if any(score.can_recommend for score in scores):
        return None
    if all(score.has_no_travel for score in scores):
        return DELAY
    if all(score.has_unknown for score in scores):
        return NOT_ENOUGH_DATA
    return UNSAFE_OR_UNKNOWN
