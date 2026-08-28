"""Cleaner-matching algorithm.

In production this runs against PostGIS with `ST_DWithin` and a Redis
priority queue per zone. The pure-Python version below mirrors the
scoring logic and is exercised by the tests.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .models import Booking, CleanerProfile, GeoPoint

EARTH_RADIUS_M = 6_371_000


def haversine_m(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle distance between two points in meters."""
    phi1, phi2 = math.radians(a.lat), math.radians(b.lat)
    dphi = math.radians(b.lat - a.lat)
    dlmb = math.radians(b.lng - a.lng)
    h = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


@dataclass
class Candidate:
    cleaner: CleanerProfile
    distance_m: float
    score: float


def _score(cleaner: CleanerProfile, distance_m: float, radius_m: float) -> float:
    """Higher is better. Range roughly 0..1."""
    proximity = max(0.0, 1.0 - distance_m / radius_m)
    rating_norm = cleaner.rating / 5.0
    return 0.5 * rating_norm + 0.3 * proximity + 0.2 * cleaner.acceptance_rate


def rank_candidates(
    booking: Booking,
    cleaners: list[CleanerProfile],
    *,
    radius_m: float = 5_000.0,
) -> list[Candidate]:
    """Return cleaners eligible for the booking, best-first.

    A cleaner is eligible if they are online, verified, offer the requested
    service, have a known location, and are within the radius.
    """
    if booking.address is None:
        return []
    pickup = booking.address.point
    out: list[Candidate] = []
    for c in cleaners:
        if not (c.online and c.verified and c.location):
            continue
        if booking.service_type not in c.services:
            continue
        d = haversine_m(pickup, c.location)
        if d > radius_m:
            continue
        out.append(Candidate(c, d, _score(c, d, radius_m)))
    out.sort(key=lambda x: x.score, reverse=True)
    return out


def dispatch(
    booking: Booking,
    cleaners: list[CleanerProfile],
    *,
    radius_m: float = 5_000.0,
) -> CleanerProfile | None:
    """Pick the single best candidate, or None if nobody is available."""
    ranked = rank_candidates(booking, cleaners, radius_m=radius_m)
    return ranked[0].cleaner if ranked else None
