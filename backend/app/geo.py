"""Lightweight geospatial helpers (no PostGIS dependency).

Distances use the haversine formula; travel time is estimated from distance,
a base urban speed, and a live/simulated traffic multiplier. A synthetic route
polyline is generated so the map can draw a believable path without any
external routing API. Everything degrades gracefully with zero network access.
"""
from __future__ import annotations

import math
from typing import List, Tuple

EARTH_KM = 6371.0
# Average effective urban ambulance speed (km/h) before traffic penalty.
BASE_SPEED_KMH = 42.0


def haversine_km(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    """Great-circle distance in km between (lat, lon) points."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(h))


def traffic_multiplier(traffic: str) -> float:
    """Map a qualitative traffic level to a travel-time multiplier."""
    return {"light": 1.0, "moderate": 1.3, "heavy": 1.75, "severe": 2.4}.get(traffic, 1.3)


def eta_minutes(distance_km: float, traffic: str = "moderate", disrupted: bool = False) -> float:
    """Estimate ETA in minutes from distance + traffic (+ disruption penalty)."""
    speed = BASE_SPEED_KMH / traffic_multiplier(traffic)
    minutes = (distance_km / max(speed, 1e-3)) * 60.0
    if disrupted:
        minutes *= 1.35
    return round(minutes, 1)


def synth_route(a: Tuple[float, float], b: Tuple[float, float], jitter: float = 0.18) -> List[List[float]]:
    """Return a believable [ [lat,lon], ... ] polyline between two points.

    Interpolates with a small orthogonal bend so the drawn route looks like a
    road, not a straight line. Deterministic given the endpoints.
    """
    seg = 14
    pts: List[List[float]] = []
    dx, dy = (b[0] - a[0]), (b[1] - a[1])
    # perpendicular offset direction
    px, py = -dy, dx
    for i in range(seg + 1):
        t = i / seg
        # a smooth bend that peaks mid-route
        bend = math.sin(t * math.pi) * jitter * 0.01
        # deterministic wobble
        wob = math.sin(t * math.pi * 3) * jitter * 0.003
        lat = a[0] + dx * t + px * bend + px * wob
        lon = a[1] + dy * t + py * bend + py * wob
        pts.append([round(lat, 6), round(lon, 6)])
    return pts
