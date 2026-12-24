import json
import logging

import requests
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .errors import PlannerError
from .forms import PlanForm
from .service import plan_trip

logger = logging.getLogger(__name__)


def _label(props):
    street = " ".join(filter(None, [props.get("housenumber"), props.get("street")]))
    parts = [props.get("name"), street, props.get("city"), props.get("state"), props.get("country")]
    return ", ".join(dict.fromkeys(p for p in parts if p))


@require_GET
def geocode(request):
    query = request.GET.get("q", "").strip()[:200]
    if len(query) < 3:
        return JsonResponse({"results": []})
    key = "geo:" + query.lower().replace(" ", "+")
    results = cache.get(key)
    if results is None:
        try:
            response = requests.get(
                settings.PHOTON_URL,
                params={"q": query, "limit": 5, "lang": "en"},
                headers={"User-Agent": settings.USER_AGENT},
                timeout=10,
            )
            response.raise_for_status()
            features = response.json()["features"]
        except (requests.RequestException, ValueError, KeyError):
            return JsonResponse({"error": "Place search is unavailable."}, status=502)
        results = [
            {
                "label": _label(f["properties"]),
                "lat": f["geometry"]["coordinates"][1],
                "lon": f["geometry"]["coordinates"][0],
            }
            for f in features
        ]
        cache.set(key, results, 24 * 3600)
    return JsonResponse({"results": results})


@require_POST
def plan(request):
    try:
        payload = json.loads(request.body)
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        return JsonResponse({"error": "Request body must be a JSON object."}, status=400)

    form = PlanForm(payload)
    if not form.is_valid():
        message = " ".join(f"{field}: {errors[0]}" for field, errors in form.errors.items())
        return JsonResponse({"error": message}, status=400)

    d = form.cleaned_data
    try:
        result = plan_trip(
            (d["origin_lat"], d["origin_lon"]),
            (d["dest_lat"], d["dest_lon"]),
            d["departure"],
            d["load_lb"],
            d["interval"],
        )
    except PlannerError as exc:
        return JsonResponse({"error": str(exc)}, status=exc.status)
    except Exception:
        logger.exception("Trip planning failed")
        return JsonResponse({"error": "Unexpected server error."}, status=500)
    return JsonResponse(result)
