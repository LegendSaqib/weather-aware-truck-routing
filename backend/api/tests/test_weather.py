from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from api.domain.risk import RiskLevel, classify_rain, classify_wind
from api.services import weather
from api.services.weather import ForecastUnavailable, HourlyForecast, _add, fetch_forecasts

START = datetime(2030, 1, 1, tzinfo=timezone.utc)


def forecast(**overrides):
    series = {"wind": [10, 20, 30], "gust": [15, 25, 35], "rain": [0, 0.1, 0.2], "snow": [0, 0, 1]}
    return HourlyForecast(start=int(START.timestamp()), **(series | overrides))


class HourlyForecastTests(SimpleTestCase):
    def test_wind_is_interpolated(self):
        self.assertAlmostEqual(forecast().at(START + timedelta(minutes=30)).wind_mph, 15)

    def test_wind_is_classified_as_it_is_shown(self):
        moment = START + timedelta(minutes=30)
        weather = forecast(wind=[24.9, 25.0, 25.0]).at(moment)  # 24.95 before rounding
        self.assertEqual(classify_wind(weather.wind_mph), classify_wind(round(weather.wind_mph, 1)))
        self.assertEqual(weather.wind_mph, round(weather.wind_mph, 1))

    def test_precipitation_uses_the_hour_that_contains_the_moment(self):
        self.assertEqual(forecast().at(START + timedelta(minutes=20)).rain_in_hr, 0.1)
        self.assertEqual(forecast().at(START + timedelta(minutes=80)).snow_in_hr, 1)

    def test_moments_outside_the_series_are_refused(self):
        for hours in (-1, 2, 50):
            with self.subTest(hours=hours), self.assertRaises(ForecastUnavailable):
                forecast().at(START + timedelta(hours=hours))

    def test_missing_values_are_never_treated_as_calm(self):
        with self.assertRaises(ForecastUnavailable):
            forecast(wind=[10, None, 30]).at(START)

    def test_missing_gusts_are_tolerated(self):
        self.assertIsNone(forecast(gust=[None] * 3).at(START).gust_mph)


class FetchTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.now = datetime.now(timezone.utc)
        patcher = patch.object(weather, "fetch_json", side_effect=self.respond)
        self.fetch = patcher.start()
        self.addCleanup(patcher.stop)

    def respond(self, provider, method, url, params, timeout):
        lats = [float(v) for v in params["latitude"].split(",")]
        return [
            {"hourly": {"time": [0], "wind_speed_10m": [lat], "wind_gusts_10m": [0],
                        "rain": [0.1], "showers": [0.2], "snowfall": [0]}}
            for lat in lats
        ]

    def test_results_follow_input_order_across_batches(self):
        points = [(30 + i * 0.1, -100) for i in range(150)]
        result = fetch_forecasts(points, self.now, self.now)
        self.assertEqual([round(f.wind[0], 1) for f in result], [round(p[0], 1) for p in points])
        self.assertEqual(self.fetch.call_count, 2)

    def test_nearby_points_share_a_lookup_and_results_are_cached(self):
        for _ in range(2):
            self.assertEqual(len(fetch_forecasts([(40, -100), (40.01, -100.01)], self.now, self.now)), 2)
        self.assertEqual(self.fetch.call_count, 1)
        self.assertEqual(self.fetch.call_args.kwargs["params"]["latitude"], "40.00")

    def test_dense_long_trips_stay_within_the_location_budget(self):
        points = [(30 + i * 0.05, -100 - i * 0.05) for i in range(700)]
        fetch_forecasts(points, self.now, self.now)
        requested = sum(len(c.kwargs["params"]["latitude"].split(",")) for c in self.fetch.call_args_list)
        self.assertLessEqual(requested, weather.MAX_LOCATIONS)

    def test_rain_includes_showers(self):
        self.assertAlmostEqual(fetch_forecasts([(40, -100)], self.now, self.now)[0].rain[0], 0.3)

    def test_rain_sums_that_land_on_a_limit_reach_it(self):
        limits = {100: RiskLevel.MODERATE, 250: RiskLevel.HIGH, 500: RiskLevel.SEVERE}
        for total, expected in limits.items():
            for part in range(total + 1):
                rain = _add(part / 1000, (total - part) / 1000)
                self.assertEqual(classify_rain(rain), expected, (part, total))

    def test_trip_past_the_forecast_horizon(self):
        with self.assertRaises(ForecastUnavailable):
            fetch_forecasts([(40, -100)], self.now, self.now + timedelta(days=16))
