"""Route options from OSRM.

The public OSRM server often returns only 1-2 alternatives. When that happens
we ask for extra routes forced through a via point pushed off to either side of
the fastest route, and keep the ones that are actually different roads.
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.core.cache import cache

from ..geo import METERS_PER_MILE, Polyline, destination, haversine_mi
from .http import UpstreamError, get_json

log = logging.getLogger(__name__)

WANTED_ROUTES = 3
# OSRM's car profile assumes car speeds. A loaded truck is governed lower.
TRUCK_MAX_MPH = 65
# Two routes sharing more than this share of their road cells count as the same route.
MAX_OVERLAP = 0.8
# Detour routes much longer than the fastest one are not useful options.
MAX_DETOUR_RATIO = 1.45
# The via-point routes are optional extras, so don't let a slow one hold up the plan.
VIA_TIMEOUT_S = 8


class Route:
    def __init__(self, coords, segment_hours, source):
        self.coords = coords
        self.line = Polyline(coords, segment_hours)
        self.source = source
        self._cells = None

    @property
    def cells(self):
        # ~5 km grid cells the route passes through; cheap way to compare roads.
        if self._cells is None:
            self._cells = {(round(lat * 20), round(lon * 20)) for lat, lon in self.coords}
        return self._cells

    def overlap(self, other):
        smaller = min(len(self.cells), len(other.cells)) or 1
        return len(self.cells & other.cells) / smaller


def _truck_hours(distances_m, durations_s):
    hours = []
    for dist_m, dur_s in zip(distances_m, durations_s):
        miles = dist_m / METERS_PER_MILE
        hours.append(max(dur_s / 3600, miles / TRUCK_MAX_MPH))
    return hours


def _parse_route(raw, source):
    coords = [(lat, lon) for lon, lat in raw["geometry"]["coordinates"]]
    distances, durations = [], []
    for leg in raw["legs"]:
        annotation = leg.get("annotation") or {}
        distances.extend(annotation.get("distance", []))
        durations.extend(annotation.get("duration", []))

    if len(durations) == len(coords) - 1:
        hours = _truck_hours(distances, durations)
    else:
        # Fall back to spreading the total evenly by distance.
        line = Polyline(coords)
        total_h = max(raw["duration"] / 3600, line.length_mi / TRUCK_MAX_MPH)
        seg = [line.miles[i + 1] - line.miles[i] for i in range(len(coords) - 1)]
        hours = [total_h * s / line.length_mi if line.length_mi else 0 for s in seg]
    return Route(coords, hours, source)


def _fetch(points, alternatives, timeout=None):
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
    params = {
        "overview": "full",
        "geometries": "geojson",
        "annotations": "distance,duration",
        "steps": "false",
    }
    if alternatives:
        params["alternatives"] = WANTED_ROUTES
    cache_key = f"osrm:{path}:{alternatives}"
    data = cache.get(cache_key)
    if data is None:
        data = get_json(f"{settings.OSRM_URL}/route/v1/driving/{path}", params=params, timeout=timeout)
        if data.get("code") != "Ok":
            raise UpstreamError(data.get("message") or f"OSRM error {data.get('code')}")
        cache.set(cache_key, data, 60 * 60 * 6)
    return data["routes"]


def _via_candidates(fastest, origin, dest):
    """Via points to the left and right of the fastest route's midpoint."""
    straight = haversine_mi(origin, dest)
    mid, _, seg = fastest.line.at_mile(fastest.line.length_mi / 2)
    heading = fastest.line.heading_at(seg)
    vias = []
    for share in (0.12, 0.22):
        offset = max(15, min(straight * share, 150))
        vias.append(destination(mid, heading - 90, offset))
        vias.append(destination(mid, heading + 90, offset))
    return vias


def _is_new(route, kept, fastest):
    if route.line.length_mi > fastest.line.length_mi * MAX_DETOUR_RATIO:
        return False
    return all(route.overlap(k) < MAX_OVERLAP for k in kept)


def get_routes(origin, dest):
    """Return up to three distinct Route objects, fastest first."""
    if haversine_mi(origin, dest) < 1:
        raise UpstreamError("Origin and destination are too close together")

    raw = _fetch([origin, dest], alternatives=True)
    routes = [_parse_route(r, "osrm") for r in raw]
    routes.sort(key=lambda r: r.line.duration_h)
    fastest = routes[0]

    kept = [fastest]
    for r in routes[1:]:
        if _is_new(r, kept, fastest):
            kept.append(r)

    if len(kept) < WANTED_ROUTES:
        vias = _via_candidates(fastest, origin, dest)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda v: _safe_fetch([origin, v, dest]), vias))
        for raw_via in results:
            if not raw_via or len(kept) >= WANTED_ROUTES:
                continue
            candidate = _parse_route(raw_via[0], "via")
            if _is_new(candidate, kept, fastest):
                kept.append(candidate)

    kept.sort(key=lambda r: r.line.duration_h)
    return kept


def _safe_fetch(points):
    try:
        return _fetch(points, alternatives=False, timeout=VIA_TIMEOUT_S)
    except UpstreamError as exc:
        log.info("Via route skipped: %s", exc)
        return None
