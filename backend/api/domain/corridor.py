"""A regular grid of sample points hugging the trip's routes.

The browser interpolates between these points to paint the heatmap, so the
grid only needs the corners of cells that a route passes through.
"""

import math
from dataclasses import dataclass

from .geo import MILES_PER_DEGREE, LatLon
from .route import Route

MAX_NODES = 240
MIN_SPACING_MILES = 8
SPACING_GROWTH = 1.15


@dataclass(frozen=True)
class CorridorGrid:
    origin: LatLon  # south-west corner
    step: LatLon
    rows: int
    cols: int
    nodes: list[tuple[int, int]]  # (row, col) of each sampled point


def _build(samples: list[LatLon], spacing_miles: float) -> CorridorGrid:
    south = min(lat for lat, _ in samples)
    west = min(lon for _, lon in samples)
    mid_lat = (south + max(lat for lat, _ in samples)) / 2
    step_lat = spacing_miles / MILES_PER_DEGREE
    step_lon = step_lat / math.cos(math.radians(mid_lat))
    # Half a cell of margin keeps routes away from the grid's hard edge.
    south -= step_lat / 2
    west -= step_lon / 2
    nodes = set()
    for lat, lon in samples:
        row, col = int((lat - south) / step_lat), int((lon - west) / step_lon)
        nodes.update({(row, col), (row + 1, col), (row, col + 1), (row + 1, col + 1)})
    return CorridorGrid(
        origin=(south, west),
        step=(step_lat, step_lon),
        rows=max(r for r, _ in nodes) + 1,
        cols=max(c for _, c in nodes) + 1,
        nodes=sorted(nodes),
    )


def corridor_grid(routes: list[Route], max_nodes: int = MAX_NODES) -> CorridorGrid:
    """The finest grid around `routes` that stays within `max_nodes`."""
    samples = []
    for route in routes:
        count = max(math.ceil(route.total_miles / (MIN_SPACING_MILES / 2)), 1)
        samples += [route.locate(route.total_miles * n / count)[0] for n in range(count + 1)]
    spacing = MIN_SPACING_MILES
    grid = _build(samples, spacing)
    while len(grid.nodes) > max_nodes:
        spacing *= SPACING_GROWTH
        grid = _build(samples, spacing)
    return grid
