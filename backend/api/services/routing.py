"""Find three distinct driving routes between two points.

Valhalla is preferred because it has a real truck profile, but its public
server rejects trips over 1,500 km. OSRM has no such limit and only a car
profile, so it covers long trips and Valhalla outages. All routes of a trip
come from the same engine; otherwise their travel times are not comparable.
"""

import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings

from api.domain.geo import LatLon, decode_polyline, haversine_miles, offset_from_midpoint
from api.domain.route import Route, cut_spur, overlap

from .http import ProviderError, fetch_json

logger = logging.getLogger(__name__)

ROUTES_WANTED = 3
METERS_PER_MILE = 1609.344

# Beyond this straight-line distance Valhalla's limit rules out any detour.
VALHALLA_MAX_DIRECT_MILES = 750
MAX_OVERLAP = 0.85
MAX_DURATION_RATIO = 1.75
# Applied only when the stricter limits leave fewer than three routes, as on
# trips where one highway is the only sensible way through.
FALLBACK_MAX_OVERLAP = 0.97
FALLBACK_MAX_DURATION_RATIO = 2.5
# Detour points to try, as a share of the trip length to either side.
# Narrow detours are the most natural; wide ones reach the next parallel highway.
DETOUR_ROUNDS = ((0.10, -0.10), (0.20, -0.20), (0.35, -0.35))


class NoRouteFound(Exception):
    """The two places are not connected by road."""


@dataclass(frozen=True)
class RouteSet:
    routes: list[Route]
    engine: str
    truck_profile: bool


def _road_name(name: str) -> str:
    """One short form per numbered road.

    "I 80 East", "I 80 Expr" and "South Interstate 80" all become "I-80".
    """
    name = re.sub(r"^(North|South|East|West) (?=Interstate|I |US)", "", name)
    name = re.sub(r"^Interstate( Highway)?\b", "I", name)
    name = re.sub(r"^(US|U\.S\.) (Highway|Route)\b", "US", name)
    numbered = re.match(r"([A-Z]{1,3})[ -]?(\d+[A-Z]?)\b", name)
    return "-".join(numbered.groups()) if numbered else name


class Valhalla:
    name = "Valhalla (truck profile)"
    truck_profile = True

    def _request(self, locations: list[LatLon], load_lb: float, **extra) -> dict:
        body = {
            "locations": [{"lat": lat, "lon": lon} for lat, lon in locations],
            "costing": "truck",
            "costing_options": {"truck": {"weight": self._gross_tonnes(load_lb)}},
            "units": "miles",
            "directions_options": {"units": "miles"},
            **extra,
        }
        return fetch_json("Valhalla", "POST", f"{settings.VALHALLA_URL}/route", json=body)

    @staticmethod
    def _gross_tonnes(load_lb: float) -> float:
        """Load plus an empty tractor-trailer, so weight limits are respected."""
        return round((load_lb + settings.TRUCK_TARE_LB) / 2204.62, 1)

    def _parse(self, trip: dict) -> Route:
        coords, step_miles, step_seconds = [], [], []
        roads: Counter = Counter()
        via_index = None
        for leg in trip["legs"]:
            shape = decode_polyline(leg["shape"], precision=6)
            lengths = [haversine_miles(a, b) for a, b in zip(shape, shape[1:])]
            times = [0.0] * len(lengths)
            for maneuver in leg["maneuvers"]:
                begin, end = maneuver["begin_shape_index"], maneuver["end_shape_index"]
                length = sum(lengths[begin:end])
                for i in range(begin, end):
                    share = lengths[i] / length if length else 1 / (end - begin)
                    times[i] = maneuver["time"] * share
                if maneuver.get("street_names"):
                    roads[_road_name(maneuver["street_names"][0])] += maneuver["length"]
            if coords:
                via_index = len(coords) - 1
                shape = shape[1:]
            coords += shape
            step_miles += lengths
            step_seconds += times
        if via_index:
            coords, step_miles, step_seconds = cut_spur(coords, step_miles, step_seconds, via_index)
        return Route.from_steps(coords, step_miles, step_seconds, roads)

    def direct(self, origin: LatLon, destination: LatLon, load_lb: float) -> list[Route]:
        data = self._request([origin, destination], load_lb, alternates=ROUTES_WANTED - 1)
        trips = [data["trip"], *(alternate["trip"] for alternate in data.get("alternates", []))]
        return [self._parse(trip) for trip in trips]

    def through(self, origin, via, destination, load_lb) -> Route:
        return self._parse(self._request([origin, via, destination], load_lb)["trip"])


