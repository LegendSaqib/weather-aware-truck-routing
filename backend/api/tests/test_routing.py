from unittest.mock import patch

from django.test import SimpleTestCase

from api.services import routing
from api.services.http import ProviderError

from .test_route import straight_route

CHICAGO, OMAHA = (41.88, -87.63), (41.26, -95.94)


class FakeEngine:
    def __init__(self, name, direct, detours=()):
        self.name = name
        self.truck_profile = name == "truck"
        self._direct = direct
        self._detours = list(detours)

    def direct(self, *args):
        if isinstance(self._direct, Exception):
            raise self._direct
        return self._direct

    def through(self, *args):
        if not self._detours:
            raise ProviderError(self.name, "no path", 400)
        return self._detours.pop()


class FindRoutesTests(SimpleTestCase):
    def setUp(self):
        patcher = patch.object(routing, "_snap_to_main_roads", lambda points, miles: points)
        patcher.start()
        self.addCleanup(patcher.stop)

    def find(self, valhalla, osrm, destination=OMAHA):
        with (
            patch.object(routing, "Valhalla", lambda: valhalla),
            patch.object(routing, "Osrm", lambda: osrm),
        ):
            return routing.find_routes(CHICAGO, destination, 40_000)

    def routes(self, *lats, seconds=6000):
        return [straight_route(lat=lat, seconds=seconds) for lat in lats]

    def test_uses_alternatives_when_there_are_enough(self):
        found = self.find(FakeEngine("truck", self.routes(40, 41, 42)), FakeEngine("car", []))
        self.assertEqual((found.engine, len(found.routes)), ("truck", 3))
        self.assertTrue(found.truck_profile)

    def test_tops_up_with_detours_and_skips_duplicates(self):
        truck = FakeEngine("truck", self.routes(40, 40), self.routes(41, 42))
        lats = {route.coords[0][0] for route in self.find(truck, FakeEngine("car", [])).routes}
        self.assertEqual(lats, {40, 41, 42})

    def test_skips_detours_that_take_far_too_long(self):
        truck = FakeEngine("truck", self.routes(40, 41), self.routes(42, seconds=60_000))
        found = self.find(truck, FakeEngine("car", []))
        self.assertEqual(len(found.routes), 2)

    def test_falls_back_to_osrm_when_valhalla_fails(self):
        truck = FakeEngine("truck", ProviderError("Valhalla", "down", 503))
        found = self.find(truck, FakeEngine("car", self.routes(40, 41, 42)))
        self.assertEqual(found.engine, "car")
        self.assertFalse(found.truck_profile)

    def test_long_trips_skip_valhalla(self):
        with patch.object(routing, "VALHALLA_MAX_DIRECT_MILES", 100):
            found = self.find(FakeEngine("truck", self.routes(40)), FakeEngine("car", self.routes(41, 42, 43)))
        self.assertEqual(found.engine, "car")

    def test_unconnected_places(self):
        refused = ProviderError("x", "no path", 400)
        with self.assertRaises(routing.NoRouteFound):
            self.find(FakeEngine("truck", refused), FakeEngine("car", refused))

    def test_outage_is_not_reported_as_missing_route(self):
        down = ProviderError("x", "down", 503)
        with self.assertRaises(ProviderError):
            self.find(FakeEngine("truck", down), FakeEngine("car", down))


class ParsingTests(SimpleTestCase):
    def test_road_names_have_one_short_form(self):
        for name, expected in [
            ("I 80 East", "I-80"), ("I 80 Expr", "I-80"), ("South Interstate 45", "I-45"),
            ("I 35E South", "I-35E"), ("US Highway 82", "US-82"), ("TX 6", "TX-6"),
            ("South Dearborn Street", "South Dearborn Street"), ("Main Street", "Main Street"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(routing._road_name(name), expected)

    SHAPE = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"  # three vertices at precision 5

    def test_osrm(self):
        route = routing.Osrm()._parse({
            "geometry": self.SHAPE,
            "legs": [{
                "annotation": {"distance": [1609.344, 3218.688], "duration": [60, 90]},
                "steps": [
                    {"ref": "I 80; US 6", "distance": 4000},
                    {"name": "Main Street", "distance": 800},
                ],
            }],
        })
        self.assertAlmostEqual(route.total_miles, 3)
        self.assertEqual(route.total_seconds, 150)
        self.assertEqual(route.roads, ["I-80", "Main Street"])

    def test_valhalla_spreads_maneuver_time_over_its_shape(self):
        route = routing.Valhalla()._parse({"legs": [{
            "shape": self.SHAPE,
            "maneuvers": [
                {"begin_shape_index": 0, "end_shape_index": 2, "time": 100, "length": 5,
                 "street_names": ["I 5 South"]},
                {"begin_shape_index": 2, "end_shape_index": 2, "time": 0, "length": 0},
            ],
        }]})
        self.assertAlmostEqual(route.total_seconds, 100)
        self.assertAlmostEqual(route.seconds[1] / 100, route.miles[1] / route.total_miles)
        self.assertEqual(route.roads, ["I-5"])
