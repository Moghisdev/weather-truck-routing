# Weather-Aware Truck Routing

React + Django app that helps a truck driver pick the safest route. It weighs forecast weather at the time the truck reaches each point, the load weight and the travel time.

**Live app:** https://weather-truck-routing-hazel.vercel.app (hosted on Vercel)

## What it does

1. **Input:** origin and destination (with place search), departure time, load weight, and a checkpoint interval of 10, 25 or 50 miles.
2. **Routes:** asks [Valhalla](https://valhalla.github.io/valhalla/) (truck costing, with the load added to the truck's weight) for the best route plus alternates. If it can't offer 3 distinct ones, the app forces detours to either side of the main route and keeps those that differ by at least 15% of their length and take less than 1.6× the main route's time.
3. **Checkpoints:** placed every N miles along each route, plus the destination. Each checkpoint's ETA comes from Valhalla's per-maneuver times, so slow city streets and fast highways are timed correctly.
4. **Weather:** [Open-Meteo](https://open-meteo.com/) hourly forecast at each checkpoint **for the hour the truck gets there**. Wind uses the nearest hour; rain and snow use the hourly total for the hour containing the ETA (in/hr). All points go in a few batched calls, cached for 30 minutes.
5. **Risk:** each checkpoint gets the worst level among wind, rain and snow. Each checkpoint stands for the road halfway to its neighbours, so a route's miles are split exactly across the levels.
6. **Recommendation:** routes are ranked in this order: fewest No Travel miles, fewest Severe miles, fewest High miles, lowest mileage-weighted average risk, shortest time. The UI says which rule decided the winner.
7. **Map:** every route is coloured by risk along its length, the selected route shows its checkpoints with popups, and a 0–48 h heatmap of the corridor (risk for your load) has a slider and play button. A ▲ marker shows where the selected route puts the truck at the slider's hour.

## Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules: wind 45–54 mph with a load over 30,000 lb is No Travel; wind 35–44 mph with a load over 40,000 lb is Severe; wind ≥55 mph is No Travel for any load.

Decisions where the brief was ambiguous:
- At a shared boundary (for example rain of exactly 0.25) the higher level applies. Rain of exactly 1.00 and snow of exactly 3.0 are Severe, because only values above them are No Travel.
- Wind is sustained 10 m wind speed. Gusts are shown in popups but not scored, since the thresholds read as sustained wind.
- "No Travel" is a fifth level ranked above Severe, so a route with No Travel miles never beats one without them.
- If a forecast hour is missing, the request fails rather than counting that point as Low.

## Architecture

```
frontend/ (React + Vite + Leaflet)    backend/ (Django, no database)
  TripForm, PlaceInput  ──/api/geocode──▶ views.geocode → Photon
  App ─────────────────────/api/plan────▶ views.plan → forms.PlanForm (validation)
  TripMap (canvas layers)                  service.plan_trip
  RouteList, CheckpointTable                 ├ routing.py   Valhalla (+ OSRM guide for long trips)
  HeatmapControl                             ├ weather.py   Open-Meteo, batched + cached
                                             ├ risk.py      threshold & load rules (pure)
                                             └ recommend.py ranking (pure)
```

- **One request, one response:** `/api/plan` returns the routes, checkpoints and a 48-hour heatmap grid, so moving the slider never calls the server.
- **Fast map:** everything is drawn on canvas. Heatmap circles are created once per plan and the slider only changes their colours. Route lines are thinned to about 1,500 points.
- **Long trips:** the public Valhalla server limits each request to 1,500 km, so longer trips are routed in legs through points on a rough OSRM route and stitched together.
- All third-party services are free and need no API key.

## Run locally

Requires Python 3.11+ and Node 20+.

```bash
python -m venv .venv
.venv/Scripts/activate            # macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && python manage.py runserver      # API on :8000

# second terminal
cd frontend && npm install && npm run dev     # http://localhost:5173 (proxies /api)
```

Production-style: `cd frontend && npm run build`, then Django serves the built app at http://localhost:8000.

Tests: `cd backend && python manage.py test planner` (risk thresholds, load rules, ranking order, checkpoint placement, forecast hour selection, API validation).

## Deploy (Vercel, free)

`vercel.json` builds the React app as static files and runs Django as one Python serverless function (`api/index.py`) that handles every `/api/*` request. On vercel.com choose **Add New → Project**, import this repo and click **Deploy**; no settings or environment variables are needed. `DJANGO_SECRET_KEY` is optional because the app has no sessions or database.

## Limitations

- Public demo servers (Valhalla, OSRM, Photon) are rate-limited. A heavy-use deployment should self-host them or use a paid key; their URLs can be changed through environment variables (`VALHALLA_URL`, `OSRM_URL`, `PHOTON_URL`, `OPEN_METEO_URL`).
- The forecast only reaches about 14 days ahead, so later departures are rejected.
- Risk uses point forecasts on a grid of about 7 miles. Short local storms between grid points can be missed.
