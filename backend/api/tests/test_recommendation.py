from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from api.domain.checkpoints import place_checkpoints
from api.domain.recommendation import explain, rank, summarise
from api.domain.risk import RiskLevel as R

from .test_route import straight_route

DEPARTURE = datetime(2030, 1, 1, 8, tzinfo=timezone.utc)


class CheckpointTests(SimpleTestCase):
    def test_spacing_includes_both_ends(self):
        for interval, expected in [
            (10, list(range(0, 101, 10))), (25, [0, 25, 50, 75, 100]), (50, [0, 50, 100]),
        ]:
            with self.subTest(interval=interval):
                points = place_checkpoints(straight_route(), DEPARTURE, interval)
                self.assertEqual([round(p.mile, 6) for p in points], expected)

    def test_trip_shorter_than_interval_has_two_checkpoints(self):
        points = place_checkpoints(straight_route(miles=8), DEPARTURE, 50)
        self.assertEqual([round(p.mile, 6) for p in points], [0, 8])

    def test_eta_follows_driving_time(self):
        points = place_checkpoints(straight_route(seconds=7200), DEPARTURE, 50)
        self.assertEqual(points[1].eta, DEPARTURE + timedelta(hours=1))
        self.assertEqual(points[-1].eta, DEPARTURE + timedelta(hours=2))

    def test_stretches_cover_the_route_exactly_once(self):
        points = place_checkpoints(straight_route(miles=130), DEPARTURE, 50)
        self.assertAlmostEqual(sum(p.miles_covered for p in points), 130)
        for a, b in zip(points, points[1:]):
            self.assertEqual(a.end_mile, b.start_mile)


class RankingTests(SimpleTestCase):
    def best(self, *summaries):
        return rank(list(summaries))[0]

    def test_average_is_weighted_by_miles(self):
        self.assertAlmostEqual(summarise([(75, R.LOW), (25, R.HIGH)], 1).average_risk, 0.5)

    def test_severe_miles_outrank_everything_below(self):
        few_severe = summarise([(10, R.SEVERE), (90, R.HIGH)], 9999)
        more_severe = summarise([(11, R.SEVERE), (89, R.LOW)], 1)
        self.assertEqual(self.best(more_severe, few_severe), 1)

    def test_high_miles_break_severe_ties(self):
        a = summarise([(20, R.HIGH), (80, R.LOW)], 1)
        b = summarise([(10, R.HIGH), (90, R.MODERATE)], 9999)
        self.assertEqual(self.best(a, b), 1)

    def test_average_risk_breaks_high_ties(self):
        a = summarise([(50, R.MODERATE), (50, R.LOW)], 1)
        b = summarise([(10, R.MODERATE), (90, R.LOW)], 9999)
        self.assertEqual(self.best(a, b), 1)

    def test_small_moderate_stretch_still_outranks_time(self):
        # 100 Moderate miles in 2,794: an average of only 0.04.
        a = summarise([(100, R.MODERATE), (2694, R.LOW)], 1)
        b = summarise([(2780, R.LOW)], 9999)
        self.assertEqual(self.best(a, b), 1)

    def test_time_decides_when_risk_is_level(self):
        self.assertEqual(self.best(summarise([(100, R.LOW)], 200), summarise([(90, R.LOW)], 100)), 1)

    def test_no_travel_ranks_last(self):
        closed = summarise([(5, R.NO_TRAVEL), (95, R.LOW)], 1)
        severe = summarise([(100, R.SEVERE)], 9999)
        self.assertEqual(self.best(closed, severe), 1)

    def test_explanations_name_the_deciding_criterion(self):
        clear = summarise([(100, R.LOW)], 3600)
        slow = summarise([(100, R.LOW)], 7200)
        severe = summarise([(40, R.SEVERE), (60, R.LOW)], 1)
        closed = summarise([(100, R.NO_TRAVEL)], 1)
        for summaries, text in [
            ([clear, slow], "1 h 0 min faster"),
            ([clear, severe], "0 mi, against 40 mi"),
            ([clear, closed], "avoids the No Travel"),
            ([closed, closed], "Every route"),
        ]:
            with self.subTest(text=text):
                self.assertIn(text, explain(summaries, rank(summaries)))
