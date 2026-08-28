# API Contract

Base URL `https://api.cleango.app/v1` · Auth: `Authorization: Bearer <jwt>`.

## Auth

| Method | Path                | Description                          |
|--------|---------------------|--------------------------------------|
| POST   | `/auth/otp/request` | Send SMS OTP to phone                |
| POST   | `/auth/otp/verify`  | Exchange OTP for `access` + `refresh`|
| POST   | `/auth/refresh`     | Rotate access token                  |
| POST   | `/auth/social`      | Google / Apple ID-token exchange     |

## Customer

| Method | Path                       | Description                   |
|--------|----------------------------|-------------------------------|
| GET    | `/cleaners/nearby`         | `?lat&lng&radius_m`           |
| POST   | `/pricing/quote`           | Returns line-items + total    |
| POST   | `/bookings`                | Create booking (now/scheduled)|
| GET    | `/bookings/{id}`           | Booking detail                |
| GET    | `/bookings`                | History (paginated)           |
| POST   | `/bookings/{id}/cancel`    | Cancel (rules apply)          |
| POST   | `/bookings/{id}/review`    | Rating + comment              |
| POST   | `/payments/intent`         | Create Stripe payment intent  |

## Cleaner

| Method | Path                            | Description           |
|--------|---------------------------------|-----------------------|
| PATCH  | `/cleaners/me/availability`     | `online: true/false`  |
| POST   | `/cleaners/me/location`         | Push GPS ping         |
| POST   | `/offers/{id}/accept`           | Accept job offer      |
| POST   | `/offers/{id}/reject`           | Reject job offer      |
| GET    | `/cleaners/me/earnings`         | `?period=day|week|month`|
| POST   | `/cleaners/me/kyc`              | Upload ID documents   |

## Realtime

WebSocket `wss://api.cleango.app/v1/ws?token=...`

Events (server → client):

```jsonc
{ "type": "offer.new",     "offer": { ... } }
{ "type": "offer.expired", "offer_id": "..." }
{ "type": "booking.update","booking_id": "...", "status": "on_the_way" }
{ "type": "cleaner.ping",  "booking_id": "...", "lat": 41.32, "lng": 69.24 }
{ "type": "chat.message",  "booking_id": "...", "from": "...", "body": "..." }
```

Client → server:

```jsonc
{ "type": "chat.send",   "booking_id": "...", "body": "On my way" }
{ "type": "ping",        "ts": 1735660000 }
```

## Errors

Uniform shape:

```json
{ "error": { "code": "booking_too_late", "message": "Cancelation window passed" } }
```

Common codes: `unauthorized`, `forbidden`, `not_found`, `validation_error`,
`payment_required`, `cleaner_unavailable`, `rate_limited`.
