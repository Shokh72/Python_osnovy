"""Domain models for the CleanGo prototype.

Uses dataclasses + Enums so the prototype runs on stdlib only. In production
these would be SQLAlchemy ORM models persisted to PostgreSQL/PostGIS, with
Pydantic schemas for the wire format. The shapes match the data model
described in DESIGN.md section 8.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, Enum):
    CUSTOMER = "customer"
    CLEANER = "cleaner"
    ADMIN = "admin"


class ServiceType(str, Enum):
    STANDARD = "standard"
    DEEP = "deep"
    OFFICE = "office"
    POST_RENOVATION = "post_renovation"


class BookingStatus(str, Enum):
    PENDING = "pending"
    DISPATCHING = "dispatching"
    ACCEPTED = "accepted"
    ON_THE_WAY = "on_the_way"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class PaymentMethod(str, Enum):
    CARD = "card"
    WALLET = "wallet"
    CASH = "cash"


@dataclass
class GeoPoint:
    lat: float
    lng: float


@dataclass
class User:
    id: str = field(default_factory=_new_id)
    role: Role = Role.CUSTOMER
    phone: str = ""
    email: str | None = None
    name: str = ""
    photo_url: str | None = None
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class CleanerProfile:
    user_id: str
    bio: str = ""
    services: list[ServiceType] = field(default_factory=list)
    rating: float = 5.0
    jobs_done: int = 0
    acceptance_rate: float = 1.0
    online: bool = False
    location: GeoPoint | None = None
    verified: bool = False


@dataclass
class Address:
    id: str = field(default_factory=_new_id)
    user_id: str = ""
    label: str = ""
    line1: str = ""
    city: str = ""
    point: GeoPoint = field(default_factory=lambda: GeoPoint(0.0, 0.0))


@dataclass
class BookingItem:
    kind: str
    qty: int
    unit_price_cents: int

    @property
    def total_cents(self) -> int:
        return self.qty * self.unit_price_cents


@dataclass
class Booking:
    id: str = field(default_factory=_new_id)
    customer_id: str = ""
    cleaner_id: str | None = None
    address: Address | None = None
    service_type: ServiceType = ServiceType.STANDARD
    rooms: int = 1
    bathrooms: int = 1
    area_m2: int = 30
    extras: list[str] = field(default_factory=list)
    scheduled_at: datetime | None = None
    status: BookingStatus = BookingStatus.PENDING
    price_cents: int = 0
    currency: str = "USD"
    items: list[BookingItem] = field(default_factory=list)
    promo_code: str | None = None
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class Review:
    id: str = field(default_factory=_new_id)
    booking_id: str = ""
    rating: int = 5
    tags: list[str] = field(default_factory=list)
    comment: str = ""
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class Payment:
    id: str = field(default_factory=_new_id)
    booking_id: str = ""
    method: PaymentMethod = PaymentMethod.CARD
    status: str = "pending"
    amount_cents: int = 0
    stripe_intent_id: str | None = None
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class Promo:
    code: str
    kind: str  # "percent" or "fixed"
    value: int  # percent (0-100) or cents
    expires_at: datetime | None = None
    usage_limit: int = 0
    used: int = 0

    def is_active(self, now: datetime | None = None) -> bool:
        now = now or _utcnow()
        if self.expires_at and now > self.expires_at:
            return False
        if self.usage_limit and self.used >= self.usage_limit:
            return False
        return True
