"""Hourly forecasts from Open-Meteo, fetched in batches of locations.

Points are snapped to a 0.1 degree grid (~7 miles) before fetching. The forecast
model resolution is coarser than that anyway, and snapping lets nearby
checkpoints and heatmap cells share one lookup.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone

from django.conf import settings
from django.core.cache import cache

from .http import UpstreamError, get_json

HOURLY_VARS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall", "temperature_2m")
BATCH_SIZE = 50
SNAP = 10  # 1 / 0.1 degrees


def snap(point):
    lat, lon = point
    return round(lat * SNAP) / SNAP, round(lon * SNAP) / SNAP


@dataclass
class Conditions:
    wind_mph: float
    gust_mph: float
    rain_in: float
    snow_in: float
    temp_f: float

    def as_dict(self):
        return {
            "wind_mph": round(self.wind_mph, 1),
            "gust_mph": round(self.gust_mph, 1),
            "rain_in": round(self.rain_in, 3),
            "snow_in": round(self.snow_in, 2),
            "temp_f": round(self.temp_f),
        }


class Series:
    """Hourly forecast for one grid point. `start` is a unix time on the hour."""

    def __init__(self, start, wind, gust, rain, snow, temp):
        self.start = start
        self.wind = wind
        self.gust = gust
        self.rain = rain
        self.snow = snow
        self.temp = temp

    def __len__(self):
        return len(self.wind)

    def at(self, unix_time):
        """Conditions at a moment, linearly interpolated between forecast hours."""
        pos = (unix_time - self.start) / 3600
        pos = min(max(pos, 0), len(self) - 1)
        i = int(pos)
        j = min(i + 1, len(self) - 1)
        t = pos - i

        def lerp(values):
            return values[i] + (values[j] - values[i]) * t

        return Conditions(
            wind_mph=lerp(self.wind),
            gust_mph=lerp(self.gust),
            rain_in=lerp(self.rain),
            snow_in=lerp(self.snow),
            temp_f=lerp(self.temp),
        )

    def hour(self, index):
        index = min(max(index, 0), len(self) - 1)
        return Conditions(
            wind_mph=self.wind[index],
            gust_mph=self.gust[index],
            rain_in=self.rain[index],
            snow_in=self.snow[index],
            temp_f=self.temp[index],
        )


def _zeros_for_none(values):
    return [v if v is not None else 0.0 for v in values]


def _parse(block):
    hourly = block["hourly"]
    rain = [r + s for r, s in zip(_zeros_for_none(hourly["rain"]), _zeros_for_none(hourly["showers"]))]
    return Series(
        start=hourly["time"][0],
        wind=_zeros_for_none(hourly["wind_speed_10m"]),
        gust=_zeros_for_none(hourly["wind_gusts_10m"]),
        rain=rain,
        snow=_zeros_for_none(hourly["snowfall"]),
        temp=_zeros_for_none(hourly["temperature_2m"]),
    )


def _fetch_batch(points, start_hour, end_hour):
    data = get_json(
        settings.OPEN_METEO_URL,
        params={
            "latitude": ",".join(f"{lat:.1f}" for lat, _ in points),
            "longitude": ",".join(f"{lon:.1f}" for _, lon in points),
            "hourly": ",".join(HOURLY_VARS),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "temperature_unit": "fahrenheit",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_hour": start_hour,
            "end_hour": end_hour,
        },
    )
    blocks = data if isinstance(data, list) else [data]
    if len(blocks) != len(points):
        raise UpstreamError("Open-Meteo returned a different number of locations than requested")
    return [_parse(b) for b in blocks]


def _iso_hour(unix_time):
    return datetime.fromtimestamp(unix_time, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M")


def get_series(points, start_unix, end_unix):
    """Fetch hourly series for each point between two unix times.

    Returns {snapped_point: Series}. Duplicate and nearby points are fetched once.
    """
    start_unix = int(start_unix // 3600 * 3600)
    end_unix = int(-(-end_unix // 3600) * 3600)
    start_hour, end_hour = _iso_hour(start_unix), _iso_hour(end_unix)

    unique = list(dict.fromkeys(snap(p) for p in points))
    result, missing = {}, []
    for p in unique:
        hit = cache.get(f"wx:{p[0]}:{p[1]}:{start_unix}:{end_unix}")
        if hit is not None:
            result[p] = hit
        else:
            missing.append(p)

    batches = [missing[i:i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        fetched = list(pool.map(lambda b: _fetch_batch(b, start_hour, end_hour), batches))

    for batch, series_list in zip(batches, fetched):
        for p, series in zip(batch, series_list):
            result[p] = series
            cache.set(f"wx:{p[0]}:{p[1]}:{start_unix}:{end_unix}", series, 60 * 30)
    return result
