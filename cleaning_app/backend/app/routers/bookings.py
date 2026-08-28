"""HTTP-shaped booking handlers.

These functions return plain dicts so the prototype runs without a web
framework. Wiring them into FastAPI is a one-liner per route — see
`main.py` for the mapping.
"""

from __future__ import annotations

from datetime import datetime

from ..dispatch import dispatch
from ..models import (
    Address,
    Booking,
    BookingStatus,
    GeoPoint,
    ServiceType,
)
from ..pricing import quote
from ..store import store


def create_quote(payload: dict) -> dict:
    """POST /pricing/quote"""
    promo = store.get_promo(payload.get("promo_code"))
    q = quote(
        service_type=ServiceType(payload["service_type"]),
        rooms=int(payload.get("rooms", 1)),
        bathrooms=int(payload.get("bathrooms", 1)),
        area_m2=int(payload.get("area_m2", 30)),
        extras=list(payload.get("extras", [])),
        promo=promo,
        surge=float(payload.get("surge", 1.0)),
    )
    return q.as_dict()


def create_booking(customer_id: str, payload: dict) -> dict:
    """POST /bookings"""
    addr_in = payload["address"]
    address = Address(
        user_id=customer_id,
        label=addr_in.get("label", "Home"),
        line1=addr_in.get("line1", ""),
        city=addr_in.get("city", ""),
        point=GeoPoint(addr_in["lat"], addr_in["lng"]),
    )

    promo = store.get_promo(payload.get("promo_code"))
    q = quote(
        service_type=ServiceType(payload["service_type"]),
        rooms=int(payload.get("rooms", 1)),
        bathrooms=int(payload.get("bathrooms", 1)),
        area_m2=int(payload.get("area_m2", 30)),
        extras=list(payload.get("extras", [])),
        promo=promo,
        surge=float(payload.get("surge", 1.0)),
    )

    scheduled_at = (
        datetime.fromisoformat(payload["scheduled_at"])
        if payload.get("scheduled_at")
        else None
    )

    booking = Booking(
        customer_id=customer_id,
        address=address,
        service_type=ServiceType(payload["service_type"]),
        rooms=int(payload.get("rooms", 1)),
        bathrooms=int(payload.get("bathrooms", 1)),
        area_m2=int(payload.get("area_m2", 30)),
        extras=list(payload.get("extras", [])),
        scheduled_at=scheduled_at,
        price_cents=q.total_cents,
        items=q.items,
        promo_code=payload.get("promo_code"),
        status=BookingStatus.DISPATCHING,
    )
    store.add_booking(booking)

    chosen = dispatch(booking, list(store.cleaners.values()))
    if chosen is None:
        booking.status = BookingStatus.PENDING
        return {"booking_id": booking.id, "status": booking.status.value, "cleaner": None}

    booking.cleaner_id = chosen.user_id
    booking.status = BookingStatus.ACCEPTED
    return {
        "booking_id": booking.id,
        "status": booking.status.value,
        "price_cents": booking.price_cents,
        "cleaner": {
            "id": chosen.user_id,
            "rating": chosen.rating,
            "jobs_done": chosen.jobs_done,
        },
    }


def cancel_booking(booking_id: str) -> dict:
    """POST /bookings/{id}/cancel"""
    booking = store.bookings.get(booking_id)
    if booking is None:
        return {"error": {"code": "not_found", "message": "Booking not found"}}
    if booking.status in (BookingStatus.IN_PROGRESS, BookingStatus.COMPLETED):
        return {
            "error": {
                "code": "booking_too_late",
                "message": "Cancellation window passed",
            }
        }
    booking.status = BookingStatus.CANCELLED
    return {"booking_id": booking.id, "status": booking.status.value}
