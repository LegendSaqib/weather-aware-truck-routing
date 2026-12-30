"""Weather risk classification for a loaded truck.

Every threshold from the brief lives in this module and nowhere else.
"""

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


@dataclass(frozen=True)
class Weather:
    """Conditions at one place and time. Wind in mph, rain and snow in in/hr."""

    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    gust_mph: float | None = None


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    load_adjusted: bool

    @property
    def drivers(self) -> list[str]:
        """The conditions responsible for the overall level; empty when low."""
        if self.level == RiskLevel.LOW:
            return []
        return [name for name in ("wind", "rain", "snow") if getattr(self, name) == self.level]


# Lower bound (inclusive) of Moderate, High and Severe.
WIND_BOUNDS = (25, 35, 45)
RAIN_BOUNDS = (0.10, 0.25, 0.50)
SNOW_BOUNDS = (0.5, 1.0, 2.0)

WIND_NO_TRAVEL_FROM = 55  # at or above
RAIN_NO_TRAVEL_ABOVE = 1.00  # strictly above
SNOW_NO_TRAVEL_ABOVE = 3.0  # strictly above

# Where each level above Low begins, for legends and colour scales.
THRESHOLDS = {
    "wind": (*WIND_BOUNDS, WIND_NO_TRAVEL_FROM),
    "rain": (*RAIN_BOUNDS, RAIN_NO_TRAVEL_ABOVE),
    "snow": (*SNOW_BOUNDS, SNOW_NO_TRAVEL_ABOVE),
}
# Conditions whose No Travel limit itself is still Severe.
NO_TRAVEL_ABOVE_LIMIT = ("rain", "snow")

SEVERE_WIND_LOAD_LIMIT_LB = 30_000
HIGH_WIND_LOAD_LIMIT_LB = 40_000


def _level_from_bounds(value: float, bounds: tuple[float, ...]) -> RiskLevel:
    return RiskLevel(sum(value >= bound for bound in bounds))


def classify_wind(wind_mph: float) -> RiskLevel:
    if wind_mph >= WIND_NO_TRAVEL_FROM:
        return RiskLevel.NO_TRAVEL
    return _level_from_bounds(wind_mph, WIND_BOUNDS)


def classify_rain(rain_in_hr: float) -> RiskLevel:
    if rain_in_hr > RAIN_NO_TRAVEL_ABOVE:
        return RiskLevel.NO_TRAVEL
    return _level_from_bounds(rain_in_hr, RAIN_BOUNDS)


def classify_snow(snow_in_hr: float) -> RiskLevel:
    if snow_in_hr > SNOW_NO_TRAVEL_ABOVE:
        return RiskLevel.NO_TRAVEL
    return _level_from_bounds(snow_in_hr, SNOW_BOUNDS)


def adjust_wind_for_load(level: RiskLevel, load_lb: float) -> RiskLevel:
    """Raise the wind level for heavy loads, following the brief's load rules."""
    if level == RiskLevel.SEVERE and load_lb > SEVERE_WIND_LOAD_LIMIT_LB:
        return RiskLevel.NO_TRAVEL
    if level == RiskLevel.HIGH and load_lb > HIGH_WIND_LOAD_LIMIT_LB:
        return RiskLevel.SEVERE
    return level


def assess(weather: Weather, load_lb: float) -> RiskAssessment:
    """The worst single condition decides the overall level."""
    base_wind = classify_wind(weather.wind_mph)
    wind = adjust_wind_for_load(base_wind, load_lb)
    rain = classify_rain(weather.rain_in_hr)
    snow = classify_snow(weather.snow_in_hr)
    level = max(wind, rain, snow)
    return RiskAssessment(
        level=level,
        wind=wind,
        rain=rain,
        snow=snow,
        load_adjusted=wind != base_wind and wind == level,
    )
