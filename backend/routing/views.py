import logging

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import planner
from .geo import simplify_indices
from .risk import Risk
from .serializers import HeatmapRequestSerializer, PlanRequestSerializer
from .services import geocode
from .services.http import RateLimited, UpstreamError

log = logging.getLogger(__name__)

ROUTE_NAMES = "ABC"
# ~100 m; plenty for drawing at highway zoom levels.
DISPLAY_TOLERANCE_DEG = 0.001


def _upstream_failed(exc):
    log.warning("Upstream failure: %s", exc)
    if isinstance(exc, RateLimited):
        return Response(
            {"detail": "The free weather API is rate limited right now. Please wait a minute and try again."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response(
        {"detail": "A routing or weather service didn't respond. Please try again in a moment."},
        status=status.HTTP_502_BAD_GATEWAY,
    )


@api_view(["GET"])
def health(request):
    return Response({"ok": True})


@api_view(["GET"])
def geocode_search(request):
    query = request.query_params.get("q", "")
    try:
        return Response({"results": geocode.search(query)})
    except UpstreamError as exc:
        return _upstream_failed(exc)


def _route_payload(name, result, departure):
    line = result.route.line
    keep = simplify_indices(line.coords, DISPLAY_TOLERANCE_DEG)
    # Each vertex carries hours-from-departure so the UI can place the truck at any time.
    path = [
        [round(line.coords[i][0], 5), round(line.coords[i][1], 5), round(line.hours[i], 3)]
        for i in keep
    ]
    return {
        "id": name,
        "distance_mi": round(result.distance_mi, 1),
        "duration_h": round(result.duration_h, 2),
        "arrival": int(departure + result.duration_h * 3600),
        "avg_risk": round(result.avg_risk, 2),
        "worst": int(result.worst),
        "worst_label": result.worst.label,
        "miles_by_level": {level.name.lower(): round(m, 1) for level, m in result.miles_by_level.items()},
        "path": path,
        "checkpoints": [c.as_dict() for c in result.checkpoints],
    }


@api_view(["POST"])
def plan_trip(request):
    data = PlanRequestSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    origin = (v["origin"]["lat"], v["origin"]["lon"])
    dest = (v["destination"]["lat"], v["destination"]["lon"])
    departure = v["departure"].timestamp()

    try:
        ordered, reason, corridor = planner.plan(origin, dest, departure, v["load_lb"], v["interval_mi"])
    except UpstreamError as exc:
        return _upstream_failed(exc)

    # Name routes by travel time (A = fastest) so labels don't jump around with the ranking.
    by_time = sorted(ordered, key=lambda r: r.duration_h)
    names = {id(r): ROUTE_NAMES[i] for i, r in enumerate(by_time)}

    return Response(
        {
            "departure": int(departure),
            "load_lb": v["load_lb"],
            "interval_mi": v["interval_mi"],
            "recommended": names[id(ordered[0])],
            "reason": reason,
            "ranking": [names[id(r)] for r in ordered],
            "routes": [_route_payload(names[id(r)], r, departure) for r in by_time],
            "corridor": {"cell_deg": corridor[0], "points": [[lat, lon] for lat, lon in corridor[1]]},
            "levels": [level.label for level in Risk],
        }
    )


@api_view(["POST"])
def heatmap(request):
    data = HeatmapRequestSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    points = [tuple(p) for p in v["points"]]
    try:
        return Response(planner.heatmap(points, v["start"].timestamp(), v["load_lb"]))
    except UpstreamError as exc:
        return _upstream_failed(exc)
