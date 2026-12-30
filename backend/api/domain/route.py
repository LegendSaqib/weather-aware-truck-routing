"""Provider-independent representation of a driving route."""

from bisect import bisect_right
from dataclasses import dataclass, field
from itertools import accumulate

from .geo import LatLon, haversine_miles


@dataclass(frozen=True)
class Route:
    """A path with cumulative distance and driving time at every vertex."""

    coords: list[LatLon]
    miles: list[float]
    seconds: list[float]
    road_miles: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_steps(cls, coords, step_miles, step_seconds, road_miles=None) -> "Route":
        """Build from the length and duration of each piece between vertices."""
        if len(coords) < 2 or not len(coords) - 1 == len(step_miles) == len(step_seconds):
            raise ValueError("A route needs one distance and duration per pair of vertices")
        return cls(
            coords=list(coords),
            miles=list(accumulate(step_miles, initial=0.0)),
            seconds=list(accumulate(step_seconds, initial=0.0)),
            road_miles=dict(road_miles or {}),
        )

    @property
    def roads(self) -> list[str]:
        """Road names, the one driven furthest first."""
        return sorted(self.road_miles, key=self.road_miles.get, reverse=True)

    @property
    def total_miles(self) -> float:
        return self.miles[-1]

    @property
    def total_seconds(self) -> float:
        return self.seconds[-1]

    def locate(self, mile: float) -> tuple[LatLon, float]:
        """Position and elapsed driving seconds at a distance along the route."""
        i = min(max(bisect_right(self.miles, mile) - 1, 0), len(self.coords) - 2)
        span = self.miles[i + 1] - self.miles[i]
        t = min(max((mile - self.miles[i]) / span, 0.0), 1.0) if span else 0.0
        (lat1, lon1), (lat2, lon2) = self.coords[i], self.coords[i + 1]
        position = (lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)
        return position, self.seconds[i] + (self.seconds[i + 1] - self.seconds[i]) * t

    def slice(self, start_mile: float, end_mile: float) -> list[LatLon]:
        """The part of the line between two distances, with exact end points."""
        first = bisect_right(self.miles, start_mile)
        last = bisect_right(self.miles, end_mile)
        inner = [c for c, m in zip(self.coords[first:last], self.miles[first:last]) if m < end_mile]
        return [self.locate(start_mile)[0], *inner, self.locate(end_mile)[0]]


# A detour point rarely sits exactly on the through road, so a route may leave
# the highway, touch the point and come back. These bound what counts as that.
SPUR_GAP_MILES = 0.05
SPUR_SEARCH_MILES = 25


def cut_spur(coords, step_miles, step_seconds, via_index):
    """Remove the out-and-back excursion around `via_index`, if there is one.

    Finds the longest stretch around the via point that returns to within
    SPUR_GAP_MILES of where it started and drops it from all three lists.
    """
    cumulative = list(accumulate(step_miles, initial=0.0))
    centre = cumulative[via_index]
    before = [i for i in range(via_index) if centre - cumulative[i] <= SPUR_SEARCH_MILES]
    after = [
        j for j in range(len(coords) - 1, via_index, -1)
        if cumulative[j] - centre <= SPUR_SEARCH_MILES
    ]
    # Bucket the "after" side so each "before" point checks only its neighbours.
    cell = 0.002  # degrees; wider than SPUR_GAP_MILES at any North American latitude
    buckets: dict[tuple[int, int], list[int]] = {}
    for j in after:
        key = (int(coords[j][0] // cell), int(coords[j][1] // cell))
        buckets.setdefault(key, []).append(j)

    best = None
    for i in before:
        row, col = int(coords[i][0] // cell), int(coords[i][1] // cell)
        for r in (row - 1, row, row + 1):
            for c in (col - 1, col, col + 1):
                for j in buckets.get((r, c), ()):
                    saved = cumulative[j] - cumulative[i]
                    if (best is None or saved > best[0]) and saved > 4 * SPUR_GAP_MILES:
                        if haversine_miles(coords[i], coords[j]) <= SPUR_GAP_MILES:
                            best = (saved, i, j)
    if best is None:
        return coords, step_miles, step_seconds
    _, i, j = best
    # Vertex j is dropped too: its small gap to i is absorbed by the next step.
    return (
        coords[: i + 1] + coords[j + 1:],
        step_miles[:i] + step_miles[j:],
        step_seconds[:i] + step_seconds[j:],
    )


SAME_ROAD_CELL_DEG = 0.02


def overlap(candidate: Route, other: Route, spacing_miles: float = 1.0) -> float:
    """Share of `candidate` (0-1) that runs along the same road as `other`."""

    def cells(route, spacing):
        count = max(int(route.total_miles / spacing), 1)
        for n in range(count + 1):
            lat, lon = route.locate(route.total_miles * n / count)[0]
            yield round(lat / SAME_ROAD_CELL_DEG), round(lon / SAME_ROAD_CELL_DEG)

    occupied = {
        (r + dr, c + dc)
        for r, c in set(cells(other, spacing_miles))
        for dr in (-1, 0, 1)
        for dc in (-1, 0, 1)
    }
    samples = list(cells(candidate, spacing_miles))
    return sum(sample in occupied for sample in samples) / len(samples)


def distinct_names(routes: list[Route]) -> list[list[str]]:
    """Name each route by its two main roads, without repeating a name.

    When the main roads are taken, the second one is replaced by the road that
    this route follows furthest beyond any other route.
    """
    names: list[list[str]] = []
    for route in routes:

        def extra_miles(road: str) -> float:
            others = (other.road_miles.get(road, 0) for other in routes if other is not route)
            return route.road_miles[road] - max(others, default=0)

        main = route.roads[:2]
        alternatives = [
            [route.roads[0], road]
            for road in sorted(route.roads[1:], key=extra_miles, reverse=True)
        ]
        taken = [set(name) for name in names]
        names.append(next((n for n in [main, *alternatives] if set(n) not in taken), main))
    return names
