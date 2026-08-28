"""In-memory store that stands in for the database in the prototype.

Backed by plain dicts keyed by id. The router layer only ever talks to
this module, so swapping it for a SQLAlchemy + PostgreSQL repository
later is mechanical.
"""

from __future__ import annotations

from .models import (
    Booking,
    CleanerProfile,
    Payment,
    Promo,
    Review,
    User,
)


class Store:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}
        self.cleaners: dict[str, CleanerProfile] = {}
        self.bookings: dict[str, Booking] = {}
        self.reviews: dict[str, Review] = {}
        self.payments: dict[str, Payment] = {}
        self.promos: dict[str, Promo] = {}

    # --- Users -----------------------------------------------------------
    def add_user(self, user: User) -> User:
        self.users[user.id] = user
        return user

    # --- Cleaners --------------------------------------------------------
    def add_cleaner(self, profile: CleanerProfile) -> CleanerProfile:
        self.cleaners[profile.user_id] = profile
        return profile

    def online_cleaners(self) -> list[CleanerProfile]:
        return [c for c in self.cleaners.values() if c.online]

    # --- Bookings --------------------------------------------------------
    def add_booking(self, booking: Booking) -> Booking:
        self.bookings[booking.id] = booking
        return booking

    def booking_history(self, customer_id: str) -> list[Booking]:
        return sorted(
            (b for b in self.bookings.values() if b.customer_id == customer_id),
            key=lambda b: b.created_at,
            reverse=True,
        )

    # --- Promos ----------------------------------------------------------
    def add_promo(self, promo: Promo) -> Promo:
        self.promos[promo.code] = promo
        return promo

    def get_promo(self, code: str | None) -> Promo | None:
        if not code:
            return None
        return self.promos.get(code.upper())


store = Store()
