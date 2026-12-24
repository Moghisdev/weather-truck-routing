"""Truck routes from Valhalla, with up to three distinct options per trip."""
import threading
import time
from dataclasses import dataclass

import requests
from django.conf import settings

from .errors import PlannerError
from .geo import decode_polyline, haversine, offset_point, point_at

ROUTE_COUNT = 3
# The public Valhalla server rejects requests longer than 1500 km (932 mi) in a straight line.
MAX_REQUEST_MILES = 880
EMPTY_TRUCK_LB = 35_000
LB_PER_METRIC_TON = 2204.62

_throttle_lock = threading.Lock()
_last_call = 0.0


@dataclass
class Path:
    points: list  # [(lat, lon)]
    miles: list  # cumulative miles at each point
    seconds: list  # cumulative driving seconds at each point

    @property
    def length(self):
        return self.miles[-1]

    @property
    def duration(self):
        return self.seconds[-1]


def join(paths):
    """Stitch consecutive legs into one path."""
    result = Path([], [], [])
    for p in paths:
        base_mi = result.miles[-1] if result.miles else 0
        base_s = result.seconds[-1] if result.seconds else 0
        result.points += p.points
        result.miles += [base_mi + m for m in p.miles]
        result.seconds += [base_s + s for s in p.seconds]
    return result


def parse_trip(trip):
    """Turn a Valhalla trip into a Path, using per-maneuver times for accurate ETAs."""
    legs = []
    for leg in trip["legs"]:
        points = decode_polyline(leg["shape"])
        miles = [0.0]
        for a, b in zip(points, points[1:]):
            miles.append(miles[-1] + haversine(a, b))
        seconds = [0.0] * len(points)
        elapsed = 0.0
        for m in leg["maneuvers"]:
            i, j = m["begin_shape_index"], m["end_shape_index"]
            span = miles[j] - miles[i]
            for k in range(i, j + 1):
                seconds[k] = elapsed + m["time"] * ((miles[k] - miles[i]) / span if span else 1)
            elapsed += m["time"]
        legs.append(Path(points, miles, seconds))
    return join(legs)


def _get(method, url, **kwargs):
    """Call a public routing server, keeping to one request per second."""
    global _last_call
    with _throttle_lock:
        time.sleep(max(0, _last_call + 1.0 - time.monotonic()))
        _last_call = time.monotonic()
    try:
        return requests.request(
            method, url, headers={"User-Agent": settings.USER_AGENT}, timeout=45, **kwargs
        )
    except requests.RequestException as exc:
        raise PlannerError("The routing service is unreachable. Try again shortly.") from exc


def valhalla(points, load_lb, alternates=0):
    """One Valhalla truck request. Returns a list of Paths, best first."""
    locations = [{"lat": lat, "lon": lon} for lat, lon in points]
    for via in locations[1:-1]:
        # Snap detour points to highways so they don't lead down local streets.
        via.update(type="through", radius=30000, search_filter={"min_road_class": "primary"})
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {
            "truck": {"weight": round((load_lb + EMPTY_TRUCK_LB) / LB_PER_METRIC_TON, 1)}
        },
        "units": "miles",
        "alternates": alternates,
    }
    response = _get("POST", settings.VALHALLA_URL, json=body)
    if response.status_code != 200:
        try:
            detail = response.json().get("error", "")
        except ValueError:
            detail = ""
        raise PlannerError(f"No truck route found. {detail}".strip(), status=422)
    data = response.json()
    trips = [data["trip"]] + [a["trip"] for a in data.get("alternates", [])]
    return [parse_trip(t) for t in trips]


def route_through(points, load_lb):
    """Best truck route visiting `points` in order, split into legs if too long."""
    total = sum(haversine(a, b) for a, b in zip(points, points[1:]))
    if total <= MAX_REQUEST_MILES:
        return valhalla(points, load_lb)[0]
    return join([valhalla([a, b], load_lb)[0] for a, b in zip(points, points[1:])])


def guide_path(origin, destination):
    """A rough car route (OSRM) used only to choose split points on long trips."""
    coords = f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
    response = _get(
        "GET",
        f"{settings.OSRM_URL}/{coords}",
        params={"overview": "full", "geometries": "polyline6"},
    )
    if response.status_code != 200:
        raise PlannerError("No drivable route found between those places.", status=422)
    points = decode_polyline(response.json()["routes"][0]["geometry"])
    miles = [0.0]
    for a, b in zip(points, points[1:]):
        miles.append(miles[-1] + haversine(a, b))
    return Path(points, miles, [0.0] * len(points))


def split_points(guide):
    """Intermediate points so that no leg comes near the request limit."""
    legs = int(guide.length // 600) + 1
    return [point_at(guide, guide.length * i / legs) for i in range(1, legs)]


def is_distinct(candidate, others, min_gap_mi=5, min_share=0.15):
    """True if enough of the candidate runs away from every already chosen route."""
    samples = [point_at(candidate, candidate.length * i / 40) for i in range(1, 40)]
    for other in others:
        nearby = other.points[:: max(1, len(other.points) // 2000)]
        apart = sum(all(haversine(s, p) > min_gap_mi for p in nearby) for s in samples)
        if apart / len(samples) < min_share:
            return False
    return True


def get_routes(origin, destination, load_lb):
    straight = haversine(origin, destination)
    if straight <= MAX_REQUEST_MILES:
        found = valhalla([origin, destination], load_lb, alternates=ROUTE_COUNT - 1)
    else:
        vias = split_points(guide_path(origin, destination))
        found = [route_through([origin, *vias, destination], load_lb)]

    routes = found[:1]
    for path in found[1:]:
        if is_distinct(path, routes):
            routes.append(path)

    # The router rarely offers three, so force detours to either side of the best route.
    primary = routes[0]
    for share in (0.12, -0.12, 0.22, -0.22, 0.35, -0.35):
        if len(routes) >= ROUTE_COUNT:
            break
        stops = max(1, int(primary.length // 600))
        vias = [
            offset_point(
                origin,
                destination,
                point_at(primary, primary.length * i / (stops + 1)),
                share * straight,
            )
            for i in range(1, stops + 1)
        ]
        try:
            path = route_through([origin, *vias, destination], load_lb)
        except PlannerError:
            continue  # this detour point is unreachable (water, mountains); try the next
        if path.duration <= primary.duration * 1.6 and is_distinct(path, routes):
            routes.append(path)
    return routes[:ROUTE_COUNT]
