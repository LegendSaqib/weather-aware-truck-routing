"""Split a route into evenly spaced checkpoints with arrival times."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from .geo import LatLon
from .route import Route


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    position: LatLon
    eta: datetime
    # The stretch of road this checkpoint speaks for: halfway to each neighbour.
    start_mile: float
    end_mile: float

    @property
    def miles_covered(self) -> float:
        return self.end_mile - self.start_mile


def place_checkpoints(route: Route, departure: datetime, interval_miles: float) -> list[Checkpoint]:
    """One checkpoint at the origin, every `interval_miles`, and at the destination."""
    total = route.total_miles
    marks = [0.0]
    while marks[-1] + interval_miles < total:
        marks.append(marks[-1] + interval_miles)
    marks.append(total)

    edges = [0.0, *((a + b) / 2 for a, b in zip(marks, marks[1:])), total]
    checkpoints = []
    for mile, start, end in zip(marks, edges, edges[1:]):
        position, elapsed = route.locate(mile)
        eta = departure + timedelta(seconds=elapsed)
        checkpoints.append(Checkpoint(mile, position, eta, start, end))
    return checkpoints
