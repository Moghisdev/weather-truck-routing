"""Builds the trip plan: routes -> checkpoints -> weather -> risk -> ranking -> heatmap."""
from math import cos, radians

from django.core.cache import cache

from . import routing, weather
from .errors import PlannerError
from .geo import haversine, interpolate, offset_point, point_at
from .recommend import explain, rank
from .risk import LEVEL_NAMES, assess

HEATMAP_HOURS = 48
HEATMAP_MAX_POINTS = 150
MAP_POINTS_PER_ROUTE = 1500


def checkpoint_miles(length, interval):
    """0, interval, 2*interval, ... and always the destination."""
    miles = [i * interval for i in range(int(length // interval) + 1)]
    if length - miles[-1] > 1:
        miles.append(length)
    else:
        miles[-1] = length
    return miles


def segment_bounds(miles):
    """Each checkpoint stands for the road halfway to its neighbours."""
    edges = [miles[0]] + [(a + b) / 2 for a, b in zip(miles, miles[1:])] + [miles[-1]]
    return list(zip(edges, edges[1:]))


def build_checkpoints(path, departure_ts, interval):
    result = []
    miles = checkpoint_miles(path.length, interval)
    for mile, (start, end) in zip(miles, segment_bounds(miles)):
        lat, lon = point_at(path, mile)
        result.append(
            {
                "mile": round(mile, 1),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "eta": departure_ts + interpolate(path.miles, path.seconds, mile),
                "from_mile": round(start, 2),
                "to_mile": round(end, 2),
            }
        )
    return result


def apply_weather(checkpoints, forecast, load_lb):
    for c in checkpoints:
        conditions = forecast.at((c["lat"], c["lon"]), c["eta"])
        result = assess(
            conditions["wind_mph"], conditions["rain_in"], conditions["snow_in"], load_lb
        )
        c.update(conditions, level=result.level, causes=result.causes)


def summarize(name, path, checkpoints):
    miles_by_level = [0.0] * len(LEVEL_NAMES)
    for c in checkpoints:
        miles_by_level[c["level"]] += c["to_mile"] - c["from_mile"]
    total = sum(miles_by_level) or 1
    worst = max(checkpoints, key=lambda c: c["level"])
    return {
        "name": name,
        "distance_mi": round(path.length, 1),
        "duration_s": round(path.duration),
        "miles_by_level": [round(m, 1) for m in miles_by_level],
        "average_risk": round(sum(i * m for i, m in enumerate(miles_by_level)) / total, 3),
        "max_level": worst["level"],
        "max_wind_mph": max(c["wind_mph"] for c in checkpoints),
    }


def map_geometry(path):
    """Thin the polyline for the browser, keeping mileage so it can be coloured by risk."""
    step = max(1, len(path.points) // MAP_POINTS_PER_ROUTE)
    keep = list(range(0, len(path.points), step))
    if keep[-1] != len(path.points) - 1:
        keep.append(len(path.points) - 1)
    return [
        [
            round(path.points[i][0], 5),
            round(path.points[i][1], 5),
            round(path.miles[i], 2),
            round(path.seconds[i]),
        ]
        for i in keep
    ]


def corridor_points(paths):
    """Grid of sample points along and beside every route, capped for API usage."""
    spacing = 30.0
    while True:
        chosen = {}
        for path in paths:
            count = int(path.length // spacing) + 1
            for i in range(count + 1):
                mile = min(path.length, i * spacing)
                here = point_at(path, mile)
                before = point_at(path, max(0, mile - 5))
                after = point_at(path, min(path.length, mile + 5))
                for side in (-1, 0, 1):
                    p = offset_point(before, after, here, side * spacing)
                    row = round(p[0] * 69 / spacing)
                    col = round(p[1] * 69 * cos(radians(p[0])) / spacing)
                    chosen.setdefault((row, col), (round(p[0], 2), round(p[1], 2)))
        if len(chosen) <= HEATMAP_MAX_POINTS:
            return list(chosen.values()), spacing
        spacing *= 1.25


def build_heatmap(paths, departure_ts, load_lb):
    points, spacing = corridor_points(paths)
    hours = [departure_ts + h * weather.HOUR for h in range(HEATMAP_HOURS + 1)]
    forecast = weather.fetch(points, hours[0], hours[-1])
    levels = []
    for p in points:
        series = []
        for ts in hours:
            c = forecast.at(p, ts)
            series.append(assess(c["wind_mph"], c["rain_in"], c["snow_in"], load_lb).level)
        levels.append(series)
    return {"hours": hours, "points": points, "levels": levels, "spacing_mi": round(spacing)}


def cached_routes(origin, destination, load_lb):
    key = f"route:{origin}:{destination}:{load_lb}".replace(" ", "")
    paths = cache.get(key)
    if paths is None:
        paths = routing.get_routes(origin, destination, load_lb)
        cache.set(key, paths, 60 * 60)
    return paths


def plan_trip(origin, destination, departure_ts, load_lb, interval):
    if haversine(origin, destination) < 1:
        raise PlannerError("Origin and destination are the same place.", status=400)
    paths = cached_routes(origin, destination, load_lb)
    names = [chr(ord("A") + i) for i in range(len(paths))]
    checkpoint_sets = [build_checkpoints(p, departure_ts, interval) for p in paths]

    every_point = [(c["lat"], c["lon"]) for cps in checkpoint_sets for c in cps]
    last_eta = max(cps[-1]["eta"] for cps in checkpoint_sets)
    forecast = weather.fetch(every_point, departure_ts, last_eta)

    routes, summaries = [], []
    for name, path, checkpoints in zip(names, paths, checkpoint_sets):
        apply_weather(checkpoints, forecast, load_lb)
        summary = summarize(name, path, checkpoints)
        summaries.append(summary)
        routes.append({**summary, "checkpoints": checkpoints, "geometry": map_geometry(path)})

    order = rank(summaries)
    warnings = []
    if len(routes) < routing.ROUTE_COUNT:
        warnings.append(f"Only {len(routes)} distinct truck route(s) exist for this trip.")
    if summaries[order[0]]["max_level"] == len(LEVEL_NAMES) - 1:
        warnings.append(
            "Every route crosses No Travel conditions, including the recommended one. "
            "Delay your departure."
        )

    try:
        heatmap = build_heatmap(paths, departure_ts, load_lb)
    except PlannerError as exc:
        heatmap = None
        warnings.append(f"Heatmap unavailable: {exc}")

    return {
        "routes": routes,
        "recommended": order[0],
        "reason": explain(summaries, order),
        "warnings": warnings,
        "heatmap": heatmap,
    }
