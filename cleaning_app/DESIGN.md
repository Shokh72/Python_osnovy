# CleanGo — On-Demand Cleaning Services App

A full design specification for a mobile platform that connects customers
with professional cleaners in real time, modeled after ride-hailing apps
like Yandex Go and Uber.

---

## 1. Product Vision

**Tagline:** *"Your home, sparkling — in one tap."*

**Goal.** Build a fast, trustworthy, two-sided marketplace where:
- **Customers** book a verified cleaner in under 60 seconds.
- **Cleaners** receive a steady stream of nearby jobs and transparent pay.

**Success metrics (North Star):**
- Time from app open to booking confirmation **< 90s**.
- Cleaner acceptance rate **> 85%** within 30s of dispatch.
- Customer rating average **≥ 4.7 / 5**.
- Repeat-booking rate **> 40%** at 60 days.

---

## 2. User Roles

| Role        | Primary goals                                              |
|-------------|------------------------------------------------------------|
| Customer    | Find a trustworthy cleaner quickly, transparent pricing, track arrival, pay securely. |
| Cleaner     | Earn money, find jobs nearby, navigate easily, build reputation. |
| Admin (web) | Verify cleaners, resolve disputes, monitor metrics, manage promos. |

---

## 3. Customer Journey

```
Onboard  →  Select service  →  Configure (rooms, date)  →  See price
   │                                                          │
   ▼                                                          ▼
Pick payment ─────► Confirm booking ─────► Match cleaner ─────► Track
                                                                │
                                                                ▼
                                                       Cleaner arrives
                                                                │
                                                                ▼
                                                       Job in progress
                                                                │
                                                                ▼
                                                  Pay → Rate → Rebook
```

### 3.1 Customer Features

- **Onboarding & auth**: phone OTP, email/password, Google/Apple sign-in.
- **Home / map**: live map of cleaners within 5 km, search bar, address picker.
- **Service selection**:
  - Standard cleaning
  - Deep cleaning
  - Office cleaning
  - Post-renovation cleaning
  - Window / appliance add-ons
- **Booking modes**: *Now* (ASAP) or *Schedule* (date/time picker, recurring).
- **Pricing calculator**: transparent breakdown
  `base + (rooms × room_rate) + (m² × area_rate) + extras − discount`.
- **Real-time tracking**: cleaner's marker on map, ETA, status timeline.
- **Chat & call**: in-app messaging, masked phone calls (Twilio-style).
- **Payments**: card (Stripe), wallet (Apple/Google Pay), cash, in-app balance.
- **Ratings & reviews**: 5-star + tags (*friendly*, *thorough*, *on time*).
- **History & rebook**: past orders, one-tap rebook with same cleaner.

---

## 4. Cleaner Journey

```
Apply → Submit ID/docs → Verified → Online toggle → Receive offer
                                                       │
                                                       ▼
                                              Accept / Reject
                                                       │
                                                       ▼
                                          Navigate → Arrive → Start
                                                                  │
                                                                  ▼
                                                       Complete → Earnings
```

### 4.1 Cleaner Features

- **Profile**: photo, bio, languages, services offered, equipment owned.
- **Verification**: government ID, selfie liveness check, optional certificates.
- **Job feed**: incoming offers with location, payout, distance, ETA.
- **Accept / reject**: 30-second timer per offer; auto-reject after timeout.
- **Navigation**: deep-link to Google/Apple Maps with one tap.
- **Earnings dashboard**: today / this week / this month + payout schedule.
- **Availability toggle**: online / offline / break.
- **Push notifications**: new offers, messages, payout confirmations.

---

## 5. Information Architecture

```
┌────────────────────────── Bottom Tab Bar ──────────────────────────┐
│   Home (map)   │   Orders   │   Messages   │   Profile             │
└────────────────────────────────────────────────────────────────────┘
```

**Customer screens:** Home/Map · Service · Configure · Price/Confirm ·
Tracking · Chat · Rate · History · Profile · Wallet · Promo.

**Cleaner screens:** Dashboard · Job offer · Active job · Earnings ·
Schedule · Profile · Documents · Support.

---

## 6. UI / UX Direction

| Aspect       | Decision                                                       |
|--------------|----------------------------------------------------------------|
| Style        | Minimal, generous whitespace, large typography                 |
| Primary      | `#2F8DFF` (soft blue)                                          |
| Accent       | `#34C77A` (fresh green)                                        |
| Surface      | `#FFFFFF`, secondary `#F5F7FA`                                 |
| Text         | `#0E1726` primary, `#6B7280` secondary                         |
| Typography   | Inter / SF Pro, 17pt body, 28pt H1                             |
| Corners      | 16 px on cards, 999 px on primary buttons (pill)               |
| Iconography  | Outlined, 24 px stroke                                         |
| Motion       | 200 ms ease-out, map-camera animation on dispatch              |
| Map          | Mapbox / Yandex Maps, custom cleaner pins                      |
| CTAs         | Single floating primary button on bottom (Book Now / Pay)      |
| Accessibility| WCAG AA contrast, dynamic type, VoiceOver labels               |

See [`wireframes/`](./wireframes/) for ASCII wireframes of the 8 key screens.

---

## 7. Technical Architecture

