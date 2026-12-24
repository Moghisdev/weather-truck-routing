import json
import time
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from planner import weather
from planner.errors import PlannerError
from planner.geo import decode_polyline
from planner.recommend import rank
from planner.risk import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE, assess, rain_level, snow_level, wind_level
from planner.routing import Path
from planner.service import checkpoint_miles, segment_bounds


class RiskRuleTests(SimpleTestCase):
    def test_wind_thresholds_for_light_load(self):
        cases = [(24.9, LOW), (25, MODERATE), (34.9, MODERATE), (35, HIGH), (45, SEVERE), (55, NO_TRAVEL)]
        for mph, expected in cases:
            self.assertEqual(wind_level(mph, 0), expected, mph)

    def test_load_rules(self):
        self.assertEqual(wind_level(45, 30_000), SEVERE)
        self.assertEqual(wind_level(45, 30_001), NO_TRAVEL)
        self.assertEqual(wind_level(35, 40_000), HIGH)
        self.assertEqual(wind_level(35, 40_001), SEVERE)
        self.assertEqual(wind_level(55, 0), NO_TRAVEL)

    def test_rain_thresholds(self):
        cases = [(0.09, LOW), (0.10, MODERATE), (0.25, HIGH), (0.50, SEVERE), (1.00, SEVERE), (1.01, NO_TRAVEL)]
        for value, expected in cases:
            self.assertEqual(rain_level(value), expected, value)

    def test_snow_thresholds(self):
        cases = [(0.49, LOW), (0.5, MODERATE), (1.0, HIGH), (2.0, SEVERE), (3.0, SEVERE), (3.01, NO_TRAVEL)]
        for value, expected in cases:
            self.assertEqual(snow_level(value), expected, value)

    def test_worst_hazard_wins(self):
        result = assess(wind_mph=30, rain_in=0.6, snow_in=0, load_lb=0)
        self.assertEqual((result.level, result.causes), (SEVERE, ("rain",)))


def summary(no_travel=0, severe=0, high=0, average=0.0, duration=100):
    return {
        "miles_by_level": [0, 0, high, severe, no_travel],
        "average_risk": average,
        "duration_s": duration,
    }


class RecommendationTests(SimpleTestCase):
    def test_priority_order(self):
        routes = [
            summary(no_travel=5),
            summary(severe=10),
            summary(high=50),
            summary(average=0.9),
            summary(average=0.2, duration=900),
            summary(average=0.2, duration=800),
        ]
        self.assertEqual(rank(routes), [5, 4, 3, 2, 1, 0])


class CheckpointTests(SimpleTestCase):
    def test_includes_both_ends(self):
        self.assertEqual(checkpoint_miles(60, 25), [0, 25, 50, 60])
        self.assertEqual(checkpoint_miles(50.4, 25), [0, 25, 50.4])

    def test_segments_cover_the_route_exactly(self):
        bounds = segment_bounds([0, 25, 50, 60])
        self.assertEqual(sum(b - a for a, b in bounds), 60)


class ForecastTests(SimpleTestCase):
    def test_wind_uses_nearest_hour_and_precip_the_containing_hour(self):
        hours = {0: (10, 15, 0.0, 0.0), 3600: (20, 25, 0.3, 0.0)}
        forecast = weather.Forecast({(1.0, 2.0): hours})
        early = forecast.at((1.0, 2.0), 600)
        self.assertEqual((early["wind_mph"], early["rain_in"]), (10, 0.3))

    def test_missing_hour_is_an_error_not_low_risk(self):
        with self.assertRaises(PlannerError):
            weather.Forecast({(1.0, 2.0): {}}).at((1.0, 2.0), 0)


class PolylineTests(SimpleTestCase):
    def test_decodes_reference_string(self):
        points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
        self.assertEqual(points, [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])


class CalmForecast:
    def at(self, point, ts):
        return {"wind_mph": 5, "gust_mph": 8, "rain_in": 0, "snow_in": 0}


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def post(self, **changes):
        body = {
            "origin_lat": 41.0, "origin_lon": -90.0, "dest_lat": 41.0, "dest_lon": -89.0,
            "departure": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600)),
            "load_lb": 20000, "interval": 25, **changes,
        }
        return self.client.post("/api/plan", json.dumps(body), content_type="application/json")

    def test_returns_ranked_routes_and_heatmap(self):
        path = Path([(41.0, -90.0), (41.0, -89.0)], [0.0, 52.0], [0.0, 3600.0])
        with patch("planner.routing.get_routes", return_value=[path]), \
             patch("planner.weather.fetch", return_value=CalmForecast()):
            response = self.post()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["recommended"], 0)
        self.assertEqual([c["mile"] for c in data["routes"][0]["checkpoints"]], [0, 25, 50, 52])
        self.assertEqual(len(data["heatmap"]["hours"]), 49)

    def test_rejects_bad_input(self):
        self.assertEqual(self.post(interval=7).status_code, 400)
        self.assertEqual(self.post(departure="2000-01-01T00:00:00Z").status_code, 400)
        self.assertEqual(self.client.post("/api/plan", "[1]", content_type="application/json").status_code, 400)
