from django.conf import settings
from django.core.cache import cache

from .http import get_json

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

    cache.set(cache_key, results, 60 * 60 * 24)
    return results
