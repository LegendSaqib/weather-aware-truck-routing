"""Turn a trip request into the responses the browser draws."""

from datetime import datetime, timedelta

from api.domain.checkpoints import Checkpoint, place_checkpoints
from api.domain.corridor import corridor_grid
from api.domain.geo import LatLon, simplify
from api.domain.recommendation import RouteSummary, explain, rank, summarise
from api.domain.risk import (
    NO_TRAVEL_ABOVE_LIMIT,
    THRESHOLDS,
    RiskAssessment,
    RiskLevel,
    Weather,
    assess,
)
from api.domain.route import Route, distinct_names

from .routing import ROUTES_WANTED, find_routes
from .weather import fetch_forecasts

HEATMAP_HOURS = 48


def _lon_lat(coords: list[LatLon]) -> list[list[float]]:
    """GeoJSON order, at roughly one metre of precision."""
    return [[round(lon, 5), round(lat, 5)] for lat, lon in coords]


def _checkpoint_json(point: Checkpoint, weather: Weather, risk: RiskAssessment) -> dict:
    return {
        "mile": round(point.mile, 1),
        "lat": round(point.position[0], 5),
        "lon": round(point.position[1], 5),
        "eta": point.eta.isoformat(),
        "miles_covered": round(point.miles_covered, 1),
        "risk": int(risk.level),
        "drivers": risk.drivers,
        "load_adjusted": risk.load_adjusted,
        "wind_mph": round(weather.wind_mph, 1),
        "gust_mph": None if weather.gust_mph is None else round(weather.gust_mph, 1),
        "rain_in_hr": round(weather.rain_in_hr, 3),
        "snow_in_hr": round(weather.snow_in_hr, 3),
    }


def _segments_json(route: Route, points: list[Checkpoint], levels: list[RiskLevel]) -> list[dict]:
    """The route line, cut where the risk level changes."""
    spans: list[list] = []
    for point, level in zip(points, levels):
        if spans and spans[-1][0] == level:
            spans[-1][2] = point.end_mile
        else:
            spans.append([level, point.start_mile, point.end_mile])
    return [
        {"risk": int(level), "coordinates": _lon_lat(simplify(route.slice(start, end)))}
        for level, start, end in spans
    ]


def _summary_json(summary: RouteSummary) -> dict:
    return {
        "worst_risk": int(summary.worst_level),
        "average_risk": round(summary.average_risk, 2),
        "miles_by_risk": [round(summary.miles_by_level[level], 1) for level in RiskLevel],
        "duration_seconds": round(summary.duration_seconds),
        "passable": summary.passable,
    }


def plan_trip(
    origin: LatLon, destination: LatLon, departure: datetime, load_lb: float, interval_miles: int
) -> dict:
    found = find_routes(origin, destination, load_lb)
    checkpoints = [place_checkpoints(route, departure, interval_miles) for route in found.routes]

    # One weather lookup for all routes, so shared roads are only fetched once.
    flat = [point for points in checkpoints for point in points]
    forecasts = fetch_forecasts(
        [point.position for point in flat], departure, max(point.eta for point in flat)
    )
    conditions = iter([forecast.at(point.eta) for forecast, point in zip(forecasts, flat)])

    names = distinct_names(found.routes)
    routes, summaries = [], []
    for index, (route, points) in enumerate(zip(found.routes, checkpoints)):
        weather = [next(conditions) for _ in points]
        risks = [assess(w, load_lb) for w in weather]
        levels = [risk.level for risk in risks]
        summary = summarise(
            [(point.miles_covered, level) for point, level in zip(points, levels)],
            route.total_seconds,
        )
        summaries.append(summary)
        routes.append({
            "id": index,
            "roads": names[index],
            "distance_miles": round(route.total_miles, 1),
            "arrival": points[-1].eta.isoformat(),
            **_summary_json(summary),
            "checkpoints": [_checkpoint_json(*row) for row in zip(points, weather, risks)],
            "segments": _segments_json(route, points, levels),
        })

    order = rank(summaries)
    for position, index in enumerate(order, start=1):
        routes[index]["rank"] = position
    grid = corridor_grid(found.routes)
    return {
        "departure": departure.isoformat(),
        "load_lb": load_lb,
        "interval_miles": interval_miles,
        "routing_engine": found.engine,
        "truck_times": found.truck_profile,
        "has_all_routes": len(routes) == ROUTES_WANTED,
        "recommendation": {
            "route_id": order[0] if summaries[order[0]].passable else None,
            "reason": explain(summaries, order),
        },
        "routes": [routes[index] for index in order],
        "heatmap_grid": {
            "origin": grid.origin,
            "step": grid.step,
            "rows": grid.rows,
            "cols": grid.cols,
            "nodes": grid.nodes,
        },
    }


def build_heatmap(points: list[LatLon], start: datetime, load_lb: float) -> dict:
    """Hourly conditions for every grid point, from `start` to 48 hours later.

    Each series is a list of points, each a list of hours, so the browser can
    move through time without asking the server again.
    """
    moments = [start + timedelta(hours=h) for h in range(HEATMAP_HOURS + 1)]
    result = {
        "start": start.isoformat(),
        "thresholds": THRESHOLDS,
        "no_travel_above_limit": NO_TRAVEL_ABOVE_LIMIT,
        "wind": [],
        "rain": [],
        "snow": [],
        "risk": [],
    }
    for forecast in fetch_forecasts(points, start, moments[-1]):
        series = [forecast.at(moment) for moment in moments]
        result["wind"].append([round(w.wind_mph, 1) for w in series])
        result["rain"].append([round(w.rain_in_hr, 3) for w in series])
        result["snow"].append([round(w.snow_in_hr, 3) for w in series])
        result["risk"].append([int(assess(w, load_lb).level) for w in series])
    return result
