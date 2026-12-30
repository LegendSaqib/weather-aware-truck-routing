from django.test import SimpleTestCase

from api.domain.geo import decode_polyline, haversine_miles, offset_from_midpoint, simplify
from api.domain.route import Route, cut_spur, distinct_names, overlap


def straight_route(miles=100, seconds=6000, lat=40.0):
    """A west-east line with one vertex every tenth of the way."""
    coords = [(lat, -100 + i * 0.19) for i in range(11)]
    return Route.from_steps(coords, [miles / 10] * 10, [seconds / 10] * 10)


class GeoTests(SimpleTestCase):
    def test_haversine_known_distance(self):
        chicago, denver = (41.8781, -87.6298), (39.7392, -104.9903)
        self.assertAlmostEqual(haversine_miles(chicago, denver), 919, delta=3)

    def test_decode_polyline_reference_example(self):
        self.assertEqual(
            decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@"),
            [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)],
        )

    def test_simplify_keeps_corners_and_drops_collinear_points(self):
        line = [(40, -100), (40, -99.5), (40, -99), (41, -99)]
        self.assertEqual(simplify(line), [(40, -100), (40, -99), (41, -99)])

    def test_offsets_fall_on_opposite_sides(self):
        a, b = (40, -100), (40, -90)
        north, south = offset_from_midpoint(a, b, 0.1), offset_from_midpoint(a, b, -0.1)
        self.assertGreater(north[0], 40)
        self.assertLess(south[0], 40)


class RouteTests(SimpleTestCase):
    def test_locate_interpolates_position_and_time(self):
        (lat, lon), seconds = straight_route().locate(55)
        self.assertAlmostEqual(lat, 40)
        self.assertAlmostEqual(lon, -100 + 5.5 * 0.19)
        self.assertAlmostEqual(seconds, 3300)

    def test_locate_clamps_to_the_ends(self):
        route = straight_route()
        self.assertEqual(route.locate(-5)[0], route.coords[0])
        self.assertEqual(route.locate(999)[1], 6000)

    def test_slices_join_without_gaps(self):
        route = straight_route()
        first, second = route.slice(0, 35), route.slice(35, 100)
        self.assertEqual(first[-1], second[0])
        self.assertEqual((first[0], second[-1]), (route.coords[0], route.coords[-1]))

    def test_cut_spur_removes_out_and_back(self):
        # East along the highway, north to the via point, back, then east again.
        coords = [(40, -100), (40, -99.9), (40.05, -99.9), (40.1, -99.9),
                  (40.05, -99.9), (40, -99.9), (40, -99.8)]
        cut, miles, seconds = cut_spur(coords, [5, 3, 3, 3, 3, 5], [300] * 6, via_index=3)
        self.assertEqual(cut, [(40, -100), (40, -99.9), (40, -99.8)])
        self.assertEqual((sum(miles), sum(seconds)), (10, 600))
        self.assertEqual(len(miles), len(cut) - 1)

    def test_cut_spur_leaves_through_route_alone(self):
        coords = straight_route().coords
        self.assertEqual(cut_spur(coords, [10] * 10, [600] * 10, 5)[0], coords)

    def test_overlap(self):
        self.assertEqual(overlap(straight_route(), straight_route()), 1)
        self.assertEqual(overlap(straight_route(), straight_route(lat=41)), 0)


class NameTests(SimpleTestCase):
    def named(self, *road_miles):
        coords = [(40, -100), (40, -99)]
        return distinct_names([Route.from_steps(coords, [1], [1], roads) for roads in road_miles])

    def test_two_main_roads(self):
        self.assertEqual(self.named({"I-5": 9, "I-80": 50, "US-6": 2}), [["I-80", "I-5"]])

    def test_same_main_roads_are_told_apart_by_the_road_that_differs(self):
        names = self.named(
            {"I-25": 300, "I-90": 200, "US-87": 5},
            {"I-90": 260, "I-25": 240, "US-87": 6, "US-20": 60},
        )
        self.assertEqual(names, [["I-25", "I-90"], ["I-90", "US-20"]])

    def test_routes_without_road_names(self):
        self.assertEqual(self.named({}, {"I-5": 1}, {"I-5": 1}), [[], ["I-5"], ["I-5"]])
