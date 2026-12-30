# Provisional holds for USP: long date holds for local businesses, built from parts USP already has

A personal draft by Sascha Witaseck, not affiliated with Wix, the USP
governing body or the UCP project. The name comes from UCP's Local
Services discussions, where this work started; the patch itself targets
Wix's USP. It holds a draft extension (new §11.5) and nine `flow` vectors for the
[Universal Scheduling Protocol](https://github.com/wix/universal-scheduling-protocol),
as a patch on commit `c941ac7`. The repository's own checker passes on the
patched tree, unmodified.

## The problem

USP's hold is a short lease. `specification.md:2447` (at `c941ac7`), in the §4.2
Hold table:

> `expires_at` | ... After this time, the hold is automatically released. Businesses **SHOULD** set hold TTL between 5 and 10 minutes.

The same recommendation appears in §10.1.2 (`specification.md:9031`) and in
`schemas/availability.json:107`.

That suits a haircut, but not every local business. A wedding or event venue,
for example, holds a date for days or weeks while the buyer visits, reads the
agreement and pays the deposit. A second buyer who wants the same date queues
behind the first. When a ready buyer appears, the business may ask the first
holder to decide within a stated time. None of this can be expressed today, so an agent either books
outright or says nothing.

The UCP Local Services charter names this area for Phase 2:
"Reservation and rental verticals", with acceptance vectors for "reservation and
rental resource conflicts" and "waitlist position, offer expiry, and promotion"
([ucp#922](https://github.com/Universal-Commerce-Protocol/ucp/issues/922)).
The charter calls USP "a strong initial starting point". I first sketched this case
in [ucp discussion #1198](https://github.com/Universal-Commerce-Protocol/ucp/discussions/1198).

## Most of it already exists (a correction to my own sketch)

Writing the vectors showed that most of my #1198 sketch duplicates parts USP
already has:

| #1198 sketch | Already in USP at `c941ac7` | Here |
|---|---|---|
| `rank` (1 = holder, 2+ = waiting) | `WaitlistEntry.position`, 1-based (§11.1.1, `specification.md:9887`) | **dropped**; position 1 is the next buyer in line, and the holder is not an entry |
| promote rank 2 on expiry, with a fresh deadline | waitlist offer: `offered`, `offered_slot`, `offer_expires_at` (§11.1.1-11.1.2) | reused |
| `convert_requires: signed_agreement, deposit` | a `before_confirmation` booking-question set with an `external_task` of `task_type: signature` (§11.4.3, `:10668`), plus `payment_timing: deposit_required` (§3.9) | **dropped** |
| `on_expiry: release` | §4.2 expiry, and the §4.2.1 conversion failure matrix | reused, unchanged |
| `kind: provisional` | nothing | kept, as `"provisional": true` |
| `on_competing_request: ask_holder` within N hours | nothing | kept, as the published `challenge` rule |
| `extensions_allowed` | nothing | dropped; listed as an open question |

## The delta

1. **Provisional hold.** The platform requests one with `"provisional": true`.
   The 5 to 10 minute recommendation does not apply. `expires_at` is bounded by
   a published `max_duration` from the creation instant. A business that
   refuses returns `provisional_hold_not_offered` and creates no hold. It never
   substitutes a 10-minute hold.
2. **Promotion yields a hold, not a booking.** §11.1.3 says Accept Offer
   "**MUST** atomically create a booking" (`specification.md:9954`). For a
   provisional waitlist entry, accepting instead creates a fresh provisional
   hold. The promoted buyer has not signed or paid anything yet.
3. **A published challenge rule.** It is `none`, or `ask_holder` with a
   `response_window`, and it is copied onto the hold when the hold is created.
   A challenge moves `expires_at` to exactly `challenged_at` plus the window,
   never earlier and never later. What prompts a challenge stays the business's
   decision.

Two details came out of writing the vectors:

- **The queue is released when the booking is confirmed, not when the hold
  converts.** Converting creates a booking in `requires_action` while the
  deposit is pending. If the queue were dropped at that point and the deposit
  then failed (`payment_expired`), the date would sit empty
  (`ph-flow-queue-released-on-confirmation`).
- **Durations use hours only** (`PT504H`, not `P21D`). Across a daylight-saving
  change, "21 days" can mean 504 hours or 21 calendar days, because USP
  has no time-zone field that settles which. The published `expires_at` is
  authoritative, and platforms never recompute it
  (`ph-flow-dst-between-hold-and-event`).

The patch adds one new outcome code, in the extension's own table (§11.5.7). It
does not touch the §9.4.2 table, the schemas, the bindings or the checker.

The capability is named `dev.usp-protocol.services.provisional_holds` because
the patch targets USP itself. Under §2.5 that namespace belongs to the USP
governing body, so the name is a proposal to them and should not be deployed
before they accept it.

## Run it in 60 seconds

```bash
git clone https://github.com/saschawitaseck/ucp-local-services-lifecycle && cd ucp-local-services-lifecycle
git clone https://github.com/wix/universal-scheduling-protocol usp && cd usp
git checkout c941ac7 && git apply ../venue-holds.patch
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt && python tools/usp_check.py vectors
```

Expected: `vectors: ok (0 known issue(s))`, exit code 0. The captured run is in
[`usp_check-output.txt`](usp_check-output.txt). The other CI steps also pass on
the patched tree, as they do on `c941ac7`: `schemas`, `refs`, `coherence`,
`npm run build` and `authority`
([`other-ci-steps.txt`](other-ci-steps.txt)). The `authority` step needs the
built site, so run `npm run build` first.

The checker does exercise the new vectors. In
[`negative-controls.txt`](negative-controls.txt), each of these breaks it:
removing one vector's citation, a 409 on a business outcome, and a code outside
the tables it reads.

## Files

| Path | What |
|---|---|
| `venue-holds.patch` | `git diff` against `c941ac7`: `specification.md` (new §11.5, a TOC line, one-sentence pointers in §4.2, §9.4.2, §10.1.2 and §11.1.3), `site-docs/extensions.md`, 9 new vectors |
| `files/` | The same new content as plain files |
| `generator/gen_vectors.py` | Generates the vectors' timestamps from UTC instants and asserts each one, including the DST cases. Not part of the patch |

The vectors:

| Vector | Pins down |
|---|---|
| `ph-flow-provisional-hold-granted` | A two-week hold on a `rental` date and on 40 of 120 `reservation` seats, bounded by `max_duration` |
| `ph-flow-provisional-hold-not-offered` | A refusal creates no hold, and never a silent 10-minute one |
| `ph-flow-lease-on-provisional-date` | An overlapping hold gets `slot_unavailable`; a non-overlapping morning slot is unaffected |
| `ph-flow-second-hold-position` | Waitlist `position` is the second hold's rank |
| `ph-flow-promotion-yields-hold` | On expiry or release, position 1 is offered; accepting yields a hold, not a booking; a late accept gets `offer_expired` |
| `ph-flow-challenge-deadline` | The window is never shortened further or extended; the rule is frozen at creation; at most one challenge |
| `ph-flow-convert-after-expiry` | No grace period: `hold_expired`, or `slot_unavailable` once position 1 holds the offer |
| `ph-flow-queue-released-on-confirmation` | The queue survives until `confirmed`, and is promoted if the deposit fails |
| `ph-flow-dst-between-hold-and-event` | A 336-hour hold across 14 March 2027 ends at 13:00 local, not 12:00; a 48-hour window is not 47 |

## One thing I noticed in the checker (not changed here)

For a vector's top-level `outcome_code`, `tools/usp_check.py` reads codes only
from §9.4.2 and §11.4.9 (`tools/usp_check.py:814-815`). §9.4.2 also points to
the waitlist's own codes in §11.1.6, but a vector cannot use `offer_expired` as
its `outcome_code` (negative control 3). The same applies to the new §11.5.7
code. These vectors therefore assert both codes inside `then.messages`, and say
so in their `notes`. Adding the §11.1.6 and §11.5.7 windows to that tuple would
let the checker verify them. This is related to the code-family point in
[usp#48](https://github.com/wix/universal-scheduling-protocol/issues/48).

## Status

A personal draft by Sascha Witaseck for discussion, not affiliated with Wix, the USP governing body or the UCP project. Last checker run: 9 Dec 2026, on `c941ac7` with the patch applied, `vectors: ok (0 known issue(s))` ([`usp_check-output.txt`](usp_check-output.txt)). The capability name `dev.usp-protocol.services.provisional_holds` is a proposal to the USP governing body.

## Out of scope

- How the holder's platform learns about a challenge. USP has no hold event and
  no hold read operation, so this is open question 1 in §11.5.8.
- Extending a hold; consecutive provisional holds by the same buyer on one date
  (the §10.1.2 backoff applies, but there is no limit yet); buyer identity and
  consent for long holds; cancellation and deposit policy after confirmation.
- Schema `$defs` and OpenAPI/OpenRPC overlays for the new members. They follow
  once the text and names are agreed.
- A `CHANGE_LOG.md` entry. The repository asks for one with the committer's
  identity, so it is added when a PR is opened, not in this draft.
- Product behaviour. The vectors encode protocol outcomes only. Every name, date
  and amount is fictional. Every duration (`PT504H`, `PT48H`, the 72-hour offer
  window, the 336-hour DST hold) is an example value, not a recommendation.

## Licence

Apache-2.0, the same as USP. The patch modifies Apache-2.0 files in that
repository, and the new files are offered under the same licence.

Made by Sascha Witaseck, who is building [Carver](https://meetcarver.com), the all-in-one platform local businesses run on, starting with wedding venues.
