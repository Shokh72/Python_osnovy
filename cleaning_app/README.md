# CleanGo — On-Demand Cleaning Services

Two-sided mobile marketplace (customer ↔ cleaner) modeled after
Yandex Go / Uber but for home and office cleaning.

## What's in this folder

| Path                          | Purpose                                          |
|-------------------------------|--------------------------------------------------|
| [`DESIGN.md`](./DESIGN.md)    | Full product + UX + technical specification      |
| [`docs/api.md`](./docs/api.md)| REST + WebSocket contract                        |
| [`docs/pricing.md`](./docs/pricing.md) | Worked pricing examples                 |
| [`wireframes/`](./wireframes/)| ASCII wireframes of key mobile screens           |
| [`backend/app/`](./backend/app/) | Python prototype: models, pricing, dispatch  |
| [`backend/tests/`](./backend/tests/) | Smoke tests for the prototype             |

## Try it

```bash
# Run the end-to-end demo (seeds users, quotes a job, dispatches a cleaner)
python -m cleaning_app.backend.app.main

# Run the unit tests (stdlib only, no pytest needed)
python -m cleaning_app.backend.tests.test_prototype
```

Expected: a JSON dump showing nearby cleaners, a price breakdown, and
the dispatched cleaner; tests print `6 tests passed.`

## Highlights

- **Customer flow**: map of nearby cleaners → service select → transparent
  itemized quote → real-time tracking → in-app chat/call → pay → rate.
- **Cleaner flow**: KYC verification → online toggle → 30-second job offers
  → navigation → earnings dashboard.
- **Dispatch**: PostGIS proximity query + score
  `0.5·rating + 0.3·proximity + 0.2·acceptance_rate`.
- **Pricing**: explicit line-items, surge capped at 1.6×, promo support.
- **Stack**: Flutter mobile · FastAPI services · PostgreSQL+PostGIS · Redis ·
  Kafka · WebSockets · Stripe Connect · FCM/APNs · Mapbox.
