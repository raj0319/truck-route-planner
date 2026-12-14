import math
from bisect import bisect_left

EARTH_RADIUS_MI = 3958.8
METERS_PER_MILE = 1609.344


def haversine_mi(a, b):
    """Great-circle distance in miles between two (lat, lon) points."""
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


def bearing_deg(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def destination(point, bearing, miles):
    """Point reached by travelling `miles` from `point` on an initial `bearing`."""
    lat1, lon1 = map(math.radians, point)
    brg = math.radians(bearing)
    d = miles / EARTH_RADIUS_MI
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(brg))
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(d) * math.cos(lat1),
        math.cos(d) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180


def cumulative(values):
    out = [0.0]
    for v in values:
        out.append(out[-1] + v)
    return out


class Polyline:
    """A route line with cumulative distance and time, so we can ask
    "where is the truck at mile X" and "when does it get there"."""

    def __init__(self, coords, segment_hours=None):
        if len(coords) < 2:
            raise ValueError("A route needs at least two points")
        self.coords = coords
        seg_miles = [haversine_mi(coords[i], coords[i + 1]) for i in range(len(coords) - 1)]
        self.miles = cumulative(seg_miles)
        if segment_hours is None:
            segment_hours = [0.0] * len(seg_miles)
        if len(segment_hours) != len(seg_miles):
            raise ValueError("segment_hours must have one entry per segment")
        self.hours = cumulative(segment_hours)

    @property
    def length_mi(self):
        return self.miles[-1]

    @property
    def duration_h(self):
        return self.hours[-1]

    def at_mile(self, mile):
        """Return ((lat, lon), hours_from_start, segment_index) at a distance along the line."""
        mile = min(max(mile, 0.0), self.length_mi)
        i = bisect_left(self.miles, mile)
        if i == 0:
            return self.coords[0], 0.0, 0
        start, end = self.miles[i - 1], self.miles[i]
        t = 0.0 if end == start else (mile - start) / (end - start)
        a, b = self.coords[i - 1], self.coords[i]
        point = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        hours = self.hours[i - 1] + (self.hours[i] - self.hours[i - 1]) * t
        return point, hours, i - 1

    def heading_at(self, segment_index):
        a = self.coords[segment_index]
        b = self.coords[min(segment_index + 1, len(self.coords) - 1)]
        return bearing_deg(a, b)


def simplify_indices(coords, tolerance):
    """Douglas-Peucker on raw lat/lon. Returns the indices of points to keep."""
    n = len(coords)
    if n < 3:
        return list(range(n))
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        first, last = stack.pop()
        ax, ay = coords[first]
        bx, by = coords[last]
        dx, dy = bx - ax, by - ay
        norm = dx * dx + dy * dy
        max_dist, index = 0.0, None
        for i in range(first + 1, last):
            px, py = coords[i]
            if norm == 0:
                dist = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / norm))
                dist = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if dist > max_dist:
                max_dist, index = dist, i
        if index is not None and max_dist > tolerance * tolerance:
            keep[index] = True
            stack.append((first, index))
            stack.append((index, last))
    return [i for i, k in enumerate(keep) if k]
