"""Geometry helpers. Coordinates are always (lat, lon) tuples in degrees."""

import math

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE = math.pi * EARTH_RADIUS_MILES / 180

LatLon = tuple[float, float]


def haversine_miles(a: LatLon, b: LatLon) -> float:
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    half_dlat = (lat2 - lat1) / 2
    half_dlon = math.radians(b[1] - a[1]) / 2
    h = math.sin(half_dlat) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(half_dlon) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(min(1.0, h)))


def decode_polyline(encoded: str, precision: int = 5) -> list[LatLon]:
    """Decode a Google encoded polyline. OSRM uses precision 5, Valhalla 6."""
    factor = 10**precision
    coords: list[LatLon] = []
    index = lat = lon = 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        coords.append((lat / factor, lon / factor))
    return coords


def offset_from_midpoint(a: LatLon, b: LatLon, fraction: float) -> LatLon:
    """A point beside the middle of a-b, `fraction` of its length to one side."""
    lon_scale = math.cos(math.radians((a[0] + b[0]) / 2))
    dy = b[0] - a[0]
    dx = (b[1] - a[1]) * lon_scale
    return (
        (a[0] + b[0]) / 2 + dx * fraction,
        (a[1] + b[1]) / 2 - dy * fraction / lon_scale,
    )


def simplify(coords: list[LatLon], tolerance_deg: float = 0.0004) -> list[LatLon]:
    """Douglas-Peucker line simplification, iterative so long routes are safe."""
    if len(coords) < 3:
        return list(coords)
    lon_scale = math.cos(math.radians(coords[0][0]))
    points = [(lon * lon_scale, lat) for lat, lon in coords]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    limit = tolerance_deg**2
    while stack:
        first, last = stack.pop()
        x1, y1 = points[first]
        dx, dy = points[last][0] - x1, points[last][1] - y1
        length_sq = dx * dx + dy * dy
        worst, worst_index = limit, None
        for i in range(first + 1, last):
            px, py = points[i][0] - x1, points[i][1] - y1
            t = max(0.0, min(1.0, (px * dx + py * dy) / length_sq)) if length_sq else 0.0
            distance = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if distance > worst:
                worst, worst_index = distance, i
        if worst_index is not None:
            keep.add(worst_index)
            stack += [(first, worst_index), (worst_index, last)]
    return [coords[i] for i in sorted(keep)]
