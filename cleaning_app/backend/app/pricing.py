"""Transparent pricing engine.

All amounts are integer cents to avoid floating-point drift. The formula
is intentionally explicit and produces a list of line-items that the
mobile app renders verbatim under the price breakdown.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import BookingItem, Promo, ServiceType

# ---- Rate card (cents) ----------------------------------------------------

BASE_CENTS: dict[ServiceType, int] = {
    ServiceType.STANDARD: 2000,
    ServiceType.DEEP: 4000,
    ServiceType.OFFICE: 3500,
    ServiceType.POST_RENOVATION: 6000,
}

ROOM_RATE_CENTS: dict[ServiceType, int] = {
    ServiceType.STANDARD: 700,
    ServiceType.DEEP: 1200,
    ServiceType.OFFICE: 900,
    ServiceType.POST_RENOVATION: 1500,
}

BATHROOM_RATE_CENTS = 500
AREA_RATE_PER_M2 = 10  # cents per square meter

EXTRAS_CENTS: dict[str, int] = {
    "windows": 800,
    "fridge_inside": 500,
    "oven_inside": 600,
    "ironing_1h": 1000,
    "balcony": 700,
}


@dataclass
class Quote:
    items: list[BookingItem]
    subtotal_cents: int
    discount_cents: int
    surge_multiplier: float
    total_cents: int

    def as_dict(self) -> dict:
        return {
            "items": [
                {
                    "kind": i.kind,
                    "qty": i.qty,
                    "unit_price_cents": i.unit_price_cents,
                    "total_cents": i.total_cents,
                }
                for i in self.items
            ],
            "subtotal_cents": self.subtotal_cents,
            "discount_cents": self.discount_cents,
            "surge_multiplier": self.surge_multiplier,
            "total_cents": self.total_cents,
        }


def _apply_promo(subtotal: int, promo: Promo | None) -> int:
    if promo is None or not promo.is_active():
        return 0
    if promo.kind == "percent":
        return subtotal * promo.value // 100
    if promo.kind == "fixed":
        return min(promo.value, subtotal)
    return 0


def quote(
    *,
    service_type: ServiceType,
    rooms: int,
    bathrooms: int,
    area_m2: int,
    extras: list[str] | None = None,
    promo: Promo | None = None,
    surge: float = 1.0,
) -> Quote:
    """Compute a transparent itemized quote.

    The shape mirrors what the customer sees in the configure screen.
    """
    extras = extras or []
    items: list[BookingItem] = [
        BookingItem("base", 1, BASE_CENTS[service_type]),
        BookingItem("rooms", rooms, ROOM_RATE_CENTS[service_type]),
        BookingItem("bathrooms", bathrooms, BATHROOM_RATE_CENTS),
        BookingItem("area_m2", area_m2, AREA_RATE_PER_M2),
    ]
    for code in extras:
        if code in EXTRAS_CENTS:
            items.append(BookingItem(f"extra:{code}", 1, EXTRAS_CENTS[code]))

    subtotal = sum(i.total_cents for i in items)
    discount = _apply_promo(subtotal, promo)
    surge_capped = max(1.0, min(surge, 1.6))
    total = round((subtotal - discount) * surge_capped)

    return Quote(
        items=items,
        subtotal_cents=subtotal,
        discount_cents=discount,
        surge_multiplier=surge_capped,
        total_cents=total,
    )
