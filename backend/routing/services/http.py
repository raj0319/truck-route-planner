import requests
from django.conf import settings


class UpstreamError(Exception):
    """A third-party API (routing, weather, geocoding) failed or returned junk."""


class RateLimited(UpstreamError):
    """The free tier of a third-party API asked us to slow down."""


_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT


def get_json(url, params=None, timeout=None):
    try:
        resp = _session.get(url, params=params, timeout=timeout or settings.HTTP_TIMEOUT)
    except requests.RequestException as exc:
        raise UpstreamError(f"Request to {url} failed: {exc}") from exc
    if resp.status_code == 429:
        raise RateLimited(f"{url} rate limited the request")
    if resp.status_code >= 400:
        raise UpstreamError(f"{url} returned HTTP {resp.status_code}: {resp.text[:200]}")
    try:
        return resp.json()
    except ValueError as exc:
        raise UpstreamError(f"{url} returned invalid JSON") from exc
