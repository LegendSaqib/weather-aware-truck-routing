from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone

from api.services.http import ProviderError
from api.services.routing import NoRouteFound, RouteSet
from api.services.weather import HourlyForecast

from .test_route import straight_route

PLANNER = "api.services.planner"


def windy_north(points, start, end):
    """45 mph wind at latitude 41 and above, calm further south."""
    first_hour = int(start.timestamp()) // 3600 * 3600
    return [
        HourlyForecast(first_hour, [45 if lat > 40.9 else 5] * 60, [50] * 60, [0] * 60, [0] * 60)
        for lat, _ in points
    ]


class ApiTestCase(SimpleTestCase):
    def setUp(self):
        cache.clear()  # also resets throttling
        self.departure = (timezone.now() + timedelta(hours=1)).isoformat()

    def post(self, path, **data):
        return self.client.post(path, data, content_type="application/json")


class TripApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = {
            "origin": {"lat": 40, "lon": -100},
            "destination": {"lat": 40, "lon": -98.1},
            "departure": self.departure,
            "load_lb": 20_000,
            "interval_miles": 25,
        }
        routes = [straight_route(lat=41, seconds=5000), straight_route(seconds=6000),
                  straight_route(lat=39, seconds=7000)]
        for target, value in [
            ("find_routes", {"return_value": RouteSet(routes, "test engine", True)}),
            ("fetch_forecasts", {"side_effect": windy_north}),
        ]:
            patcher = patch(f"{PLANNER}.{target}", **value)
            setattr(self, target, patcher.start())
            self.addCleanup(patcher.stop)

    def test_recommends_the_safest_route_over_the_fastest(self):
        body = self.post("/api/trips/", **self.trip).json()
        self.assertEqual(body["recommendation"]["route_id"], 1)
        self.assertEqual([r["id"] for r in body["routes"]], [1, 2, 0])
        self.assertEqual(body["routes"][-1]["miles_by_risk"][3], 100)
        self.assertTrue(body["has_all_routes"])
        self.assertTrue(body["truck_times"])

    def test_heavy_load_closes_the_windy_route(self):
        body = self.post("/api/trips/", **self.trip | {"load_lb": 35_000}).json()
        windy = body["routes"][-1]
        self.assertFalse(windy["passable"])
        self.assertTrue(windy["checkpoints"][0]["load_adjusted"])
        self.assertEqual(windy["checkpoints"][0]["drivers"], ["wind"])

    def test_nothing_is_recommended_when_every_route_is_closed(self):
        self.find_routes.return_value = RouteSet([straight_route(lat=41)], "test engine", False)
        body = self.post("/api/trips/", **self.trip | {"load_lb": 35_000}).json()
        self.assertIsNone(body["recommendation"]["route_id"])
        self.assertFalse(body["has_all_routes"])
        self.assertFalse(body["truck_times"])

    def test_segments_are_continuous(self):
        for route in self.post("/api/trips/", **self.trip).json()["routes"]:
            for a, b in zip(route["segments"], route["segments"][1:]):
                self.assertEqual(a["coordinates"][-1], b["coordinates"][0])

    def test_validation_errors_name_the_field(self):
        past = (timezone.now() - timedelta(days=1)).isoformat()
        far = (timezone.now() + timedelta(days=11)).isoformat()
        for field, value in [
            ("departure", past), ("departure", far), ("load_lb", -1), ("load_lb", 200_000),
            ("interval_miles", 30), ("origin", None), ("destination", self.trip["origin"]),
        ]:
            with self.subTest(field=field, value=value):
                response = self.post("/api/trips/", **self.trip | {field: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json()["error"]["fields"])

    def test_provider_problems_become_clear_errors(self):
        for error, status, code in [
            (NoRouteFound(), 422, "no_route"),
            (ProviderError("OSRM", "could not be reached"), 502, "provider_failed"),
            (ProviderError("Open-Meteo", "returned HTTP 429", 429), 503, "provider_busy"),
        ]:
            with self.subTest(code=code):
                self.find_routes.side_effect = error
                response = self.post("/api/trips/", **self.trip)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], code)


class HeatmapApiTests(ApiTestCase):
    def test_returns_49_hours_per_point_with_load_adjusted_risk(self):
        with patch(f"{PLANNER}.fetch_forecasts", side_effect=windy_north):
            body = self.post(
                "/api/heatmap/",
                points=[{"lat": 41, "lon": -100}, {"lat": 40, "lon": -100}],
                departure=self.departure,
                load_lb=35_000,
            ).json()
        for name in ("wind", "rain", "snow", "risk"):
            self.assertEqual([len(series) for series in body[name]], [49, 49])
        self.assertEqual((body["risk"][0][0], body["risk"][1][0]), (4, 0))

    def test_rejects_too_many_points(self):
        response = self.post(
            "/api/heatmap/",
            points=[{"lat": 40, "lon": -100}] * 241,
            departure=self.departure,
            load_lb=0,
        )
        self.assertEqual(response.status_code, 400)


class PlaceApiTests(ApiTestCase):
    def test_labels_are_readable_and_unique(self):
        feature = {
            "geometry": {"coordinates": [-104.98, 39.74]},
            "properties": {"name": "Denver", "state": "Colorado", "countrycode": "US"},
        }
        with patch("api.services.geocoding.fetch_json", return_value={"features": [feature] * 2}):
            places = self.client.get("/api/places/", {"q": "denver"}).json()["places"]
        self.assertEqual(places, [{"label": "Denver, Colorado, US", "lat": 39.74, "lon": -104.98}])

    def test_cities_come_before_other_matches(self):
        def feature(name, kind):
            return {
                "geometry": {"coordinates": [-96.8, 32.8]},
                "properties": {"name": name, "type": kind},
            }

        features = [feature("Dallas Texas Temple", "house"), feature("Dallas", "city")]
        with patch("api.services.geocoding.fetch_json", return_value={"features": features}):
            places = self.client.get("/api/places/", {"q": "dallas texas"}).json()["places"]
        self.assertEqual([p["label"] for p in places], ["Dallas", "Dallas Texas Temple"])

    def test_short_queries_skip_the_provider(self):
        with patch("api.services.geocoding.fetch_json") as fetch:
            self.assertEqual(self.client.get("/api/places/", {"q": "d"}).json(), {"places": []})
        fetch.assert_not_called()
