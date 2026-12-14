from django.test import SimpleTestCase

from routing.geo import Polyline, haversine_mi, simplify_indices
from routing.planner import RouteResult, checkpoint_miles, coverage, recommend
from routing.risk import Risk


class FakeRoute:
    def __init__(self, miles, hours):
        self.line = Polyline([(40.0, -100.0), (40.0, -100.0 + miles / 52.9)], [hours])


def make_result(hours, **miles):
    result = RouteResult(route=FakeRoute(500, hours), checkpoints=[])
    result.miles_by_level = {level: miles.get(level.name.lower(), 0.0) for level in Risk}
    total = sum(result.miles_by_level.values()) or 1
    result.avg_risk = sum(int(k) * v for k, v in result.miles_by_level.items()) / total
    return result


class CheckpointTests(SimpleTestCase):
    def test_marks_include_both_ends(self):
        self.assertEqual(checkpoint_miles(100, 25), [0.0, 25.0, 50.0, 75.0, 100])

    def test_short_tail_is_merged_into_destination(self):
        # 103 mi at 25 mi spacing: no extra checkpoint 3 miles before the end.
        self.assertEqual(checkpoint_miles(103, 25), [0.0, 25.0, 50.0, 75.0, 103])
        self.assertEqual(checkpoint_miles(110, 25), [0.0, 25.0, 50.0, 75.0, 100.0, 110])

    def test_coverage_adds_up_to_route_length(self):
        for length in (37.5, 100, 812.3):
            for interval in (10, 25, 50):
                with self.subTest(length=length, interval=interval):
                    marks = checkpoint_miles(length, interval)
                    self.assertAlmostEqual(sum(coverage(marks)), length)


class RecommendTests(SimpleTestCase):
    def test_fewest_severe_miles_beats_faster_route(self):
        fast_but_stormy = make_result(10, low=450, severe=50)
        slow_but_calm = make_result(12, low=400, high=100)
        ordered, reason = recommend([fast_but_stormy, slow_but_calm])
        self.assertIs(ordered[0], slow_but_calm)
        self.assertIn("Severe", reason)

    def test_high_miles_break_severe_tie(self):
        a = make_result(10, low=400, high=100)
        b = make_result(11, low=480, high=20)
        self.assertIs(recommend([a, b])[0][0], b)

    def test_average_risk_then_time(self):
        a = make_result(10, low=300, moderate=200)
        b = make_result(11, low=450, moderate=50)
        self.assertIs(recommend([a, b])[0][0], b)

        c = make_result(9, low=500)
        d = make_result(8, low=500)
        ordered, reason = recommend([c, d])
        self.assertIs(ordered[0], d)
        self.assertIn("travel time", reason)

    def test_no_travel_ranks_last_even_with_zero_severe(self):
        blocked = make_result(8, low=490, no_travel=10)
        stormy = make_result(9, low=300, severe=200)
        self.assertIs(recommend([blocked, stormy])[0][0], stormy)


class GeoTests(SimpleTestCase):
    def test_haversine_known_distance(self):
        # Chicago to Denver is about 920 miles in a straight line.
        self.assertAlmostEqual(haversine_mi((41.8781, -87.6298), (39.7392, -104.9903)), 920, delta=5)

    def test_position_and_time_interpolate_along_line(self):
        line = Polyline([(0, 0), (0, 1), (0, 2)], [1.0, 3.0])
        point, hours, segment = line.at_mile(line.length_mi * 0.75)
        self.assertAlmostEqual(point[1], 1.5, places=3)
        self.assertAlmostEqual(hours, 2.5, places=3)
        self.assertEqual(segment, 1)

    def test_simplify_drops_collinear_points(self):
        coords = [(0, i / 10) for i in range(11)] + [(1, 1)]
        self.assertEqual(simplify_indices(coords, 0.01), [0, 10, 11])
