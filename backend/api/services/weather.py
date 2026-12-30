"""Hourly forecasts from Open-Meteo, read at an exact moment."""

import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache

from api.domain.geo import LatLon
from api.domain.risk import Weather

from .http import ProviderError, fetch_json

FORECAST_DAYS = 16
CACHE_SECONDS = 30 * 60
LOCATIONS_PER_REQUEST = 100
PARALLEL_REQUESTS = 4
# Every location counts against Open-Meteo's quota of 600 per minute, so
# positions share a grid cell of 0.1 degrees (about 7 miles), and long trips
# sampled densely move to wider cells to stay inside the budget.
CELL_SIZES_DEG = (0.1, 0.2, 0.3, 0.4)
MAX_LOCATIONS = 300
VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
HOUR = 3600


class ForecastUnavailable(Exception):
    """The forecast does not cover the requested time."""


@dataclass(frozen=True)
class HourlyForecast:
    """Aligned hourly series; index 0 is the hour starting at `start` (epoch)."""

    start: int
    wind: list[float | None]
    gust: list[float | None]
    rain: list[float | None]
    snow: list[float | None]

    def at(self, moment: datetime) -> Weather:
        """Wind is interpolated between hours, and rounded to the forecast's own
        precision so that the value shown is the value classified.

        Open-Meteo stamps precipitation at the end of the hour it fell in, so
        the rate at 14:20 is the value stamped 15:00.
        """
        position = (moment.timestamp() - self.start) / HOUR
        hour = math.floor(position)
        if hour < 0 or hour + 1 >= len(self.wind):
            raise ForecastUnavailable
        fraction = position - hour
        winds = self.wind[hour], self.wind[hour + 1]
        gusts = self.gust[hour], self.gust[hour + 1]
        rain, snow = self.rain[hour + 1], self.snow[hour + 1]
        # Missing data must never be read as calm weather.
        if None in (*winds, rain, snow):
            raise ForecastUnavailable
        return Weather(
            wind_mph=round(winds[0] + (winds[1] - winds[0]) * fraction, 1),
            rain_in_hr=rain,
            snow_in_hr=snow,
            gust_mph=None if None in gusts else round(gusts[0] + (gusts[1] - gusts[0]) * fraction, 1),
        )


def _add(a: float | None, b: float | None) -> float | None:
    """Rounded to Open-Meteo's precision: 0.01 + 0.09 must reach the 0.10 limit."""
    return None if a is None or b is None else round(a + b, 3)


def _parse(location: dict) -> HourlyForecast:
    hourly = location["hourly"]
    return HourlyForecast(
        start=hourly["time"][0],
        wind=hourly["wind_speed_10m"],
        gust=hourly["wind_gusts_10m"],
        # `rain` is large-scale rain only; convective showers are separate.
        rain=[_add(r, s) for r, s in zip(hourly["rain"], hourly["showers"])],
        snow=hourly["snowfall"],
    )


def _request(cells: list[LatLon], first_day: str, last_day: str) -> list[HourlyForecast]:
    params = {
        "latitude": ",".join(f"{lat:.2f}" for lat, _ in cells),
        "longitude": ",".join(f"{lon:.2f}" for _, lon in cells),
        "hourly": ",".join(VARIABLES),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "UTC",
        "start_date": first_day,
        "end_date": last_day,
    }
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY
    data = fetch_json(
        "Open-Meteo", "GET", f"{settings.OPEN_METEO_URL}/v1/forecast", params=params, timeout=20
    )
    locations = data if isinstance(data, list) else [data]
    if len(locations) != len(cells):
        raise ProviderError("Open-Meteo", "returned an unexpected number of locations")
    return [_parse(location) for location in locations]


def _choose_cells(points: list[LatLon]) -> list[LatLon]:
    """The grid cell of every point, using the smallest cells the budget allows."""
    for size in CELL_SIZES_DEG:
        cells = [(round(round(a / size) * size, 2), round(round(b / size) * size, 2)) for a, b in points]
        if len(set(cells)) <= MAX_LOCATIONS:
            break
    return cells


def fetch_forecasts(points: list[LatLon], start: datetime, end: datetime) -> list[HourlyForecast]:
    """One forecast per point, covering start to end, fetched in as few calls as possible."""
    today = datetime.now(timezone.utc).date()
    first_day = start.astimezone(timezone.utc).date()
    last_day = (end + timedelta(hours=1)).astimezone(timezone.utc).date()
    if last_day > today + timedelta(days=FORECAST_DAYS - 1):
        raise ForecastUnavailable

    cells = _choose_cells(points)
    period = f"{first_day}:{last_day}"
    keys = {cell: f"forecast:{cell[0]}:{cell[1]}:{period}" for cell in cells}
    cached = cache.get_many(keys.values())
    forecasts = {cell: cached[key] for cell, key in keys.items() if key in cached}

    missing = [cell for cell in keys if cell not in forecasts]
    if missing:
        chunks = [
            missing[i : i + LOCATIONS_PER_REQUEST]
            for i in range(0, len(missing), LOCATIONS_PER_REQUEST)
        ]
        with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
            results = pool.map(lambda chunk: _request(chunk, str(first_day), str(last_day)), chunks)
            fetched = {
                cell: forecast
                for chunk, batch in zip(chunks, results)
                for cell, forecast in zip(chunk, batch)
            }
        cache.set_many({keys[cell]: f for cell, f in fetched.items()}, CACHE_SECONDS)
        forecasts.update(fetched)
    return [forecasts[cell] for cell in cells]
