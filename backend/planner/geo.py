"""Small geometry helpers. Points are (lat, lon); distances are miles."""
from bisect import bisect_left
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MI = 3958.8


def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(sqrt(h))


def decode_polyline(encoded, precision=6):
    factor = 10**precision
    points, index, lat, lon = [], 0, 0, 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


def interpolate(xs, ys, x):
    """Linear interpolation of ys over ascending xs, clamped to the ends."""
    i = bisect_left(xs, x)
    if i <= 0:
        return ys[0]
    if i >= len(xs):
        return ys[-1]
    t = (x - xs[i - 1]) / ((xs[i] - xs[i - 1]) or 1)
    return ys[i - 1] + (ys[i] - ys[i - 1]) * t


def point_at(path, mile):
    lats = [p[0] for p in path.points]
    lons = [p[1] for p in path.points]
    return interpolate(path.miles, lats, mile), interpolate(path.miles, lons, mile)


def offset_point(start, end, at, miles):
    """A point `miles` to the side of `at`, perpendicular to the start->end line."""
    scale = cos(radians(at[0]))
    dx, dy = (end[1] - start[1]) * scale, end[0] - start[0]
    length = sqrt(dx * dx + dy * dy) or 1
    degrees = miles / 69.0
    return at[0] + (dx / length) * degrees, at[1] - (dy / length) * degrees / scale
