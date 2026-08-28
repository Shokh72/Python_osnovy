# Pricing — Worked Examples

The customer always sees the full breakdown. Every line is computed by
`backend/app/pricing.py::quote()` so what's documented here is what the
mobile app renders.

## Rate card (USD)

| Service          | Base   | Per room |
|------------------|-------:|---------:|
| Standard         | $20.00 |   $7.00  |
| Deep             | $40.00 |  $12.00  |
| Office           | $35.00 |   $9.00  |
| Post-renovation  | $60.00 |  $15.00  |

Bathroom: **$5.00 each** · Area: **$0.10 / m²** · Surge cap: **1.6×**

Extras: windows $8 · fridge inside $5 · oven inside $6 · ironing 1h $10 · balcony $7

## Example 1 — Standard, 2BR / 60 m²

```
Base                    $20.00
Rooms × 2               $14.00
Bathrooms × 1            $5.00
Area 60 m²               $6.00
─────────────────────────────
Subtotal                $45.00
─────────────────────────────
Total                   $45.00
```

## Example 2 — Standard, 2BR with extras + promo

```
Base                    $20.00
Rooms × 2               $14.00
Bathrooms × 1            $5.00
Area 60 m²               $6.00
Extra: fridge inside     $5.00
─────────────────────────────
Subtotal                $50.00
Promo SPRING10 (10%)    −$5.00
─────────────────────────────
Total                   $45.00
```

## Example 3 — Deep clean, 3BR / 90 m², surge 1.3×

```
Base                    $40.00
Rooms × 3               $36.00
Bathrooms × 2           $10.00
Area 90 m²               $9.00
─────────────────────────────
Subtotal                $95.00
Surge × 1.3              (apply)
─────────────────────────────
Total                  $123.50
```

Surge is shown explicitly — no hidden multiplier. Customers can wait for
demand to drop and the same booking re-quotes at 1.0×.
