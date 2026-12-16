from django.conf import settings
from django.core.cache import cache

import logging

from .http import UpstreamError, get_json

log = logging.getLogger(__name__)

# Bias results toward North America; the app is built around US trucking units.
LOCATION_BIAS = {"lat": 39.5, "lon": -98.35}


def _label(props):
    parts = [props.get("name")]
    for key in ("city", "state", "country"):
        value = props.get(key)
        if value and value not in parts:
            parts.append(value)
    return ", ".join(p for p in parts if p)


def search(query, limit=6):
    query = query.strip()
    if len(query) < 2:
        return []
    cache_key = f"geocode:{query.lower()}:{limit}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        results = _photon(query, limit)
    except UpstreamError as exc:
        log.warning("Photon failed, using fallback geocoder: %s", exc)
        results = _open_meteo(query, limit)

    cache.set(cache_key, results, 60 * 60 * 24)
    return results


def _photon(query, limit):
    data = get_json(
        settings.PHOTON_URL,
        params={"q": query, "limit": limit, "lang": "en", **LOCATION_BIAS},
        timeout=10,
    )
    results = []
    seen = set()
    for feature in data.get("features", []):
        lon, lat = feature["geometry"]["coordinates"]
        label = _label(feature.get("properties", {}))
        if not label or label in seen:
            continue
        seen.add(label)
        results.append({"label": label, "lat": lat, "lon": lon})
    return results


def _open_meteo(query, limit):
    """Town and city names only, but it is free, keyless and reachable everywhere."""
    # It matches place names, so "Denver, CO" has to become "Denver".
    name = query.split(",")[0].strip()
    data = get_json(
        settings.GEOCODE_FALLBACK_URL,
        params={"name": name, "count": limit, "language": "en"},
        timeout=10,
    )
    results = []
    seen = set()
    for place in data.get("results", []):
        parts = [place.get("name"), place.get("admin1"), place.get("country")]
        label = ", ".join(dict.fromkeys(p for p in parts if p))
        if not label or label in seen:
            continue
        seen.add(label)
        results.append({"label": label, "lat": place["latitude"], "lon": place["longitude"]})
    return results