class Osrm:
    name = "OSRM (car profile)"
    truck_profile = False

    def _request(self, locations: list[LatLon], alternatives: int | bool) -> list[Route]:
        path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in locations)
        data = fetch_json(
            "OSRM",
            "GET",
            f"{settings.OSRM_URL}/route/v1/driving/{path}",
            params={
                "alternatives": str(alternatives).lower(),
                "overview": "full",
                "geometries": "polyline",
                "annotations": "distance,duration",
                "steps": "true",
            },
            timeout=25,
        )
        return [self._parse(route) for route in data["routes"]]

    def _parse(self, data: dict) -> Route:
        coords = decode_polyline(data["geometry"])
        step_miles, step_seconds = [], []
        roads: Counter = Counter()
        for leg in data["legs"]:
            step_miles += [m / METERS_PER_MILE for m in leg["annotation"]["distance"]]
            step_seconds += leg["annotation"]["duration"]
            for step in leg["steps"]:
                name = (step.get("ref") or step.get("name") or "").split(";")[0].strip()
                if name:
                    roads[_road_name(name)] += step["distance"] / METERS_PER_MILE
        if len(data["legs"]) == 2:
            via_index = len(data["legs"][0]["annotation"]["distance"])
            coords, step_miles, step_seconds = cut_spur(coords, step_miles, step_seconds, via_index)
        return Route.from_steps(coords, step_miles, step_seconds, roads)

    def direct(self, origin, destination, load_lb) -> list[Route]:
        return self._request([origin, destination], ROUTES_WANTED)

    def through(self, origin, via, destination, load_lb) -> Route:
        return self._request([origin, via, destination], False)[0]


def _snap_to_main_roads(points: list[LatLon], trip_miles: float) -> list[LatLon]:
    """Move detour points to nearby main roads; a point with none nearby stays put."""
    road_class = "trunk" if trip_miles > 60 else "secondary"
    body = {
        "locations": [
            {
                "lat": lat,
                "lon": lon,
                "search_cutoff": 60_000,
                "search_filter": {"min_road_class": road_class},
            }
            for lat, lon in points
        ],
        "costing": "truck",
        "verbose": False,
    }
    try:
        results = fetch_json("Valhalla", "POST", f"{settings.VALHALLA_URL}/locate", json=body)
    except ProviderError:
        return points
    snapped = []
    for point, result in zip(points, results, strict=True):
        edges = result.get("edges")
        snapped.append(
            (edges[0]["correlated_lat"], edges[0]["correlated_lon"]) if edges else point
        )
    return snapped


def _is_useful(
    candidate: Route,
    chosen: list[Route],
    max_overlap: float = MAX_OVERLAP,
    max_duration_ratio: float = MAX_DURATION_RATIO,
) -> bool:
    if not chosen:
        return True
    fastest = min(route.total_seconds for route in chosen)
    return candidate.total_seconds <= fastest * max_duration_ratio and all(
        overlap(candidate, route) <= max_overlap for route in chosen
    )


def _collect_routes(engine, origin, destination, load_lb) -> list[Route]:
    """The engine's own alternatives, topped up with detours until there are three."""
    chosen: list[Route] = []
    spare: list[Route] = []

    def consider(routes: list[Route]) -> None:
        for route in routes:
            if len(chosen) < ROUTES_WANTED and _is_useful(route, chosen):
                chosen.append(route)
            else:
                spare.append(route)

    consider(engine.direct(origin, destination, load_lb))

    if len(chosen) < ROUTES_WANTED:
        fractions = [fraction for pair in DETOUR_ROUNDS for fraction in pair]
        points = [offset_from_midpoint(origin, destination, fraction) for fraction in fractions]
        via_points = _snap_to_main_roads(points, haversine_miles(origin, destination))

        def detour(via: LatLon) -> Route | None:
            try:
                return engine.through(origin, via, destination, load_lb)
            except ProviderError:
                return None

        with ThreadPoolExecutor(2) as pool:
            for i in range(0, len(via_points), 2):
                if len(chosen) >= ROUTES_WANTED:
                    break
                found = [route for route in pool.map(detour, via_points[i : i + 2]) if route]
                consider(sorted(found, key=lambda route: route.total_seconds))

    for route in sorted(spare, key=lambda route: route.total_seconds):
        if len(chosen) < ROUTES_WANTED and _is_useful(
            route, chosen, FALLBACK_MAX_OVERLAP, FALLBACK_MAX_DURATION_RATIO
        ):
            chosen.append(route)
    return chosen


def find_routes(origin: LatLon, destination: LatLon, load_lb: float) -> RouteSet:
    engines = [Osrm()]
    if haversine_miles(origin, destination) <= VALHALLA_MAX_DIRECT_MILES:
        engines.insert(0, Valhalla())

    best: RouteSet | None = None
    errors: list[ProviderError] = []
    for engine in engines:
        try:
            routes = _collect_routes(engine, origin, destination, load_lb)
        except ProviderError as error:
            logger.warning("Routing with %s failed: %s", engine.name, error)
            errors.append(error)
            continue
        if best is None or len(routes) > len(best.routes):
            best = RouteSet(routes, engine.name, engine.truck_profile)
        if len(routes) >= ROUTES_WANTED:
            break

    if best:
        return best
    # A 4xx from the last engine means it understood us and found no road.
    if errors[-1].status in (400, 404):
        raise NoRouteFound
    raise errors[-1]
