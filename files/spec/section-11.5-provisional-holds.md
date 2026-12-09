### 11.5 Provisional Holds Extension

**Capability:** `dev.usp-protocol.services.provisional_holds` (extends `dev.usp-protocol.services.availability`)

**Status:** draft for discussion. The capability name and the new members below
are proposals; schemas and binding overlays follow once the text is agreed
([Section 11.5.8](#1158-out-of-scope-and-open-questions)).

Some services are held for days or weeks before they are booked. A local business such as a wedding or
event venue typically holds a date while the buyer visits, reads the agreement
and pays the deposit. A second buyer who wants the same date queues behind the
first, and the business may ask the first holder to decide when a ready buyer
appears. A [Section 4.2](#42-hold) hold cannot say this: its TTL **SHOULD** be
5 to 10 minutes.

This extension is built almost entirely from parts USP already has. The queue
is the waitlist ([Section 11.1](#111-waitlist-extension)): `position` is the
holder's rank and `offer_expires_at` is the promoted buyer's deadline.
Conversion is [Section 4.2.1](#421-hold-conversion), unchanged. A signed
agreement and a deposit are a `before_confirmation` booking-question set with an
`external_task` of `task_type: "signature"`
([Section 11.4.3](#1143-question-set-definitions)) and `payment_timing:
"deposit_required"` ([Section 3.9](#39-service-policies)). What the extension adds is
three rules:

1. a **provisional hold** whose lifetime is bounded by a published maximum
   instead of the 5 to 10 minute TTL;
2. accepting a waitlist offer for a provisionally held slot creates a
   provisional hold, **not** a booking;
3. a **challenge rule**, published before any hold is taken, for shortening a
   provisional hold when the business asks the holder to decide.

Every duration in this section's examples and vectors is an example value. The
extension fixes none.

#### 11.5.1 Capability Declaration

The business declares the extension in its profile, next to an availability
capability that advertises `"holds": true`:

```json
"dev.usp-protocol.services.provisional_holds": [
  {
    "version": "2026-08-20",
    "max_duration": "PT504H",
    "challenge": { "action": "ask_holder", "response_window": "PT48H" }
  }
]
```

| Member                       | Type   | Required | Description |
|------------------------------|--------|----------|-------------|
| `max_duration`               | string | **Yes**  | ISO 8601 duration. Upper bound on the lifetime of any provisional hold, measured from the instant the hold is created. |
| `challenge.action`           | string | **Yes**  | `none` or `ask_holder` ([Section 11.5.5](#1155-challenge-rule)). |
| `challenge.response_window`  | string | Conditional | ISO 8601 duration. **REQUIRED** when `challenge.action` is `ask_holder`; **MUST NOT** be present otherwise. |

`max_duration` and `response_window` **MUST** use only the hour, minute and
second designators (for example `PT504H`, not `P21D`), so that adding them to an
instant has exactly one answer across a daylight-saving transition
([Section 1.1](#11-conventions)).

A business that does not advertise `"holds": true` **MUST NOT** advertise this
extension. The codes in [Section 11.5.7](#1157-error-codes) require it; a
business that does not have it in the negotiated intersection **MUST NOT**
emit them.

#### 11.5.2 Provisional Hold

A platform requests a provisional hold by adding `"provisional": true` to the
Hold Slot request ([Section 4.3.2](#432-hold-slot---post-availabilityholds)).
A platform **MUST NOT** send `provisional` unless this extension is in the
negotiated intersection.

When the business grants it, the returned Hold carries:

| Member          | Type    | Description |
|-----------------|---------|-------------|
| `provisional`   | boolean | `true`. A hold without it is an ordinary [Section 4.2](#42-hold) hold. |
| `challenge`     | object  | The business's `challenge` rule as published when the hold was created ([Section 11.5.5](#1155-challenge-rule)). |
| `challenged_at` | string  | RFC 3339. Present once the hold has been challenged. |

Rules:

- **TTL.** The 5 to 10 minute TTL recommendation in [Section 4.2](#42-hold) and
  [Section 10.1.2](#1012-hold-abuse-prevention) does not apply to a provisional
  hold. Instead, `expires_at` **MUST NOT** be later than the creation instant
  plus `max_duration`. The business picks the value; platforms **MUST** treat
  the published `expires_at` as authoritative and **MUST NOT** recompute it from
  `max_duration`.
- **No silent downgrade.** A business that will not grant a provisional hold
  for the requested slot **MUST** reject the request with
  `provisional_hold_not_offered` and **MUST NOT** create any hold. It **MUST
  NOT** return an ordinary short hold in place of the provisional one. The
  platform may then request an ordinary hold.
- **No silent extension.** This draft defines no way to extend a provisional
  hold. A business **MUST NOT** move `expires_at` later.
- **Everything else is [Section 4.2](#42-hold).** Concurrency, capacity
  accounting and conversion apply unchanged, including the failure matrix in
  [Section 4.2.1](#421-hold-conversion). The other safeguards of
  [Section 10.1.2](#1012-hold-abuse-prevention) still apply.

See [`ph-flow-provisional-hold-granted`](tests/vectors/flow/ph-flow-provisional-hold-granted.json)
and [`ph-flow-provisional-hold-not-offered`](tests/vectors/flow/ph-flow-provisional-hold-not-offered.json).

#### 11.5.3 Conflicts

A provisional hold is a hold. For a `rental` service, a hold on the same
resource that overlaps it in time **MUST** be rejected with `slot_unavailable`,
exactly as in [Section 4.2](#42-hold). A hold that does not overlap it is
unaffected, because the conflict window is the slot, not the calendar day. For
a `reservation` service, the provisional hold's `spots` leave
`capacity.remaining` when it is created and return on expiry or release.

A business **MUST NOT** return a `rental` slot whose resource is provisionally
held as `available` or `limited`. When the waitlist extension is negotiated it
**SHOULD** return the slot as `waitlist`, so a second buyer can queue
([Section 11.5.4](#1154-second-holds-through-the-waitlist)). For this purpose a
provisionally held slot counts as fully booked.

See [`ph-flow-lease-on-provisional-date`](tests/vectors/flow/ph-flow-lease-on-provisional-date.json).

#### 11.5.4 Second Holds Through the Waitlist

A second buyer queues for a provisionally held slot with Join Waitlist
([Section 11.1.3](#1113-operations)), passing the `slot_id` and
`"provisional": true`. The business echoes `provisional: true` on the
WaitlistEntry. The holder is not a waitlist entry: `position` 1 is the next
buyer in line.

- **Promotion.** When the provisional hold expires or is released without
  converting, the business **MUST** offer the slot to the eligible entry with the
  lowest `position`: status `offered`, with `offered_slot` and
  `offer_expires_at`. One queue order applies to every entry; an entry's
  `provisional` member decides only what accepting creates. Until the offer is
  accepted, declined or expires, the business **MUST NOT** let any other hold or
  booking take the offered capacity. Once the offer is accepted, the remaining
  entries move up, and the business **SHOULD** send `waitlist.position_changed`
  ([Section 11.1.5](#1115-webhooks)).
- **Accept creates a hold, not a booking.** For an entry with
  `provisional: true`, Accept Offer **MUST** atomically create a provisional
  hold for the offered slot instead of the booking that
  [Section 11.1.3](#1113-operations) requires; for any other entry, Section
  11.1.3 applies unchanged. The response is `{ entry, hold, messages? }`, with
  the entry `accepted` and no `booking` member. The new hold's `expires_at` is
  bounded by `max_duration` from the accept instant, and it converts through
  [Section 4.2.1](#421-hold-conversion) like any other hold.
- **Late accept.** An accept after `offer_expires_at` **MUST** be rejected with
  `offer_expired` ([Section 11.1.6](#1116-error-codes)), creating no hold.

See [`ph-flow-second-hold-position`](tests/vectors/flow/ph-flow-second-hold-position.json)
and [`ph-flow-promotion-yields-hold`](tests/vectors/flow/ph-flow-promotion-yields-hold.json).

#### 11.5.5 Challenge Rule

The business publishes how it treats a provisional hold when it asks the holder
to decide early. The rule in force when a hold is created is copied onto the
hold as `challenge`. A later change to the profile **MUST NOT** apply to holds
that already exist.

- `none`: the business **MUST NOT** shorten the hold.
- `ask_holder`: the business **MAY** challenge an active provisional hold once.
  It sets `challenged_at` and moves `expires_at` to `challenged_at` plus
  `response_window`, if that instant is earlier than the current `expires_at`.
  Otherwise `expires_at` is unchanged. The business **MUST NOT** set an
  `expires_at` earlier than `challenged_at` plus `response_window`.

What prompts a challenge is the business's decision and is outside this
protocol. What a challenge does to the hold is defined above, so the platform
can show the buyer the rule before the hold is taken. A holder who converts
before the new `expires_at` converts normally.

See [`ph-flow-challenge-deadline`](tests/vectors/flow/ph-flow-challenge-deadline.json).

#### 11.5.6 Conversion and Release

- **After expiry.** A provisional hold converted after its `expires_at` follows
  the [Section 4.2.1](#421-hold-conversion) failure matrix unchanged:
  `hold_expired` if the slot is still bookable by this buyer, and
  `slot_unavailable` if it has been offered to, held by or booked for someone
  else. A long TTL does not earn a grace period.
- **Queue release on confirmation.** Converting creates a booking that may still
  wait for a signature or a deposit (`requires_action`). Provisional entries for
  the slot stay `waiting` until that booking reaches `confirmed`. Then the
  business **MUST** move every provisional entry the slot can no longer serve
  to `removed`. A Get Entry for such an entry **MUST** carry a `slot_unavailable`
  message with `type: "warning"`. If the booking is canceled before it is
  confirmed, for example with `payment_expired`, the slot is promoted as in
  [Section 11.5.4](#1154-second-holds-through-the-waitlist).

See [`ph-flow-convert-after-expiry`](tests/vectors/flow/ph-flow-convert-after-expiry.json),
[`ph-flow-queue-released-on-confirmation`](tests/vectors/flow/ph-flow-queue-released-on-confirmation.json)
and [`ph-flow-dst-between-hold-and-event`](tests/vectors/flow/ph-flow-dst-between-hold-and-event.json).

#### 11.5.7 Error Codes

These codes require the `dev.usp-protocol.services.provisional_holds`
capability. They are carried as `messages[]` entries with HTTP 200, like every
business outcome ([Section 9.4.2](#942-business-outcome-codes)).

| USP Error Code                 | Description                                                         | Applicable Operations | Severity      |
|--------------------------------|---------------------------------------------------------------------|-----------------------|---------------|
| `provisional_hold_not_offered` | The business does not grant a provisional hold for this slot. No hold was created. | Hold Slot | `recoverable` |

#### 11.5.8 Out of Scope and Open Questions

- **Telling the holder about a challenge.** USP has no hold event and no hold
  read operation, so this draft does not say how the holder's platform learns
  the new `expires_at`. The response window is counted from `challenged_at`.
- **Extending a provisional hold.** Not defined; `expires_at` never moves later.
- **Consecutive provisional holds.** A buyer whose provisional hold lapsed can
  request a new one on the same slot. The backoff for repeated hold-and-release
  in [Section 10.1.2](#1012-hold-abuse-prevention) applies, but whether a business
  may or must refuse consecutive provisional holds by the same buyer on one slot
  is open. Without such a rule, `max_duration` bounds a single hold, not a
  buyer's total time on a date.
- **Buyer identity and consent** for a hold that blocks a date for weeks. The
  Hold Slot request carries no buyer today.
- **Schemas and bindings.** `provisional`, `challenge` and `challenged_at` on
  `Hold`, `provisional` on the Hold Slot request and on `WaitlistEntry`, the
  capability entry, and the OpenAPI and OpenRPC overlays.
- **Cancellation and deposit policy after confirmation.** Not touched here.

#### 11.5.9 Conformance Vectors

All the vectors are `flow` vectors of `rental` or `reservation` services, with
lead times of months and fictional data. Each one records the plausible wrong
answers.

| Vector | What it pins down |
|---|---|
| [`ph-flow-provisional-hold-granted`](tests/vectors/flow/ph-flow-provisional-hold-granted.json) | A hold that lasts days, bounded by `max_duration`, for a `rental` date and for `reservation` capacity. |
| [`ph-flow-provisional-hold-not-offered`](tests/vectors/flow/ph-flow-provisional-hold-not-offered.json) | A refusal creates no hold. It is never downgraded silently to a 10-minute hold. |
| [`ph-flow-lease-on-provisional-date`](tests/vectors/flow/ph-flow-lease-on-provisional-date.json) | An ordinary hold that overlaps a provisional hold gets `slot_unavailable`; one that does not overlap it is unaffected. |
| [`ph-flow-second-hold-position`](tests/vectors/flow/ph-flow-second-hold-position.json) | Waitlist `position` is the second hold's rank. The holder is not position 1. |
| [`ph-flow-promotion-yields-hold`](tests/vectors/flow/ph-flow-promotion-yields-hold.json) | On expiry or release, position 1 is offered. Accepting yields a fresh provisional hold, not a booking. |
| [`ph-flow-challenge-deadline`](tests/vectors/flow/ph-flow-challenge-deadline.json) | `ask_holder` shortens the hold to exactly the response window, never further and never longer. The rule is frozen at creation. |
| [`ph-flow-convert-after-expiry`](tests/vectors/flow/ph-flow-convert-after-expiry.json) | Weeks of hold earn no grace period: `hold_expired`, or `slot_unavailable` once position 1 has the offer. |
| [`ph-flow-queue-released-on-confirmation`](tests/vectors/flow/ph-flow-queue-released-on-confirmation.json) | The queue is released when the booking is confirmed, not when the hold converts. |
| [`ph-flow-dst-between-hold-and-event`](tests/vectors/flow/ph-flow-dst-between-hold-and-event.json) | Expiry and response window across a DST change are instant arithmetic, and the published `expires_at` wins. |

Codes from this section and from [Section 11.1.6](#1116-error-codes) are asserted
inside `then`, not as a top-level `outcome_code`. `tools/usp_check.py vectors`
accepts a top-level `outcome_code` only from [Section 9.4.2](#942-business-outcome-codes)
and [Section 11.4.9](#1149-error-codes).
