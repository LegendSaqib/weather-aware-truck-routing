"""Summarise route risk and rank routes by the brief's preference order."""

from dataclasses import dataclass

from .risk import RiskLevel


@dataclass(frozen=True)
class RouteSummary:
    miles_by_level: dict[RiskLevel, float]
    average_risk: float  # mile-weighted mean of the 0-4 risk levels
    worst_level: RiskLevel
    duration_seconds: float

    @property
    def passable(self) -> bool:
        return self.worst_level < RiskLevel.NO_TRAVEL


def summarise(stretches: list[tuple[float, RiskLevel]], duration_seconds: float) -> RouteSummary:
    """Summarise (miles, level) stretches covering a whole route."""
    miles_by_level = {level: 0.0 for level in RiskLevel}
    for miles, level in stretches:
        miles_by_level[level] += miles
    total = sum(miles_by_level.values())
    weighted = sum(level * miles for level, miles in miles_by_level.items())
    return RouteSummary(
        miles_by_level=miles_by_level,
        average_risk=weighted / total if total else 0.0,
        worst_level=max(level for _, level in stretches),
        duration_seconds=duration_seconds,
    )


def preference_key(summary: RouteSummary) -> tuple:
    """Lower is better.

    No Travel miles come first: a closed stretch outweighs everything else.
    Values are rounded so that differences smaller than the sampling can
    resolve count as ties and fall through to the next criterion.
    """
    miles = summary.miles_by_level
    return (
        round(miles[RiskLevel.NO_TRAVEL]),
        round(miles[RiskLevel.SEVERE]),
        round(miles[RiskLevel.HIGH]),
        round(summary.average_risk, 2),
        summary.duration_seconds,
    )


def rank(summaries: list[RouteSummary]) -> list[int]:
    """Indexes of the routes, best first."""
    return sorted(range(len(summaries)), key=lambda i: preference_key(summaries[i]))


def format_duration(seconds: float) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def explain(summaries: list[RouteSummary], order: list[int]) -> str:
    """One sentence naming the criterion that decided the ranking."""
    best = summaries[order[0]]
    if not best.passable:
        return (
            "Every route crosses No Travel conditions at the time you would reach them. "
            "Delay departure or reduce the load."
        )
    if len(order) == 1:
        return "This is the only distinct route available for this trip."

    runner_up = summaries[order[1]]
    best_key, other_key = preference_key(best), preference_key(runner_up)
    decided_by = next((i for i, (a, b) in enumerate(zip(best_key, other_key)) if a != b), None)
    if decided_by == 0:
        return "It avoids the No Travel conditions found on the other routes."
    if decided_by in (1, 2):
        name = "Severe" if decided_by == 1 else "High"
        return (
            f"It has the fewest {name} risk miles: {best_key[decided_by]} mi, "
            f"against {other_key[decided_by]} mi on the next best route."
        )
    if decided_by == 3:
        return (
            f"It has the lowest average risk: {best_key[3]:.2f} out of 4, "
            f"against {other_key[3]:.2f} on the next best route."
        )
    saved = runner_up.duration_seconds - best.duration_seconds
    if saved < 60:
        return "Weather risk and travel time are equal on the two best routes."
    return (
        "Weather risk is level with the next best route, "
        f"and this one is {format_duration(saved)} faster."
    )
