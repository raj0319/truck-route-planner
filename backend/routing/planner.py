"""Turns raw routes + forecasts into checkpoints, route summaries and a pick."""
from dataclasses import dataclass, field

from .geo import destination
from .risk import Risk, assess, risk_score
from .services import osrm, weather

FORECAST_HOURS = 48
# Corridor used for the heatmap: cells either side of each route.
CORRIDOR_OFFSETS_MI = (-40, -20, 0, 20, 40)
# Heatmap cell sizes in degrees, finest first. Long trips step up to coarser cells
# to stay well inside Open-Meteo's free-tier limit (~600 locations a minute).
CORRIDOR_CELL_SIZES = (0.25, 0.5, 1.0)
CORRIDOR_TARGET_POINTS = 250
MAX_CORRIDOR_POINTS = 400


@dataclass
class Checkpoint:
    mile: float
    lat: float
    lon: float
    eta: float  # unix seconds
    covers_mi: float
    conditions: weather.Conditions
    level: Risk
    drivers: list

    def as_dict(self):
        return {
            "mile": round(self.mile, 1),
            "lat": round(self.lat, 5),
            "lon": round(self.lon, 5),
            "eta": int(self.eta),
            "covers_mi": round(self.covers_mi, 2),
            "risk": int(self.level),
            "risk_label": self.level.label,
            "drivers": self.drivers,
            **self.conditions.as_dict(),
        }


@dataclass
class RouteResult:
    route: osrm.Route
    checkpoints: list
    miles_by_level: dict = field(default_factory=dict)
    avg_risk: float = 0.0

    @property
    def distance_mi(self):
        return self.route.line.length_mi

    @property
    def duration_h(self):
        return self.route.line.duration_h

    @property
    def worst(self):
        return max((c.level for c in self.checkpoints), default=Risk.LOW)

    def miles(self, level):
        return self.miles_by_level.get(level, 0.0)

    def rank_key(self):
        """Lower is better. No Travel miles first, then the brief's order:
        Severe miles, High miles, average risk, travel time."""
        return (
            round(self.miles(Risk.NO_TRAVEL), 1),
            round(self.miles(Risk.SEVERE), 1),
            round(self.miles(Risk.HIGH), 1),
            round(self.avg_risk, 2),
            round(self.duration_h, 2),
        )


def checkpoint_miles(length_mi, interval_mi):
    """Mile markers: the origin, every `interval_mi`, and the destination."""
    marks = [0.0]
    m = interval_mi
    while m < length_mi - interval_mi * 0.25:
        marks.append(float(m))
        m += interval_mi
    marks.append(length_mi)
    return marks


def coverage(marks):
    """Miles of road each checkpoint stands for: halfway to its neighbours."""
    out = []
    for i, m in enumerate(marks):
        start = m if i == 0 else (marks[i - 1] + m) / 2
        end = m if i == len(marks) - 1 else (m + marks[i + 1]) / 2
        out.append(end - start)
    return out


def summarize(result):
    totals = {level: 0.0 for level in Risk}
    for cp in result.checkpoints:
        totals[cp.level] += cp.covers_mi
    result.miles_by_level = totals
    covered = sum(totals.values()) or 1
    result.avg_risk = sum(int(level) * miles for level, miles in totals.items()) / covered
    return result


REASONS = (
    "Fewest No Travel miles ({b:g} vs {r:g} mi on the next best route).",
    "Fewest Severe miles ({b:g} vs {r:g} mi on the next best route).",
    "Same Severe miles, fewest High miles ({b:g} vs {r:g} mi).",
    "Same Severe and High miles, lowest average risk ({b:.2f} vs {r:.2f}).",
    "Same weather risk, shortest travel time ({b:.1f} h vs {r:.1f} h).",
)


def recommend(results):
    """Sort results best-first and explain why the winner won."""
    ordered = sorted(results, key=lambda r: r.rank_key())
    if len(ordered) < 2:
        return ordered, "Only one route was found."

    best, runner_up = ordered[0].rank_key(), ordered[1].rank_key()
    for index, template in enumerate(REASONS):
        if best[index] < runner_up[index]:
            return ordered, template.format(b=best[index], r=runner_up[index])
    return ordered, "Routes are identical on risk and time."


