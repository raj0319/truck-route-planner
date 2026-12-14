from django.test import SimpleTestCase

from routing.risk import Risk, assess, rain_risk, risk_score, snow_risk, wind_risk


class WindTests(SimpleTestCase):
    def test_bands(self):
        cases = [
            (0, Risk.LOW), (24.9, Risk.LOW), (25, Risk.MODERATE), (34.9, Risk.MODERATE),
            (35, Risk.HIGH), (44.9, Risk.HIGH), (45, Risk.SEVERE), (54.9, Risk.SEVERE),
            (55, Risk.NO_TRAVEL), (80, Risk.NO_TRAVEL),
        ]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(wind_risk(mph), expected)

    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(wind_risk(55, load_lb=0), Risk.NO_TRAVEL)

    def test_severe_wind_with_heavy_load_is_no_travel(self):
        self.assertEqual(wind_risk(48, load_lb=30_001), Risk.NO_TRAVEL)
        self.assertEqual(wind_risk(48, load_lb=30_000), Risk.SEVERE)

    def test_high_wind_with_very_heavy_load_is_severe(self):
        self.assertEqual(wind_risk(40, load_lb=40_001), Risk.SEVERE)
        self.assertEqual(wind_risk(40, load_lb=40_000), Risk.HIGH)

    def test_load_does_not_change_lower_bands(self):
        self.assertEqual(wind_risk(30, load_lb=80_000), Risk.MODERATE)


class PrecipTests(SimpleTestCase):
    def test_rain_bands(self):
        cases = [
            (0.0, Risk.LOW), (0.09, Risk.LOW), (0.10, Risk.MODERATE), (0.25, Risk.HIGH),
            (0.50, Risk.SEVERE), (1.00, Risk.SEVERE), (1.01, Risk.NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(rain=value):
                self.assertEqual(rain_risk(value), expected)

    def test_snow_bands(self):
        cases = [
            (0.4, Risk.LOW), (0.5, Risk.MODERATE), (1.0, Risk.HIGH), (2.0, Risk.SEVERE),
            (3.0, Risk.SEVERE), (3.1, Risk.NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(snow=value):
                self.assertEqual(snow_risk(value), expected)


class AssessTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        result = assess(wind_mph=30, rain_in=0.3, snow_in=0, load_lb=10_000)
        self.assertEqual(result.level, Risk.HIGH)
        self.assertEqual(result.drivers, ["rain"])

    def test_calm_weather_has_no_drivers(self):
        self.assertEqual(assess(5, 0, 0, 0).drivers, [])

    def test_score_stays_inside_rule_band(self):
        for args in [(10, 0, 0, 0), (30, 0, 0, 0), (40, 0, 0, 45_000), (50, 0, 0, 35_000), (0, 0.3, 0, 0)]:
            with self.subTest(args=args):
                self.assertEqual(int(risk_score(*args)), int(assess(*args).level))
