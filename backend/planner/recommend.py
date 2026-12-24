"""Lexicographic route ranking: weather first, travel time as the tie-breaker."""

from .risk import NO_TRAVEL, SEVERE, HIGH

# (label, value extractor). Rounding lets near-identical routes fall through to the next rule.
CRITERIA = [
    ("fewer No Travel miles", lambda s: round(s["miles_by_level"][NO_TRAVEL])),
    ("fewer Severe miles", lambda s: round(s["miles_by_level"][SEVERE])),
    ("fewer High miles", lambda s: round(s["miles_by_level"][HIGH])),
    ("lower average risk", lambda s: round(s["average_risk"], 2)),
    ("shorter travel time", lambda s: s["duration_s"]),
]


def sort_key(summary):
    return tuple(value(summary) for _, value in CRITERIA)


def rank(summaries):
    """Return route indexes ordered best first."""
    return sorted(range(len(summaries)), key=lambda i: sort_key(summaries[i]))


def explain(summaries, order):
    """One plain-language sentence saying which rule decided the winner."""
    best = summaries[order[0]]
    if len(order) == 1:
        return "Only one route is available for this trip."
    runner_up = summaries[order[1]]
    for label, value in CRITERIA:
        if value(best) != value(runner_up):
            return f"Route {best['name']} beats Route {runner_up['name']} on {label}."
    return f"Route {best['name']} ties Route {runner_up['name']} on every rule."
