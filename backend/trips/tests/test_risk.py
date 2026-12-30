from unittest.mock import patch

from django.test import SimpleTestCase

from trips.risk import Level, Weather, assess, rain_level, snow_level, wind_level

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Level


class ThresholdTests(SimpleTestCase):
    def check(self, classify, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(classify(value), expected)

    def test_wind_edges_with_a_light_load(self):
        self.check(
            lambda mph: wind_level(mph, load_lb=10_000),
            [
                (0, LOW), (24.9, LOW),
                (25, MODERATE), (34.5, MODERATE), (34.9, MODERATE),
                (35, HIGH), (44.5, HIGH), (44.9, HIGH),
                (45, SEVERE), (54.9, SEVERE),
                (55, NO_TRAVEL), (80, NO_TRAVEL),
            ],
        )

    def test_rain_edges(self):
        self.check(
            rain_level,
            [
                (0, LOW), (0.099, LOW),
                (0.10, MODERATE), (0.249, MODERATE),
                (0.25, HIGH), (0.499, HIGH),
                (0.50, SEVERE), (0.999, SEVERE), (1.00, SEVERE),
                (1.001, NO_TRAVEL),
            ],
        )

    def test_snow_edges(self):
        self.check(
            snow_level,
            [
                (0, LOW), (0.49, LOW),
                (0.5, MODERATE), (0.99, MODERATE),
                (1.0, HIGH), (1.99, HIGH),
                (2.0, SEVERE), (2.99, SEVERE), (3.0, SEVERE),
                (3.01, NO_TRAVEL),
            ],
        )


class LoadRuleTests(SimpleTestCase):
    def test_load_rules(self):
        cases = [
            # mph, at 30,000, at 30,001, at 40,000, at 40,001
            (34.9, MODERATE, MODERATE, MODERATE, MODERATE),
            (35, HIGH, HIGH, HIGH, SEVERE),
            (44.9, HIGH, HIGH, HIGH, SEVERE),
            (45, SEVERE, NO_TRAVEL, NO_TRAVEL, NO_TRAVEL),
            (54.9, SEVERE, NO_TRAVEL, NO_TRAVEL, NO_TRAVEL),
            (55, NO_TRAVEL, NO_TRAVEL, NO_TRAVEL, NO_TRAVEL),
        ]
        for mph, *expected in cases:
            for load, level in zip((30_000, 30_001, 40_000, 40_001), expected):
                with self.subTest(mph=mph, load=load):
                    self.assertEqual(wind_level(mph, load), level)

    def test_no_travel_wind_applies_to_an_empty_truck(self):
        self.assertEqual(wind_level(55, load_lb=0), NO_TRAVEL)


class AssessTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        result = assess(Weather(10, 30, 0.6, 1.2), load_lb=0)
        self.assertEqual(result.level, SEVERE)
        self.assertEqual(result.reason, "Rain of 0.60 in/hr")

    def test_gusts_set_the_wind_level(self):
        result = assess(Weather(20, 46, 0, 0), load_lb=0)
        self.assertEqual(result.level, SEVERE)
        self.assertEqual(result.reason, "Gusts of 46.0 mph")

    def test_steady_wind_counts_if_it_is_higher(self):
        result = assess(Weather(36, 30, 0, 0), load_lb=0)
        self.assertEqual(result.level, HIGH)
        self.assertEqual(result.reason, "Wind of 36.0 mph")

    def test_can_switch_to_steady_wind(self):
        with patch("trips.risk.USE_GUSTS", False):
            self.assertEqual(assess(Weather(20, 46, 0, 0), load_lb=0).level, LOW)

    def test_reason_mentions_the_load_only_when_it_matters(self):
        heavy = assess(Weather(20, 38, 0, 0), load_lb=42_000)
        self.assertEqual(heavy.level, SEVERE)
        self.assertEqual(heavy.reason, "Gusts of 38.0 mph with a 42,000 lb load")
        self.assertNotIn("load", assess(Weather(20, 38, 0, 0), load_lb=100).reason)

    def test_any_missing_value_is_unknown(self):
        complete = (10, 20, 0, 0)
        for gap in range(4):
            values = [None if i == gap else v for i, v in enumerate(complete)]
            with self.subTest(values=values):
                self.assertIsNone(assess(Weather(*values), load_lb=0).level)
        self.assertIsNone(assess(None, load_lb=0).level)
