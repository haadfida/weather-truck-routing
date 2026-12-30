from django.test import SimpleTestCase

from trips.ranking import (
    DELAY,
    NOT_ENOUGH_DATA,
    UNSAFE_OR_UNKNOWN,
    rank_routes,
    round_half_up,
    score_route,
    why_none_recommended,
)
from trips.risk import Level

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Level
UNKNOWN = None


def best(*routes):
    """Rank (stretches, minutes) routes and return the winner's position."""
    return rank_routes([score_route(*route) for route in routes])[0]


class ScoreTests(SimpleTestCase):
    def test_average_risk_is_weighted_by_miles(self):
        score = score_route([(LOW, 75), (NO_TRAVEL, 25)], 60)
        self.assertEqual(score.average_risk, 1.0)

    def test_unknown_miles_are_left_out_of_the_average(self):
        score = score_route([(HIGH, 10), (UNKNOWN, 90)], 60)
        self.assertEqual(score.average_risk, 2.0)
        self.assertEqual(score.miles_by_level[UNKNOWN], 90)

    def test_average_is_missing_when_everything_is_unknown(self):
        self.assertIsNone(score_route([(UNKNOWN, 50)], 60).average_risk)

    def test_rounds_half_up(self):
        self.assertEqual(round_half_up(12.5, 0), 13)
        self.assertEqual(round_half_up(0.125, 2), 0.13)


class RankingTests(SimpleTestCase):
    """The first route is always faster, so it wins unless the rule applies."""

    def test_fewest_no_travel_miles_first(self):
        self.assertEqual(
            best(([(LOW, 90), (NO_TRAVEL, 10)], 1), ([(LOW, 50), (SEVERE, 50)], 9)), 1
        )
        self.assertEqual(
            best(([(LOW, 90), (NO_TRAVEL, 10)], 1), ([(LOW, 95), (NO_TRAVEL, 5)], 9)), 1
        )

    def test_then_fewest_severe_miles(self):
        self.assertEqual(
            best(([(LOW, 90), (SEVERE, 10)], 1), ([(LOW, 20), (HIGH, 80)], 9)), 1
        )

    def test_then_fewest_high_miles(self):
        self.assertEqual(
            best(([(LOW, 90), (HIGH, 10)], 1), ([(LOW, 10), (MODERATE, 90)], 9)), 1
        )

    def test_then_lowest_average_risk(self):
        self.assertEqual(
            best(([(LOW, 80), (MODERATE, 20)], 1), ([(LOW, 90), (MODERATE, 10)], 9)), 1
        )

    def test_then_shortest_time(self):
        self.assertEqual(best(([(LOW, 100)], 9), ([(LOW, 120)], 1)), 1)

    def test_differences_too_small_to_show_go_to_time(self):
        slower = ([(LOW, 499.8), (HIGH, 10.1)], 9)
        faster = ([(LOW, 499.6), (HIGH, 10.4)], 1)
        self.assertEqual(best(slower, faster), 1)

    def test_unknown_routes_come_last(self):
        self.assertEqual(
            best(([(LOW, 99), (UNKNOWN, 1)], 1), ([(SEVERE, 100)], 9)), 1
        )


class RecommendationTests(SimpleTestCase):
    def explain(self, *routes):
        return why_none_recommended([score_route(route, 60) for route in routes])

    def test_tiny_no_travel_stretch_blocks_a_route(self):
        tiny = [(LOW, 100), (NO_TRAVEL, 0.2)]
        self.assertEqual(score_route(tiny, 60).miles_by_level[NO_TRAVEL], 0)
        self.assertEqual(self.explain(tiny), DELAY)
        self.assertEqual(best((tiny, 1), ([(SEVERE, 100)], 9)), 1)

    def test_one_good_route_is_enough(self):
        self.assertIsNone(self.explain([(LOW, 10)], [(NO_TRAVEL, 10)]))

    def test_every_route_missing_weather(self):
        self.assertEqual(self.explain([(UNKNOWN, 5)], [(LOW, 5), (UNKNOWN, 5)]), NOT_ENOUGH_DATA)

    def test_known_danger_beats_missing_weather(self):
        self.assertEqual(self.explain([(NO_TRAVEL, 5), (UNKNOWN, 5)]), DELAY)

    def test_mix_of_unsafe_and_unknown(self):
        self.assertEqual(self.explain([(NO_TRAVEL, 5)], [(UNKNOWN, 5)]), UNSAFE_OR_UNKNOWN)
