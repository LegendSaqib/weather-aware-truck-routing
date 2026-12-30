from django.test import SimpleTestCase

from api.domain.corridor import corridor_grid

from .test_route import straight_route


class CorridorTests(SimpleTestCase):
    def test_every_route_point_has_all_four_surrounding_nodes(self):
        route = straight_route()
        grid = corridor_grid([route])
        nodes = set(grid.nodes)
        for mile in range(0, 101, 5):
            lat, lon = route.locate(mile)[0]
            row = int((lat - grid.origin[0]) / grid.step[0])
            col = int((lon - grid.origin[1]) / grid.step[1])
            self.assertLessEqual({(row, col), (row + 1, col), (row, col + 1), (row + 1, col + 1)}, nodes)

    def test_grid_coarsens_to_respect_the_budget(self):
        routes = [straight_route(miles=3000, lat=lat) for lat in (35, 40, 45)]
        self.assertLessEqual(len(corridor_grid(routes, max_nodes=20).nodes), 20)