def build_checkpoints(route, departure, interval_mi, load_lb, forecasts):
    line = route.line
    marks = checkpoint_miles(line.length_mi, interval_mi)
    spans = coverage(marks)
    checkpoints = []
    for mile, span in zip(marks, spans):
        point, hours, _ = line.at_mile(mile)
        eta = departure + hours * 3600
        series = forecasts[weather.snap(point)]
        cond = series.at(eta)
        result = assess(cond.wind_mph, cond.rain_in, cond.snow_in, load_lb)
        checkpoints.append(
            Checkpoint(
                mile=mile,
                lat=point[0],
                lon=point[1],
                eta=eta,
                covers_mi=span,
                conditions=cond,
                level=result.level,
                drivers=result.drivers,
            )
        )
    return checkpoints


def _checkpoint_points(route, interval_mi):
    line = route.line
    return [line.at_mile(m)[0] for m in checkpoint_miles(line.length_mi, interval_mi)]


def plan(origin, dest, departure, load_lb, interval_mi):
    routes = osrm.get_routes(origin, dest)

    points = [p for r in routes for p in _checkpoint_points(r, interval_mi)]
    latest_arrival = departure + max(r.line.duration_h for r in routes) * 3600
    forecasts = weather.get_series(points, departure - 3600, latest_arrival + 3600)

    results = [
        summarize(RouteResult(r, build_checkpoints(r, departure, interval_mi, load_lb, forecasts)))
        for r in routes
    ]
    ordered, reason = recommend(results)
    return ordered, reason, corridor_points(routes)


def _corridor_cells(routes, cell_deg):
    cells = set()
    for route in routes:
        line = route.line
        step = min(max(line.length_mi / 40, 8), 30)
        mile = 0.0
        while mile <= line.length_mi:
            point, _, seg = line.at_mile(mile)
            heading = line.heading_at(seg)
            for offset in CORRIDOR_OFFSETS_MI:
                p = point if offset == 0 else destination(point, heading + 90, offset)
                cells.add((round(p[0] / cell_deg) * cell_deg, round(p[1] / cell_deg) * cell_deg))
            mile += step
    return sorted(cells)


def corridor_points(routes):
    """Grid cells covering a band around every route, for the heatmap.
    Returns (cell size in degrees, [(lat, lon), ...])."""
    for cell_deg in CORRIDOR_CELL_SIZES:
        points = _corridor_cells(routes, cell_deg)
        if len(points) <= CORRIDOR_TARGET_POINTS:
            break
    if len(points) > MAX_CORRIDOR_POINTS:
        stride = len(points) / MAX_CORRIDOR_POINTS
        points = [points[int(i * stride)] for i in range(MAX_CORRIDOR_POINTS)]
    return cell_deg, [(round(lat, 4), round(lon, 4)) for lat, lon in points]


def heatmap(points, start, load_lb, hours=FORECAST_HOURS):
    """Hourly values for each point from `start` to `start + hours`.

    Values are scaled to small ints to keep the payload light:
    risk is score * 10 (0-40), wind is mph, precip is hundredths of an inch per hour.
    """
    # Not rounded to the hour: in a half-hour timezone that would put slider 0 before departure.
    start = int(start)
    forecasts = weather.get_series(points, start, start + hours * 3600)
    cells = []
    for p in points:
        series = forecasts[weather.snap(p)]
        risk, wind, precip = [], [], []
        for h in range(hours + 1):
            c = series.at(start + h * 3600)
            risk.append(round(risk_score(c.wind_mph, c.rain_in, c.snow_in, load_lb) * 10))
            wind.append(round(c.wind_mph))
            precip.append(round((c.rain_in + c.snow_in) * 100))
        cells.append({"lat": p[0], "lon": p[1], "risk": risk, "wind": wind, "precip": precip})
    return {"start": start, "hours": hours, "cells": cells}
