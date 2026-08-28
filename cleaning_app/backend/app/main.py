"""End-to-end demo of the CleanGo prototype.

Run:
    python -m cleaning_app.backend.app.main

Seeds users, cleaners, and a promo, asks for a quote, books a job, and
prints the dispatch decision. Replace `store` with a real database and
wrap the router functions with FastAPI routes to ship.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from .models import (
    CleanerProfile,
    GeoPoint,
    Promo,
    Role,
    ServiceType,
    User,
)
from .routers import bookings, cleaners
from .store import store


def seed() -> tuple[User, list[User]]:
    customer = store.add_user(User(role=Role.CUSTOMER, phone="+998 90 000 0001", name="Dilnoza"))

    cleaner_users = []
    cleaner_seed = [
        ("Aziza", 41.3110, 69.2800, 4.93, 312),
        ("Sevara", 41.3050, 69.2700, 4.85, 198),
        ("Madina", 41.3200, 69.2900, 4.70, 96),
        ("Nilufar", 41.4000, 69.3500, 4.99, 540),  # far away
    ]
    for name, lat, lng, rating, jobs in cleaner_seed:
        u = store.add_user(User(role=Role.CLEANER, phone=f"+998 91 000 {jobs:04d}", name=name))
        store.add_cleaner(
            CleanerProfile(
                user_id=u.id,
                bio=f"Hi, I'm {name}.",
                services=[ServiceType.STANDARD, ServiceType.DEEP],
                rating=rating,
                jobs_done=jobs,
                acceptance_rate=0.9,
                online=True,
                verified=True,
                location=GeoPoint(lat, lng),
            )
        )
        cleaner_users.append(u)

    store.add_promo(
        Promo(
            code="SPRING10",
            kind="percent",
            value=10,
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
            usage_limit=1000,
        )
    )
    return customer, cleaner_users


def _print(label: str, data: dict | list) -> None:
    print(f"\n── {label} " + "─" * (60 - len(label)))
    print(json.dumps(data, indent=2, default=str))


def main() -> None:
    customer, _ = seed()

    _print(
        "Nearby cleaners",
        cleaners.nearby(lat=41.3111, lng=69.2797, radius_m=3_000),
    )

    quote_req = {
        "service_type": "standard",
        "rooms": 2,
        "bathrooms": 1,
        "area_m2": 60,
        "extras": ["fridge_inside"],
        "promo_code": "SPRING10",
    }
    _print("Quote", bookings.create_quote(quote_req))

    booking_req = {
        **quote_req,
        "address": {
            "label": "Home",
            "line1": "12 Mustaqillik St, apt 45",
            "city": "Tashkent",
            "lat": 41.3111,
            "lng": 69.2797,
        },
    }
    _print("Booking", bookings.create_booking(customer.id, booking_req))


if __name__ == "__main__":
    main()