```
                         ┌──────────────────────┐
   ┌────────────┐        │   API Gateway        │        ┌────────────┐
   │ iOS app    │ ─HTTPS─►   (FastAPI / NGINX)  │ ◄─WS── │ Cleaner app│
   │ Android    │        └──────────┬───────────┘        │ (Flutter)  │
   └────────────┘                   │                    └────────────┘
                                    ▼
              ┌────────────────────────────────────────────┐
              │  Services (FastAPI microservices)          │
              │  • Auth      • Booking    • Dispatch       │
              │  • Pricing   • Payments   • Chat           │
              │  • Tracking  • Reviews    • Notifications  │
              └────────┬─────────┬─────────┬───────────────┘
                       │         │         │
                  ┌────▼───┐ ┌──▼────┐ ┌──▼─────┐
                  │Postgres│ │ Redis │ │ Kafka  │
                  └────────┘ └───────┘ └────────┘
                       │
              ┌────────┴─────────┐
              │  External: Stripe, Twilio, FCM/APNs,
              │  Mapbox, S3, Sumsub (KYC)
              └──────────────────────────────────
```

**Stack choices:**

- **Mobile**: Flutter (one codebase, near-native feel) or React Native.
- **Backend**: Python 3.12 + FastAPI, async SQLAlchemy, Pydantic v2.
- **DB**: PostgreSQL with PostGIS (geo queries: *find cleaners within radius*).
- **Cache / pub-sub**: Redis (ETA cache, chat presence, dispatch queue).
- **Streaming**: Kafka for location pings, audit log.
- **Realtime**: WebSockets for tracking + chat; FCM/APNs for push.
- **Payments**: Stripe Connect (split payouts, escrow).
- **KYC**: Sumsub or Onfido for cleaner verification.
- **Observability**: OpenTelemetry → Grafana / Loki / Tempo.
- **Infra**: Kubernetes, autoscaling, multi-AZ.

### 7.1 Dispatch algorithm (overview)

1. Customer creates booking with `pickup_lat/lng` and `service_type`.
2. Service queries PostGIS:
   `SELECT * FROM cleaners WHERE ST_DWithin(location, :pt, 5000) AND online=true`.
3. Score candidates: `score = 0.5·rating + 0.3·proximity + 0.2·acceptance_rate`.
4. Push offer to top candidate via WebSocket; 30-second timer.
5. On reject/timeout, fall through to next candidate.
6. Once accepted, cleaner location streams to customer at 2 Hz.

### 7.2 Pricing formula

```
price = base[service_type]
      + rooms      × room_rate[service_type]
      + bathrooms  × bath_rate
      + extras_sum
      − promo_discount
      × surge_multiplier(zone, time)
```

Surge `1.0–1.6×`, capped and shown explicitly to the user.

### 7.3 Security

- TLS 1.3 everywhere, HSTS, certificate pinning on mobile.
- Auth: JWT access (15 min) + refresh (30 d) with rotation.
- Phone OTP rate-limited; lockout after 5 failures / 15 min.
- PII encrypted at rest (KMS-backed column encryption).
- PCI: never touch card data; Stripe Elements / Apple Pay tokens only.
- RBAC: `customer`, `cleaner`, `admin`, `support`.

---

## 8. Data Model (high level)

```
users(id, role, phone, email, name, photo_url, created_at)
cleaner_profiles(user_id, bio, services[], rating, jobs_done, status, location)
addresses(id, user_id, label, lat, lng, line1, city)
bookings(id, customer_id, cleaner_id, address_id, service_type,
         scheduled_at, status, price_cents, currency, created_at)
booking_items(booking_id, kind, qty, unit_price_cents)
payments(id, booking_id, method, status, stripe_intent_id, amount_cents)
reviews(id, booking_id, rating, tags[], comment, created_at)
messages(id, booking_id, sender_id, body, sent_at)
location_pings(cleaner_id, ts, lat, lng)            -- partitioned by day
promos(code, kind, value, expires_at, usage_limit)
```

See `backend/app/models.py` for the executable equivalent.

---

## 9. Optional / Roadmap

- **Subscriptions**: weekly/biweekly/monthly with locked-in pricing.
- **AI recommendations**: predict next cleaning date from history + apt size.
- **Promo / referral**: shareable codes, double-sided rewards.
- **Multi-language**: i18n via ICU MessageFormat; launch with EN/RU/UZ/KZ.
- **Eco mode**: filter cleaners using eco-friendly products.
- **Insurance**: per-booking damage coverage purchased at checkout.

---

## 10. Project Layout

```
cleaning_app/
├── DESIGN.md              ← this document
├── docs/
│   ├── api.md             ← REST + WebSocket contract
│   └── pricing.md         ← worked pricing examples
├── wireframes/            ← ASCII wireframes of key screens
└── backend/
    └── app/
        ├── main.py        ← FastAPI entrypoint
        ├── models.py      ← Pydantic + ORM models
        ├── pricing.py     ← pricing engine
        ├── dispatch.py    ← matching algorithm
        └── routers/       ← auth, bookings, cleaners, payments
```

---

## 11. Out of Scope (v1)

- Cleaner-to-cleaner team jobs.
- Marketplace for cleaning supplies.
- Web booking experience (mobile-first launch).
- B2B contracts portal.
