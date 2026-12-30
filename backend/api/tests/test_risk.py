from django.test import SimpleTestCase

from api.domain.risk import (
    NO_TRAVEL_ABOVE_LIMIT,
    THRESHOLDS,
    RiskLevel as R,
    Weather,
    assess,
    classify_rain,
    classify_snow,
    classify_wind,
)


class ThresholdTests(SimpleTestCase):
    def check(self, classify, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(classify(value), expected)

    def test_wind(self):
        self.check(classify_wind, [
            (0, R.LOW), (24.9, R.LOW), (25, R.MODERATE), (34.9, R.MODERATE), (35, R.HIGH),
            (44.9, R.HIGH), (45, R.SEVERE), (54.9, R.SEVERE), (55, R.NO_TRAVEL),
        ])

    def test_rain(self):
        self.check(classify_rain, [
            (0, R.LOW), (0.099, R.LOW), (0.10, R.MODERATE), (0.25, R.HIGH), (0.50, R.SEVERE),
            (1.00, R.SEVERE), (1.01, R.NO_TRAVEL),
        ])

    def test_snow(self):
        self.check(classify_snow, [
            (0.49, R.LOW), (0.5, R.MODERATE), (1.0, R.HIGH), (2.0, R.SEVERE),
            (3.0, R.SEVERE), (3.01, R.NO_TRAVEL),
        ])


class PublishedThresholdTests(SimpleTestCase):
    def test_limits_sent_to_the_browser_match_the_classification(self):
        classify = {"wind": classify_wind, "rain": classify_rain, "snow": classify_snow}
        for name, limits in THRESHOLDS.items():
            expected = [R.MODERATE, R.HIGH, R.SEVERE, R.NO_TRAVEL]
            if name in NO_TRAVEL_ABOVE_LIMIT:
                expected[-1] = R.SEVERE
            with self.subTest(name=name):
                self.assertEqual([classify[name](limit) for limit in limits], expected)


class LoadRuleTests(SimpleTestCase):
    def test_load_rules(self):
        cases = [
            (55, 0, R.NO_TRAVEL),
            (50, 30_000, R.SEVERE),
            (50, 30_001, R.NO_TRAVEL),
            (40, 40_000, R.HIGH),
            (40, 40_001, R.SEVERE),
            (30, 80_000, R.MODERATE),
        ]
        for wind, load, expected in cases:
            with self.subTest(wind=wind, load=load):
                self.assertEqual(assess(Weather(wind, 0, 0), load).level, expected)

    def test_load_does_not_change_rain_or_snow(self):
        self.assertEqual(assess(Weather(0, 0.3, 0), 80_000).level, R.HIGH)
        self.assertEqual(assess(Weather(0, 0, 1.5), 80_000).level, R.HIGH)

    def test_worst_condition_wins_and_is_reported(self):
        result = assess(Weather(26, 0.6, 1.2), 10_000)
        self.assertEqual(result.level, R.SEVERE)
        self.assertEqual(result.drivers, ["rain"])
        self.assertFalse(result.load_adjusted)

    def test_load_adjustment_flagged_only_when_it_decides_the_level(self):
        self.assertTrue(assess(Weather(40, 0, 0), 45_000).load_adjusted)
        self.assertFalse(assess(Weather(40, 1.5, 0), 45_000).load_adjusted)
