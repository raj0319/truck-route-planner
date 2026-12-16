# Truck Weather Router

A React + Django app that helps a truck driver choose between route options using the forecast weather at the time the truck will actually reach each part of the route, together with load weight and travel time.

**Live demo:** https://truck-weather-router-z3xu.onrender.com (free Render instance: the first load after it has been idle can take up to a minute) · **Walkthrough video:** https://truck-route-walkthrough.onrender.com

## What it does

1. Enter an origin, destination, departure time and load weight.
2. The backend gets up to 3 distinct routes, splits each one into checkpoints every 10, 25 or 50 miles, works out the truck's ETA at each checkpoint, and looks up the forecast for that place at that hour.
3. Each checkpoint is classified with the risk rules below. Routes are ranked, and the best one is recommended with a one-line reason.
4. The map shows all routes. The selected route is coloured by checkpoint risk, each checkpoint has a popup with its conditions, and a heatmap of the trip corridor has a 0–48 h slider. A truck marker shows where you'd be at the slider time.

## Stack

| Part | Choice | Why |
| --- | --- | --- |
| Frontend | React 19, TypeScript, Vite, Leaflet (react-leaflet) | Leaflet is light and fast enough for a few thousand vertices |
| Backend | Django 5 + DRF | Request validation and a thin JSON API |
| Routing | [OSRM](https://project-osrm.org/) public server | Free, no key, returns per-segment durations |
| Weather | [Open-Meteo](https://open-meteo.com/) hourly forecast | Free, no key, many locations per request, mph / inch units |
| Geocoding | [Photon](https://photon.komoot.io/) | Free autocomplete built on OpenStreetMap. Falls back to Open-Meteo geocoding (city names only) when Photon can't be reached |
| Basemap | Esri World Light Gray | Neutral background, so the heatmap colours stand out |

No database is needed. Responses from third-party APIs are cached in memory.

## How it works

### Routes
OSRM is asked for alternatives, but the public server often returns only 1–2. When that happens the backend pushes a via point out to the left and right of the fastest route's midpoint and routes through it. A candidate is kept only if it's under 1.45× the fastest route's length and shares less than 80% of its road cells with routes already kept (`routing/services/osrm.py`).

OSRM's profile is for cars, so each segment's time is recalculated as `max(car time, distance / 65 mph)`. That's a simple stand-in for a governed truck.

### Checkpoints and ETAs
Checkpoints sit at mile 0, then every N miles, then at the destination (a last gap shorter than N/4 is merged into the destination). OSRM gives a duration for every segment of the route geometry, so the ETA at any mile is interpolated from the actual road speeds, not a flat average.

Each checkpoint covers the road from halfway back to the previous checkpoint to halfway on to the next, so the per-level mile totals always add up to the route length.

### Weather
Open-Meteo hourly `wind_speed_10m`, `rain + showers`, `snowfall` (and gusts and temperature for display). Values are linearly interpolated between forecast hours at the exact ETA. Points are snapped to a 0.1° grid before fetching, which is finer than the forecast models anyway and lets nearby checkpoints share one lookup.

### Risk rules (`routing/risk.py`)

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind (mph) | < 25 | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

Load rules: 45–54 mph with more than 30,000 lb becomes **No Travel**. 35–44 mph with more than 40,000 lb becomes **Severe**. 55+ mph is No Travel for any load.

A checkpoint's level is the worst of the three conditions. The popup and table show which condition caused it.

Choices where the brief left room:
- Where ranges touch (0.25 in/hr is in both Moderate and High) the lower bound wins, so 0.25 is **High**. Wind bands are read as whole-mph ranges, so 34.6 mph is still Moderate.
- Rain is Open-Meteo `rain + showers`. `rain` alone misses convective showers.
- Classification uses sustained wind as the brief says. Gusts are shown but not scored.

### Recommendation
Routes are sorted on this key, lowest first:

1. No Travel miles (added on top of the brief's list: a route you shouldn't drive at all should never win just because it has no "Severe" miles)
2. Severe miles
3. High miles
4. Average risk (distance-weighted, Low = 0 … No Travel = 4)
5. Travel time

The reason shown in the UI is the first criterion where the winner beats the runner-up, e.g. *"Fewest Severe miles (0 vs 50 mi on the next best route)"*.

### Heatmap
The backend builds a band of grid cells about 40 miles either side of every route. The cell size steps from 0.25° up to 0.5° or 1° on long trips, keeping the count around 250 so one plan stays well inside Open-Meteo's free-tier rate limit. All 49 hours (0–48 h after departure) come back in one response, as small integers.

The frontend draws the cells on a single canvas with a CSS blur, so moving the slider only repaints that canvas. React doesn't re-render the routes or markers on a slider change (`RouteLayers` is memoised). There are three layers: risk score, wind and precipitation. For the heatmap, risk is a continuous 0–4 score that always stays inside the band the rules give, so the colours line up with the checkpoint labels.

## Running locally

Requires Python 3.12+ and Node 20+.

```bash
# API
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
python manage.py runserver    # http://127.0.0.1:8000

# Web (second terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173, proxies /api to :8000
```

Or build the frontend once (`npm run build`) and Django will serve it at http://127.0.0.1:8000.

### Tests

```bash
cd backend
python manage.py test routing
```

The tests cover every threshold edge, the load rules, checkpoint spacing and coverage, ranking order, ETA interpolation, and the API with routing and weather mocked.

## Deploying

The `Dockerfile` builds the React app and serves it from Django with WhiteNoise and gunicorn, so the app deploys as one service. On Render: **New → Blueprint**, pick this repo, and `render.yaml` sets it up. Any Docker host works. Set:

| Variable | Example |
| --- | --- |
| `DJANGO_SECRET_KEY` | a long random string |
| `DJANGO_ALLOWED_HOSTS` | `your-app.onrender.com` |
| `DJANGO_DEBUG` | `false` (default in the Docker image) |

Optional: `OSRM_URL`, `OPEN_METEO_URL`, `PHOTON_URL` point at self-hosted or paid instances.

## API

| Method | Path | Body / query |
| --- | --- | --- |
| GET | `/api/geocode?q=denver` | Place suggestions |
| POST | `/api/plan` | `{origin:{lat,lon}, destination:{lat,lon}, departure, load_lb, interval_mi}` returns routes, checkpoints, ranking, reason and the heatmap corridor |
| POST | `/api/heatmap` | `{points:[[lat,lon]...], start, load_lb}` returns 0–48 h values per cell |

## Limitations and next steps

- The public OSRM server is a demo service. It has no truck restrictions (bridge heights, weight limits, hazmat) and can be slow. A self-hosted OSRM/Valhalla with a truck profile would fix both.
- The free Open-Meteo tier has per-minute limits. Production would need a paid key and a shared cache (Redis) in place of per-process memory.
- Driver hours-of-service breaks aren't modelled, so long trips arrive earlier than they really would.
- Times are shown in the browser's timezone.
