"""Smoke tests for the CleanGo prototype.

Run with `python -m cleaning_app.backend.tests.test_prototype`.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cleaning_app.backend.app.dispatch import dispatch, haversine_m
from cleaning_app.backend.app.models import (
    Address,
    Booking,
    CleanerProfile,
    GeoPoint,
    Promo,
    ServiceType,
)
from cleaning_app.backend.app.pricing import quote


def approx(a: float, b: float, tol: float = 1.0) -> bool:
    return abs(a - b) <= tol


def test_haversine_known_distance() -> None:
    a = GeoPoint(41.3111, 69.2797)
    b = GeoPoint(41.3200, 69.2900)
    d = haversine_m(a, b)
    assert 1100 < d < 1500, f"expected ~1.3km, got {d}"


def test_quote_breakdown() -> None:
    q = quote(
        service_type=ServiceType.STANDARD,
        rooms=2,
        bathrooms=1,
        area_m2=60,
        extras=["fridge_inside"],
    )
    # base 2000 + rooms 2*700 + bath 1*500 + area 60*10 + fridge 500
    assert q.subtotal_cents == 2000 + 1400 + 500 + 600 + 500
    assert q.total_cents == q.subtotal_cents


def test_quote_with_promo() -> None:
    promo = Promo(code="SPRING10", kind="percent", value=10, usage_limit=10)
    q = quote(
        service_type=ServiceType.STANDARD,
        rooms=2,
        bathrooms=1,
        area_m2=60,
        promo=promo,
    )
    expected_subtotal = 2000 + 1400 + 500 + 600
    assert q.subtotal_cents == expected_subtotal
    assert q.discount_cents == expected_subtotal // 10


def test_quote_surge_capped() -> None:
    q = quote(
        service_type=ServiceType.STANDARD,
        rooms=1,
        bathrooms=1,
        area_m2=30,
        surge=2.5,  # should be clamped to 1.6
    )
    assert q.surge_multiplier == 1.6


def test_dispatch_picks_best_score() -> None:
    pickup = GeoPoint(41.3111, 69.2797)
    near_low = CleanerProfile(
        user_id="A", services=[ServiceType.STANDARD], rating=4.5,
        acceptance_rate=0.7, online=True, verified=True,
        location=GeoPoint(41.3115, 69.2800),
    )
    far_high = CleanerProfile(
        user_id="B", services=[ServiceType.STANDARD], rating=4.99,
        acceptance_rate=0.99, online=True, verified=True,
        location=GeoPoint(41.3200, 69.2900),
    )
    offline = CleanerProfile(
        user_id="C", services=[ServiceType.STANDARD], rating=5.0,
        acceptance_rate=1.0, online=False, verified=True,
        location=GeoPoint(41.3111, 69.2797),
    )
    booking = Booking(
        customer_id="cust",
        address=Address(point=pickup),
        service_type=ServiceType.STANDARD,
    )
    chosen = dispatch(booking, [near_low, far_high, offline])
    assert chosen is not None
    assert chosen.user_id in {"A", "B"}


def test_dispatch_skips_wrong_service() -> None:
    pickup = GeoPoint(41.3111, 69.2797)
    only_office = CleanerProfile(
        user_id="X", services=[ServiceType.OFFICE], rating=5.0,
        acceptance_rate=1.0, online=True, verified=True,
        location=GeoPoint(41.3111, 69.2797),
    )
    booking = Booking(
        customer_id="cust",
        address=Address(point=pickup),
        service_type=ServiceType.STANDARD,
    )
    assert dispatch(booking, [only_office]) is None


def main() -> None:
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    for t in tests:
        t()
        print(f"ok  {t.__name__}")
    print(f"\n{len(tests)} tests passed.")


if __name__ == "__main__":
    main()
