"""Weather risk rules from the assessment brief.

Levels are ordered so they can be compared and averaged:
LOW=0, MODERATE=1, HIGH=2, SEVERE=3, NO_TRAVEL=4.

Where the brief's ranges touch (e.g. rain 0.10-0.25 and 0.25-0.50) the lower
bound is inclusive, so 0.25 in/hr counts as High. Wind is given in whole mph
("25-34"), so each band is treated as [lower, next lower).
"""
from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self):
        return self.name.replace("_", " ").title()


# Lower bounds for Moderate, High, Severe. Anything above the last value is No Travel.
WIND_BANDS = (25, 35, 45)
WIND_NO_TRAVEL = 55  # >= 55 mph
RAIN_BANDS = (0.10, 0.25, 0.50)
RAIN_NO_TRAVEL = 1.00  # > 1.00 in/hr
SNOW_BANDS = (0.5, 1.0, 2.0)
SNOW_NO_TRAVEL = 3.0  # > 3.0 in/hr

HEAVY_LOAD_LB = 30_000
VERY_HEAVY_LOAD_LB = 40_000


def _band(value, bands):
    level = Risk.LOW
    for i, lower in enumerate(bands, start=1):
        if value >= lower:
            level = Risk(i)
    return level


def wind_risk(mph, load_lb=0):
    if mph >= WIND_NO_TRAVEL:
        return Risk.NO_TRAVEL
    level = _band(mph, WIND_BANDS)
    # Load rules only escalate the High and Severe wind bands.
    if level == Risk.SEVERE and load_lb > HEAVY_LOAD_LB:
        return Risk.NO_TRAVEL
    if level == Risk.HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        return Risk.SEVERE
    return level


def rain_risk(in_per_hr):
    if in_per_hr > RAIN_NO_TRAVEL:
        return Risk.NO_TRAVEL
    return _band(in_per_hr, RAIN_BANDS)


def snow_risk(in_per_hr):
    if in_per_hr > SNOW_NO_TRAVEL:
        return Risk.NO_TRAVEL
    return _band(in_per_hr, SNOW_BANDS)


@dataclass(frozen=True)
class Assessment:
    level: Risk
    wind: Risk
    rain: Risk
    snow: Risk

    @property
    def drivers(self):
        """Which conditions set the overall level (empty when Low)."""
        if self.level == Risk.LOW:
            return []
        return [name for name in ("wind", "rain", "snow") if getattr(self, name) == self.level]


def assess(wind_mph, rain_in, snow_in, load_lb):
    wind = wind_risk(wind_mph, load_lb)
    rain = rain_risk(rain_in)
    snow = snow_risk(snow_in)
    return Assessment(level=max(wind, rain, snow), wind=wind, rain=rain, snow=snow)


def _scale(value, stops):
    """Map a reading onto 0-4 by linear interpolation between band edges."""
    if value <= stops[0]:
        return 0.0
    for i in range(1, len(stops)):
        if value <= stops[i]:
            return i - 1 + (value - stops[i - 1]) / (stops[i] - stops[i - 1])
    return 4.0


def risk_score(wind_mph, rain_in, snow_in, load_lb):
    """Continuous 0-4 score for the heatmap. Its integer part never exceeds the
    discrete level from `assess`, so colours line up with checkpoint labels."""
    level = assess(wind_mph, rain_in, snow_in, load_lb).level
    score = max(
        _scale(wind_mph, (0, *WIND_BANDS, WIND_NO_TRAVEL)),
        _scale(rain_in, (0, *RAIN_BANDS, RAIN_NO_TRAVEL)),
        _scale(snow_in, (0, *SNOW_BANDS, SNOW_NO_TRAVEL)),
    )
    # Keep the score inside the band the rules (including load rules) put it in.
    return min(max(score, float(level)), float(level) + 0.99, 4.0)
