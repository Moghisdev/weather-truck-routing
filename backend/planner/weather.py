"""Hourly forecasts from Open-Meteo, batched and cached."""
from datetime import datetime, timezone

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import PlannerError

HOUR = 3600
BATCH = 100
CACHE_SECONDS = 30 * 60
FIELDS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"


def cell(point):
    """Round to about 7 miles so nearby checkpoints share one forecast."""
    return round(point[0], 1), round(point[1], 1)


def _stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:00")


def _request(cells, start, end):
    params = {
        "latitude": ",".join(str(c[0]) for c in cells),
        "longitude": ",".join(str(c[1]) for c in cells),
        "hourly": FIELDS,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "start_hour": _stamp(start),
        "end_hour": _stamp(end),
    }
    try:
        response = requests.get(settings.OPEN_METEO_URL, params=params, timeout=30)
    except requests.RequestException as exc:
        raise PlannerError("The weather service is unreachable. Try again shortly.") from exc
    if response.status_code == 429:
        raise PlannerError(
            "Weather rate limit reached. Wait a minute or use a wider sampling interval.", 429
        )
    if response.status_code != 200:
        raise PlannerError("The weather service rejected the request.")
    data = response.json()
    return data if isinstance(data, list) else [data]


class Forecast:
    def __init__(self, series):
        self._series = series  # cell -> {hour timestamp: values}

    def at(self, point, ts):
        """Conditions at `ts`: nearest hour for wind, the hour containing `ts` for precipitation.

        Open-Meteo precipitation stamped T is the total for the hour ending at T.
        """
        hours = self._series[cell(point)]
        wind = hours.get(int((ts + HOUR / 2) // HOUR) * HOUR)
        precip = hours.get((int(ts // HOUR) + 1) * HOUR)
        if wind is None or precip is None:
            raise PlannerError("Forecast data is missing for part of this trip.")
        return {
            "wind_mph": wind[0],
            "gust_mph": wind[1],
            "rain_in": precip[2],
            "snow_in": precip[3],
        }


def fetch(points, start_ts, end_ts):
    """Forecast covering every point between the two timestamps."""
    start = int(start_ts // HOUR) * HOUR
    end = (int(end_ts // HOUR) + 2) * HOUR
    series, missing = {}, []
    for c in dict.fromkeys(cell(p) for p in points):
        cached = cache.get(f"wx:{c[0]}_{c[1]}:{start}:{end}")
        if cached is None:
            missing.append(c)
        else:
            series[c] = cached

    for i in range(0, len(missing), BATCH):
        cells = missing[i : i + BATCH]
        for c, result in zip(cells, _request(cells, start, end)):
            h = result["hourly"]
            hours = {}
            for ts, wind, gust, rain, showers, snow in zip(
                h["time"], *(h[name] for name in FIELDS.split(","))
            ):
                # Skip hours with gaps: missing data must never read as calm weather.
                if None not in (wind, rain, showers, snow):
                    hours[ts] = (wind, gust, round(rain + showers, 3), snow)
            series[c] = hours
            cache.set(f"wx:{c[0]}_{c[1]}:{start}:{end}", hours, CACHE_SECONDS)
    return Forecast(series)
