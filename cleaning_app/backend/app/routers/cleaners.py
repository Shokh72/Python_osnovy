"""Cleaner-side handlers: nearby search, availability, earnings."""

from __future__ import annotations

from datetime import timedelta

from ..dispatch import haversine_m
from ..models import BookingStatus, GeoPoint
from ..store import store


def nearby(lat: float, lng: float, radius_m: float = 5_000.0) -> list[dict]:
    """GET /cleaners/nearby"""
    pickup = GeoPoint(lat, lng)
    out = []
    for c in store.online_cleaners():
        if not c.location or not c.verified:
            continue
        d = haversine_m(pickup, c.location)
        if d <= radius_m:
            out.append(
                {
                    "id": c.user_id,
                    "rating": c.rating,
                    "jobs_done": c.jobs_done,
                    "distance_m": int(d),
                    "lat": c.location.lat,
                    "lng": c.location.lng,
                }
            )
    out.sort(key=lambda x: x["distance_m"])
    return out


def set_availability(cleaner_id: str, online: bool) -> dict:
    """PATCH /cleaners/me/availability"""
    profile = store.cleaners.get(cleaner_id)
    if profile is None:
        return {"error": {"code": "not_found", "message": "Cleaner not found"}}
    profile.online = online
    return {"id": cleaner_id, "online": online}


def earnings(cleaner_id: str, period: str = "day") -> dict:
    """GET /cleaners/me/earnings?period=day|week|month"""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    window = {
        "day": timedelta(days=1),
        "week": timedelta(days=7),
        "month": timedelta(days=30),
    }.get(period, timedelta(days=1))

    cutoff = now - window
    relevant = [
        b
        for b in store.bookings.values()
        if b.cleaner_id == cleaner_id
        and b.status == BookingStatus.COMPLETED
        and b.created_at >= cutoff
    ]
    total = sum(b.price_cents for b in relevant)
    return {
        "period": period,
        "jobs": len(relevant),
        "earnings_cents": total,
    }
