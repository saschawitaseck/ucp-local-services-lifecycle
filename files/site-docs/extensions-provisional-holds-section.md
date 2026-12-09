## Provisional Holds Extension (draft)

**Capability:** `dev.usp-protocol.services.provisional_holds` (extends `dev.usp-protocol.services.availability`)

A draft for services held for days or weeks before they are booked, such as a
wedding or event venue holding a date while the buyer visits, signs and pays the
deposit. Normative text: specification Section 11.5. The capability name and
new members are proposals.

It reuses what USP already has: the waitlist (`position` is the second hold's
rank, `offer_expires_at` the promoted buyer's deadline), hold conversion
unchanged, and a `before_confirmation` signature task plus `deposit_required`
for what turns a hold into a booking. It adds three rules:

| Rule | What changes |
|---|---|
| Provisional hold | Requested with `"provisional": true`. The 5 to 10 minute TTL recommendation does not apply; `expires_at` is bounded by the published `max_duration`. A refusal is `provisional_hold_not_offered`, never a silent short hold. |
| Promotion | When the hold expires or is released, position 1 is offered the slot. Accepting a provisional entry creates a provisional hold, not a booking. |
| Challenge rule | Published as `none` or `ask_holder` with a `response_window`, frozen on the hold at creation. A challenge shortens the hold to exactly the window, never further. |

The queue is released when the booking is `confirmed`, not when the hold
converts. Durations use hours only (`PT504H`, not `P21D`) so expiry has one
answer across a daylight-saving change. Nine `ph-flow-*` vectors under
`tests/vectors/flow/` pin these cases with their wrong answers; all durations in
them are example values.

---

