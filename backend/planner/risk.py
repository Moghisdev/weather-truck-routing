"""Weather risk rules. Pure functions, no I/O."""
from dataclasses import dataclass

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LEVEL_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"]


def wind_level(mph, load_lb):
    if mph >= 55:
        return NO_TRAVEL
    if mph >= 45:
        return NO_TRAVEL if load_lb > 30_000 else SEVERE
    if mph >= 35:
        return SEVERE if load_lb > 40_000 else HIGH
    if mph >= 25:
        return MODERATE
    return LOW


def rain_level(inches_per_hour):
    # A shared boundary (e.g. 0.25) counts as the higher level; only >1.00 is No Travel.
    if inches_per_hour > 1.00:
        return NO_TRAVEL
    if inches_per_hour >= 0.50:
        return SEVERE
    if inches_per_hour >= 0.25:
        return HIGH
    if inches_per_hour >= 0.10:
        return MODERATE
    return LOW


def snow_level(inches_per_hour):
    if inches_per_hour > 3.0:
        return NO_TRAVEL
    if inches_per_hour >= 2.0:
        return SEVERE
    if inches_per_hour >= 1.0:
        return HIGH
    if inches_per_hour >= 0.5:
        return MODERATE
    return LOW


@dataclass(frozen=True)
class Assessment:
    level: int
    causes: tuple  # which hazards produced the level, empty when Low


def assess(wind_mph, rain_in, snow_in, load_lb):
    """The checkpoint level is the worst of the three hazards."""
    levels = {
        "wind": wind_level(wind_mph, load_lb),
        "rain": rain_level(rain_in),
        "snow": snow_level(snow_in),
    }
    worst = max(levels.values())
    causes = tuple(k for k, v in levels.items() if v == worst) if worst > LOW else ()
    return Assessment(worst, causes)
