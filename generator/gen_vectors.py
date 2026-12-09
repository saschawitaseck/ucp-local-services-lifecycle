"""Generate the ph-flow-* vectors. Every timestamp is computed from instants and
asserted, so the published arithmetic is checked rather than typed by hand.
Run: python -I gen_vectors.py <usp-tree>
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
OUT = Path(sys.argv[1]) / "tests" / "vectors" / "flow"


def ny(y, mo, d, h, mi=0):
    # Local wall time -> UTC instant. All arithmetic below is on UTC instants:
    # Python adds timedeltas to a zone-aware datetime on the wall clock, which
    # is exactly the error ph-flow-dst-between-hold-and-event exists to catch.
    return datetime(y, mo, d, h, mi, tzinfo=NY).astimezone(timezone.utc)


def ts(dt):
    """RFC 3339 with the America/New_York offset in force at that instant."""
    local = dt.astimezone(NY)
    off = local.utcoffset()
    sign = "-" if off < timedelta(0) else "+"
    off = abs(off)
    return local.strftime("%Y-%m-%dT%H:%M:%S") + f"{sign}{off.seconds // 3600:02d}:{(off.seconds % 3600) // 60:02d}"


def z(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


H = lambda n: timedelta(hours=n)  # noqa: E731

# Example values only. The extension fixes no duration.
MAX = "PT504H"
MAX_TD = H(504)
WINDOW = "PT48H"
WINDOW_TD = H(48)
OFFER_TD = H(72)  # example offer window chosen by the business, not published

PROFILE = {
    "dev.usp-protocol.services.availability": [{"version": "2026-08-20", "holds": True}],
    "dev.usp-protocol.services.waitlist": [{"version": "2026-08-20"}],
    "dev.usp-protocol.services.provisional_holds": [{
        "version": "2026-08-20",
        "max_duration": MAX,
        "challenge": {"action": "ask_holder", "response_window": WINDOW},
    }],
}
EXAMPLE_NOTE = ("All durations here (max_duration PT504H, response_window PT48H, a 72-hour offer "
                "window) are example values; the extension fixes none. All names, ids and data are fictional.")

HALL = {
    "id": "svc_example_hall_evening",
    "type": "rental",
    "requires_payment": True,
    "payment_timing": "deposit_required",
    "confirmation_mode": "auto",
}
RESOURCE = {"id": "res_main_hall", "type": "room", "name": "Main Hall"}
EVENT_START = ny(2027, 9, 18, 15)
EVENT_END = ny(2027, 9, 18, 23)
SLOT = {
    "id": "slot_20270918_1500_main_hall",
    "start": ts(EVENT_START),
    "end": ts(EVENT_END),
    "duration": "PT8H",
    "resources": [RESOURCE],
}
assert EVENT_END - EVENT_START == H(8)
assert EVENT_START.weekday() == 5  # a Saturday
assert SLOT["start"] == "2027-09-18T15:00:00-04:00"

BUYER_A = {"first_name": "Ada", "last_name": "Example", "email": "ada@example.com"}
BUYER_B = {"first_name": "Ben", "last_name": "Example", "email": "ben@example.com"}
BUYER_C = {"first_name": "Cy", "last_name": "Example", "email": "cy@example.com"}

H1_CREATED = ny(2027, 1, 8, 10)
H1_EXPIRES = ny(2027, 1, 22, 23, 59)
assert H1_EXPIRES - H1_CREATED <= MAX_TD
assert ts(H1_EXPIRES) == "2027-01-22T23:59:00-05:00"
CHALLENGE = {"action": "ask_holder", "response_window": WINDOW}


def hold(hid, created_note, expires, status="active", provisional=True, spots=None,
         slot_id=SLOT["id"], service_id=HALL["id"], challenge=CHALLENGE, challenged_at=None):
    h = {"id": hid, "slot_id": slot_id, "service_id": service_id}
    if spots is not None:
        h["spots"] = spots
    h["expires_at"] = ts(expires)
    h["status"] = status
    if provisional:
        h["provisional"] = True
        h["challenge"] = challenge
        if challenged_at is not None:
            h["challenged_at"] = ts(challenged_at)
    return h


def msg(code, content, severity="recoverable", type_="error"):
    return {"type": type_, "code": code, "content": content, "severity": severity}


vectors = []

# 1 ---------------------------------------------------------------------------
R_CREATED = ny(2027, 2, 2, 14)
R_EXPIRES = ny(2027, 2, 16, 23, 59)
assert R_EXPIRES - R_CREATED <= MAX_TD
vectors.append({
    "id": "ph-flow-provisional-hold-granted",
    "section": "11.5.2",
    "requirement": "provisional-ttl-bounded-by-max-duration",
    "kind": "flow",
    "expect": "accept",
    "notes": "A date held for two weeks, eight months before the event. The 5-10 minute TTL SHOULD of 4.2 and 10.1.2 does not apply to a provisional hold; the bound is the published max_duration, counted from the creation instant. Everything else is 4.2: for a rental the resource is blocked, for a reservation the spots leave capacity.remaining at creation and come back at expiry. " + EXAMPLE_NOTE,
    "given": {"business_timezone": "America/New_York", "profile_capabilities": PROFILE},
    "cases": [
        {
            "case": "rental: a whole hall for one evening",
            "service": HALL,
            "slot": {**SLOT, "state": "available"},
            "when": [{
                "at": ts(H1_CREATED),
                "step": "hold_slot",
                "with": {"slot_id": SLOT["id"], "service_id": HALL["id"], "provisional": True},
                "result": {"hold": hold("hold_ph_001", None, H1_EXPIRES)},
            }],
            "then": {
                "hold_created": True,
                "expires_at": ts(H1_EXPIRES),
                "latest_permitted_expires_at": ts(H1_CREATED + MAX_TD),
                "hold_lifetime": "PT%dH%dM" % divmod(int((H1_EXPIRES - H1_CREATED).total_seconds() // 60), 60),
                "slot_state_for_other_platforms": "waitlist (SHOULD, 11.5.3)",
            },
        },
        {
            "case": "reservation: 40 of 120 seats on a terrace for a group dinner",
            "service": {"id": "svc_example_terrace_dinner", "type": "reservation",
                        "requires_payment": True, "payment_timing": "deposit_required",
                        "confirmation_mode": "auto"},
            "slot": {"id": "slot_20271009_1900_terrace", "start": ts(ny(2027, 10, 9, 19)),
                     "end": ts(ny(2027, 10, 9, 23)), "duration": "PT4H", "state": "available",
                     "capacity": {"total": 120, "remaining": 120, "held": 0}},
            "when": [
                {"at": ts(R_CREATED), "step": "hold_slot",
                 "with": {"slot_id": "slot_20271009_1900_terrace",
                          "service_id": "svc_example_terrace_dinner", "spots": 40, "provisional": True},
                 "result": {"hold": hold("hold_ph_002", None, R_EXPIRES, spots=40,
                                         slot_id="slot_20271009_1900_terrace",
                                         service_id="svc_example_terrace_dinner")},
                 "capacity_after": {"total": 120, "remaining": 80, "held": 40}},
                {"at": ts(R_EXPIRES), "step": "hold_lapses",
                 "notes": "Not converted. The business marks the hold expired and returns the 40 spots.",
                 "capacity_after": {"total": 120, "remaining": 120, "held": 0}},
            ],
            "then": {"hold_status": "expired", "slot_capacity_remaining": 120},
        },
    ],
    "then": {
        "http_status": 200,
        "ttl_recommendation_of_4_2_applies": False,
        "expires_at_bound": "creation instant + max_duration",
        "hold_echoes": ["provisional", "challenge"],
    },
    "wrong_answers": [
        {"behaviour": "apply the 5-10 minute TTL to a hold requested as provisional",
         "violates": "11.5.2 TTL",
         "why": "The hold dies before the buyer can visit the venue, and the agent has told the buyer the date is held for two weeks."},
        {"behaviour": "set expires_at to the event start",
         "violates": "11.5.2 TTL (max_duration)",
         "why": "The date is blocked for eight months with no agreement and no deposit. That is a booking without a commitment, and nobody in the queue ever moves up."},
        {"behaviour": "omit provisional and challenge from the returned hold",
         "violates": "11.5.2",
         "why": "The platform cannot tell a provisional hold from a short one, and cannot show the buyer the challenge rule they are agreeing to."},
        {"behaviour": "for the reservation, decrement capacity only when the booking is created",
         "violates": "4.2 Concurrent Holds",
         "why": "Two weeks of 40 held seats are sold again to other groups, so the terrace is oversold when both convert."},
    ],
})

# 2 ---------------------------------------------------------------------------
N_AT = ny(2027, 1, 9, 11)
vectors.append({
    "id": "ph-flow-provisional-hold-not-offered",
    "section": "11.5.2",
    "requirement": "no-silent-downgrade",
    "kind": "flow",
    "expect": "reject",
    "notes": "The business does not grant provisional holds for this service. It must say so with provisional_hold_not_offered and create no hold. The code is registered in 11.5.7, which usp_check.py does not read for top-level outcome_code (it reads 9.4.2 and 11.4.9 only), so the code is asserted in then.messages and the vector carries no top-level outcome_code. " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": {"id": "svc_example_hall_brunch", "type": "rental", "requires_payment": True,
                    "payment_timing": "at_booking", "confirmation_mode": "auto"},
        "slot": {"id": "slot_20270919_1000_main_hall", "start": ts(ny(2027, 9, 19, 10)),
                 "end": ts(ny(2027, 9, 19, 13)), "duration": "PT3H", "state": "available",
                 "resources": [RESOURCE]},
    },
    "when": [{
        "at": ts(N_AT),
        "step": "hold_slot",
        "with": {"slot_id": "slot_20270919_1000_main_hall", "service_id": "svc_example_hall_brunch",
                 "provisional": True},
    }],
    "then": {
        "http_status": 200,
        "hold_created": False,
        "messages": [msg("provisional_hold_not_offered",
                         "This slot cannot be held provisionally. No hold was created.")],
        "slot_state": "available",
        "platform_may_retry": True,
        "retry_guidance": "Request an ordinary hold (without provisional) if the buyer is ready to book now.",
    },
    "wrong_answers": [
        {"behaviour": "return an ordinary 10-minute hold instead",
         "violates": "11.5.2 No silent downgrade",
         "why": "The platform asked for a two-week hold and gets one that lapses in 10 minutes. If it reads only status: active it tells the buyer the date is held. Either way the unrequested hold blocks the slot for everyone else."},
        {"behaviour": "return slot_unavailable",
         "violates": "11.5.7",
         "why": "The slot is free. The platform drops a bookable date instead of offering an ordinary hold."},
        {"behaviour": "grant a provisional hold capped at 10 minutes",
         "violates": "11.5.2 TTL",
         "why": "Same harm as a downgrade, but now labelled provisional."},
    ],
})

# 3 ---------------------------------------------------------------------------
L_AT = ny(2027, 1, 10, 19)
vectors.append({
    "id": "ph-flow-lease-on-provisional-date",
    "section": "11.5.3",
    "requirement": "provisional-hold-blocks-overlapping-holds",
    "kind": "flow",
    "expect": "reject",
    "outcome_code": "slot_unavailable",
    "notes": "A second platform tries an ordinary hold on the same hall for an overlapping window while the provisional hold is active. 4.2's rental rule applies unchanged: overlapping holds on one resource are rejected with slot_unavailable. The conflict window is the slot, not the day: a morning slot that does not overlap is unaffected. " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": HALL,
        "slot": {**SLOT, "state": "waitlist"},
        "hold": hold("hold_ph_001", None, H1_EXPIRES),
    },
    "when": [{
        "at": ts(L_AT),
        "step": "hold_slot",
        "actor": "platform_2",
        "with": {"slot_id": "slot_20270918_1400_main_hall", "service_id": HALL["id"]},
        "notes": "slot_20270918_1400_main_hall is 14:00-22:00 on the same resource, overlapping 15:00-23:00.",
        "slot": {"id": "slot_20270918_1400_main_hall", "start": ts(ny(2027, 9, 18, 14)),
                 "end": ts(ny(2027, 9, 18, 22)), "resources": [RESOURCE]},
    }],
    "then": {
        "http_status": 200,
        "outcome_code": "slot_unavailable",
        "hold_created": False,
        "provisional_hold_unchanged": True,
        "slot_state_reported": "waitlist (SHOULD, 11.5.3)",
        "retry_guidance": "Join the waitlist for slot_20270918_1500_main_hall with provisional: true, or pick another date.",
    },
    "variants": [{
        "case": "non-overlapping morning slot on the same day",
        "slot": {"id": "slot_20270918_0800_main_hall", "start": ts(ny(2027, 9, 18, 8)),
                 "end": ts(ny(2027, 9, 18, 12)), "resources": [RESOURCE]},
        "expect": "accept",
        "then": {"hold_created": True, "hold_ttl": "ordinary 4.2 hold; this vector does not fix its length",
                 "provisional_hold_unchanged": True},
    }],
    "wrong_answers": [
        {"behaviour": "treat a provisional hold as soft and grant the overlapping hold",
         "violates": "4.2 Concurrent Holds (rental)",
         "why": "Two buyers are each told the evening is theirs. One finds out after they have planned around it."},
        {"behaviour": "report the slot as available while it is provisionally held",
         "violates": "11.5.3",
         "why": "Agents keep proposing a date that cannot be held, and the second buyer is never told they can queue."},
        {"behaviour": "reject the non-overlapping morning slot because the day is held",
         "violates": "11.5.3",
         "why": "The extension does not widen the conflict window. If the business wants the whole day, it publishes a whole-day slot."},
    ],
})

# 4 ---------------------------------------------------------------------------
JB = ny(2027, 1, 11, 9)
JC = ny(2027, 1, 12, 12)
vectors.append({
    "id": "ph-flow-second-hold-position",
    "section": "11.5.4",
    "requirement": "waitlist-position-is-rank",
    "kind": "flow",
    "expect": "accept",
    "notes": "The ranked second hold is the existing waitlist. Two more buyers queue for the provisionally held date; position is their rank among waiting buyers, and the holder is not an entry. No new rank field is needed. " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": HALL,
        "slot": {**SLOT, "state": "waitlist"},
        "hold": hold("hold_ph_001", None, H1_EXPIRES),
    },
    "when": [
        {"at": ts(JB), "step": "join_waitlist", "actor": "platform_2",
         "with": {"service_id": HALL["id"], "slot_id": SLOT["id"], "buyer": BUYER_B, "provisional": True},
         "result": {"entry": {"id": "wl_ph_b", "service_id": HALL["id"], "buyer": BUYER_B,
                              "status": "waiting", "position": 1, "provisional": True,
                              "created_at": ts(JB)}}},
        {"at": ts(JC), "step": "join_waitlist", "actor": "platform_3",
         "with": {"service_id": HALL["id"], "slot_id": SLOT["id"], "buyer": BUYER_C, "provisional": True},
         "result": {"entry": {"id": "wl_ph_c", "service_id": HALL["id"], "buyer": BUYER_C,
                              "status": "waiting", "position": 2, "provisional": True,
                              "created_at": ts(JC)}}},
    ],
    "then": {
        "http_status": 201,
        "positions": {"wl_ph_b": 1, "wl_ph_c": 2},
        "holder_is_entry": False,
        "provisional_hold_unchanged": True,
        "what_the_agent_can_say_to_ben": "The date is held by another buyer until " + ts(H1_EXPIRES) + ". You are first in line.",
    },
    "wrong_answers": [
        {"behaviour": "count the holder as position 1",
         "violates": "11.5.4",
         "why": "Ben is told he is second in line when he is next. Platforms that read position differently give the same buyer different answers."},
        {"behaviour": "reject the join with slot_unavailable because the slot is held",
         "violates": "11.5.3 and 11.5.4",
         "why": "The second hold is lost, and with it the business's fallback if the first buyer lets the date go."},
        {"behaviour": "accept the join but drop provisional",
         "violates": "11.5.4",
         "why": "On promotion the plain waitlist rule applies, so Ben is booked outright instead of getting a hold. See ph-flow-promotion-yields-hold."},
    ],
})

# 5 ---------------------------------------------------------------------------
OFFER_AT = H1_EXPIRES
OFFER_EXP = OFFER_AT + OFFER_TD
ACCEPT_AT = ny(2027, 1, 23, 11)
H2_EXPIRES = ny(2027, 2, 6, 23, 59)
assert ACCEPT_AT < OFFER_EXP and H2_EXPIRES - ACCEPT_AT <= MAX_TD
REL_AT = ny(2027, 1, 15, 16)
REL_OFFER_EXP = REL_AT + OFFER_TD
LATE_AT = ny(2027, 1, 26, 8)
assert LATE_AT > OFFER_EXP
LEASE_DURING_OFFER = ny(2027, 1, 23, 8)
assert OFFER_AT < LEASE_DURING_OFFER < ACCEPT_AT < OFFER_EXP
vectors.append({
    "id": "ph-flow-promotion-yields-hold",
    "section": "11.5.4",
    "requirement": "accept-offer-creates-provisional-hold",
    "kind": "flow",
    "expect": "accept",
    "notes": "The delta against 11.1.3. The first buyer's provisional hold expires unconverted; the business offers the date to position 1 and holds the capacity for the offer window. Ben accepts. For a provisional entry, accepting creates a fresh provisional hold, bounded by max_duration from the accept instant, and no booking: Ben has not signed or paid anything yet. " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": HALL,
        "slot": {**SLOT, "state": "waitlist"},
        "hold": hold("hold_ph_001", None, H1_EXPIRES),
        "waitlist": [
            {"id": "wl_ph_b", "buyer": BUYER_B, "status": "waiting", "position": 1, "provisional": True},
            {"id": "wl_ph_c", "buyer": BUYER_C, "status": "waiting", "position": 2, "provisional": True},
        ],
    },
    "when": [
        {"at": ts(H1_EXPIRES), "step": "hold_lapses",
         "result": {"hold_status": "expired",
                    "offer": {"entry_id": "wl_ph_b", "status": "offered",
                              "offered_slot": {"slot_id": SLOT["id"], "start": SLOT["start"], "end": SLOT["end"]},
                              "offer_expires_at": ts(OFFER_EXP)},
                    "webhooks": ["waitlist.spot_offered (wl_ph_b)"]}},
        {"at": ts(LEASE_DURING_OFFER), "step": "hold_slot", "actor": "platform_4",
         "with": {"slot_id": SLOT["id"], "service_id": HALL["id"]},
         "result": {"messages": [msg("slot_unavailable", "The requested slot is no longer available.")]},
         "notes": "The offered capacity is reserved for wl_ph_b until offer_expires_at."},
        {"at": ts(ACCEPT_AT), "step": "accept_offer", "actor": "platform_2", "entry_id": "wl_ph_b",
         "result": {"entry": {"id": "wl_ph_b", "status": "accepted", "provisional": True},
                    "hold": hold("hold_ph_003", None, H2_EXPIRES),
                    "webhooks": ["waitlist.position_changed (wl_ph_c: 2 -> 1)"]}},
    ],
    "then": {
        "http_status": 200,
        "booking_created": False,
        "response_members": ["entry", "hold"],
        "new_hold_expires_at": ts(H2_EXPIRES),
        "latest_permitted_expires_at": ts(ACCEPT_AT + MAX_TD),
        "positions_after": {"wl_ph_c": 1},
    },
    "cases": [
        {"case": "the holder releases early instead of letting the hold expire",
         "when": [{"at": ts(REL_AT), "step": "release_slot", "hold_id": "hold_ph_001",
                   "result": {"hold_status": "released",
                              "offer": {"entry_id": "wl_ph_b", "status": "offered",
                                        "offer_expires_at": ts(REL_OFFER_EXP)}}}],
         "then": {"same_as_expiry": True}},
        {"case": "Ben accepts after the offer window",
         "when": [{"at": ts(LATE_AT), "step": "accept_offer", "entry_id": "wl_ph_b"}],
         "then": {"hold_created": False,
                  "messages": [msg("offer_expired", "The offered slot's acceptance window has passed.")],
                  "next_offer": "wl_ph_c is offered the slot",
                  "note": "offer_expired is a 11.1.6 code, so it is asserted here and not as a top-level outcome_code."}},
    ],
    "wrong_answers": [
        {"behaviour": "create a booking on accept, as 11.1.3 does for ordinary entries",
         "violates": "11.5.4 Accept creates a hold, not a booking",
         "why": "Ben is booked for a September evening without signing the agreement or paying the deposit. His agent cannot tell him what he still has to do to keep the date."},
        {"behaviour": "promote automatically with a new hold and no offer",
         "violates": "11.5.4 Promotion",
         "why": "Ben's clock starts before he knows he has the date, and a buyer who has moved on blocks it for weeks."},
        {"behaviour": "give the promoted hold the first holder's remaining time",
         "violates": "11.5.4",
         "why": "After expiry the remaining time is zero, so the promotion is worthless."},
        {"behaviour": "let another platform hold the date during the offer window",
         "violates": "11.5.4 Promotion",
         "why": "Ben accepts an offer for a date someone else now holds."},
    ],
})

# 6 ---------------------------------------------------------------------------
CH_AT = ny(2027, 1, 12, 10)
CH_EXP = CH_AT + WINDOW_TD
assert CH_EXP < H1_EXPIRES
LATE_CH = ny(2027, 1, 21, 12)
assert LATE_CH + WINDOW_TD > H1_EXPIRES
CONV_AT = ny(2027, 1, 13, 18)
assert CH_AT < CONV_AT < CH_EXP
vectors.append({
    "id": "ph-flow-challenge-deadline",
    "section": "11.5.5",
    "requirement": "challenge-shortens-to-response-window",
    "kind": "flow",
    "expect": "accept",
    "notes": "The business published ask_holder with a 48-hour response window before the hold was taken. When it challenges, expires_at moves to challenged_at + response_window, never earlier and never later than the current expiry. What prompted the challenge is the business's decision and outside the protocol. " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": HALL,
        "slot": {**SLOT, "state": "waitlist"},
        "hold": hold("hold_ph_001", None, H1_EXPIRES),
        "hold_created_at": ts(H1_CREATED),
    },
    "when": [
        {"at": ts(CH_AT), "step": "business_challenges", "hold_id": "hold_ph_001",
         "result": {"hold": hold("hold_ph_001", None, CH_EXP, challenged_at=CH_AT)}},
        {"at": ts(CONV_AT), "step": "create_booking", "actor": "platform_1",
         "with": {"hold_id": "hold_ph_001", "service_id": HALL["id"], "slot_id": SLOT["id"], "buyer": BUYER_A},
         "result": {"booking_status": "requires_action", "hold_status": "converted"}},
    ],
    "then": {
        "expires_at_after_challenge": ts(CH_EXP),
        "earliest_permitted_expires_at": ts(CH_EXP),
        "conversion_succeeds": True,
    },
    "cases": [
        {"case": "the window would end after the original expiry",
         "when": [{"at": ts(LATE_CH), "step": "business_challenges", "hold_id": "hold_ph_001"}],
         "then": {"expires_at": ts(H1_EXPIRES), "challenged_at": ts(LATE_CH),
                  "why": "challenged_at + PT48H = " + ts(LATE_CH + WINDOW_TD) + " is later than the current expiry, and expires_at never moves later."}},
        {"case": "the rule was none when the hold was created and ask_holder later",
         "given": {"hold": hold("hold_ph_004", None, H1_EXPIRES, challenge={"action": "none"}),
                   "hold_created_at": ts(H1_CREATED),
                   "profile_changed_at": ts(ny(2027, 1, 10, 9)),
                   "profile_challenge_after_change": CHALLENGE},
         "when": [{"at": ts(CH_AT), "step": "business_challenges", "hold_id": "hold_ph_004"}],
         "then": {"challenge_permitted": False, "expires_at": ts(H1_EXPIRES),
                  "why": "The rule copied onto the hold at creation governs it."}},
        {"case": "the business challenges a second time",
         "when": [{"at": ts(ny(2027, 1, 13, 10)), "step": "business_challenges", "hold_id": "hold_ph_001"}],
         "then": {"challenge_permitted": False, "expires_at": ts(CH_EXP),
                  "why": "A hold is challenged at most once."}},
    ],
    "wrong_answers": [
        {"behaviour": "shorten to a deadline inside the published window, such as the same evening",
         "violates": "11.5.5 ask_holder",
         "why": "The buyer took the hold on the promise of 48 hours to decide."},
        {"behaviour": "extend the hold to challenged_at + response_window when that is later",
         "violates": "11.5.2 No silent extension",
         "why": "A challenge meant to speed things up gives the holder extra days and delays everyone in the queue."},
        {"behaviour": "apply the profile's current rule to a hold created under an earlier one",
         "violates": "11.5.5",
         "why": "The buyer was shown none when they took the hold. Changing the rule afterwards breaks the promise the agent made."},
        {"behaviour": "treat the conversion at " + ts(CONV_AT) + " as late because the hold was challenged",
         "violates": "4.2.1",
         "why": "The hold is active until the new expires_at. A challenged hold converts like any other."},
    ],
})

# 7 ---------------------------------------------------------------------------
LATE_CONV = ny(2027, 1, 23, 8)
assert LATE_CONV > H1_EXPIRES
vectors.append({
    "id": "ph-flow-convert-after-expiry",
    "section": "11.5.6",
    "requirement": "no-grace-period",
    "kind": "flow",
    "expect": "reject",
    "outcome_code": "hold_expired",
    "notes": "The first buyer tries to convert eight hours after a two-week hold expired. The 4.2.1 failure matrix applies unchanged: hold_expired while the slot is still bookable by this buyer, slot_unavailable once it has been offered to position 1. Weeks of hold do not earn a grace period, because the queue moved at expires_at. " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": HALL,
        "slot": SLOT,
        "hold": hold("hold_ph_001", None, H1_EXPIRES, status="expired"),
        "waitlist": [],
    },
    "when": [{"at": ts(LATE_CONV), "step": "create_booking", "actor": "platform_1",
              "with": {"hold_id": "hold_ph_001", "service_id": HALL["id"], "slot_id": SLOT["id"], "buyer": BUYER_A}}],
    "then": {
        "http_status": 200,
        "outcome_code": "hold_expired",
        "booking_created": False,
        "hold_status": "expired",
        "platform_may_retry": True,
        "retry_guidance": "Request a new hold on the same slot; nobody else is waiting for it. Repeated re-holding is subject to the 10.1.2 backoff, and consecutive provisional holds are an open question (11.5.8).",
    },
    "variants": [{
        "case": "position 1 was offered the slot at expiry",
        "given": {"waitlist": [{"id": "wl_ph_b", "status": "offered", "position": 1, "provisional": True,
                                "offer_expires_at": ts(OFFER_EXP)}]},
        "then": {"http_status": 200, "outcome_code": "slot_unavailable", "booking_created": False,
                 "hold_status": "expired", "platform_may_retry": False,
                 "retry_guidance": "The buyer may join the waitlist."},
    }],
    "wrong_answers": [
        {"behaviour": "honour the expired hold because it is only hours late",
         "violates": "4.2.1 failure matrix",
         "why": "In the variant the date is double-committed: Ben was offered it at expiry."},
        {"behaviour": "return slot_unavailable when nobody is waiting",
         "violates": "4.2.1 failure matrix",
         "why": "The buyer is sent away from a date that is still free and could be re-held at once."},
        {"behaviour": "silently create a new hold and book it",
         "violates": "4.2.1 (a failed conversion creates no booking)",
         "why": "The platform cannot tell a late conversion from an on-time one, and the agent reports the wrong story."},
    ],
})

# 8 ---------------------------------------------------------------------------
C_AT = ny(2027, 1, 15, 14)
PAID_AT = ny(2027, 1, 16, 10)
PAY_EXP = ny(2027, 1, 18, 14)
vectors.append({
    "id": "ph-flow-queue-released-on-confirmation",
    "section": "11.5.6",
    "requirement": "queue-released-on-confirmed",
    "kind": "flow",
    "expect": "accept",
    "notes": "Converting the hold creates a booking that still waits for the deposit (requires_action). The queue must not be released then, because the deposit can still fail. Entries stay waiting until the booking is confirmed, and then move to removed with a slot_unavailable warning. If the booking is canceled first, position 1 is offered the date. " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": HALL,
        "slot": {**SLOT, "state": "waitlist"},
        "hold": hold("hold_ph_001", None, H1_EXPIRES),
        "waitlist": [
            {"id": "wl_ph_b", "buyer": BUYER_B, "status": "waiting", "position": 1, "provisional": True},
            {"id": "wl_ph_c", "buyer": BUYER_C, "status": "waiting", "position": 2, "provisional": True},
        ],
    },
    "when": [
        {"at": ts(C_AT), "step": "create_booking", "actor": "platform_1",
         "with": {"hold_id": "hold_ph_001", "service_id": HALL["id"], "slot_id": SLOT["id"], "buyer": BUYER_A},
         "result": {"booking": {"id": "bk_ph_001", "status": "requires_action",
                                "actions": [{"type": "payment", "status": "pending", "expires_at": ts(PAY_EXP)}]},
                    "hold_status": "converted",
                    "waitlist_after": {"wl_ph_b": "waiting", "wl_ph_c": "waiting"}}},
        {"at": ts(PAID_AT), "step": "deposit_paid", "result": {"booking_status": "confirmed"}},
        {"at": ts(PAID_AT), "step": "get_waitlist_entry", "actor": "platform_2", "entry_id": "wl_ph_b",
         "result": {"entry": {"id": "wl_ph_b", "status": "removed", "provisional": True},
                    "messages": [msg("slot_unavailable", "The requested slot is no longer available.",
                                     type_="warning")]}},
    ],
    "then": {
        "waitlist_released_at": "booking confirmed, not hold converted",
        "entries_after_confirmation": {"wl_ph_b": "removed", "wl_ph_c": "removed"},
        "slot_offered_to_anyone": False,
    },
    "cases": [{
        "case": "the deposit is never paid",
        "when": [{"at": ts(PAY_EXP), "step": "payment_context_expires",
                  "result": {"booking_status": "canceled",
                             "messages": [msg("payment_expired", "The payment context has expired; booking was canceled.")]}}],
        "then": {"wl_ph_b": "offered", "wl_ph_c": "waiting (position 2)",
                 "why": "The date is free again and the queue is still there to receive it."},
    }],
    "wrong_answers": [
        {"behaviour": "remove every entry as soon as the hold converts",
         "violates": "11.5.6 Queue release on confirmation",
         "why": "If the deposit then fails the date is empty and the buyers who wanted it have been told to look elsewhere."},
        {"behaviour": "leave entries waiting after the booking is confirmed",
         "violates": "11.5.6",
         "why": "Ben and Cy keep waiting for a date that is gone, when they should be looking for another venue."},
        {"behaviour": "mark entries removed with no message",
         "violates": "11.5.6",
         "why": "The agent cannot tell its buyer whether they left the queue themselves or the date was booked."},
    ],
})

# 9 ---------------------------------------------------------------------------
D_CREATED = ny(2027, 3, 8, 12)        # EST (-05:00)
D_EXPIRES = D_CREATED + H(336)        # published by the business
assert ts(D_CREATED).endswith("-05:00") and ts(D_EXPIRES) == "2027-03-22T13:00:00-04:00"
NAIVE_EXPIRES = ny(2027, 3, 22, 12)   # same wall clock, 14 calendar days later
assert D_EXPIRES - NAIVE_EXPIRES == H(1)
D_CONV = ny(2027, 3, 22, 12, 30)
assert NAIVE_EXPIRES < D_CONV < D_EXPIRES
D_CH = ny(2027, 3, 13, 10)            # EST, before the 2027-03-14 transition
D_CH_EXP = D_CH + WINDOW_TD
assert ts(D_CH_EXP) == "2027-03-15T11:00:00-04:00"
assert ts(ny(2027, 3, 15, 10)) == "2027-03-15T10:00:00-04:00"
D_EVENT_START = ny(2027, 9, 25, 15)
vectors.append({
    "id": "ph-flow-dst-between-hold-and-event",
    "section": "11.5.6",
    "requirement": "instant-arithmetic-across-dst",
    "kind": "flow",
    "expect": "accept",
    "notes": "US daylight saving begins 2027-03-14 at 02:00 in America/New_York. A hold created on 8 March (-05:00) for 336 hours ends at 13:00 local on 22 March (-04:00), not 12:00. A 48-hour response window that starts on 13 March ends at 11:00 local on 15 March. The hold is created in winter for a September event, so its timestamps carry different offsets from the slot's. Only instants are compared (1.1), and the published expires_at is authoritative (11.5.2). " + EXAMPLE_NOTE,
    "given": {
        "business_timezone": "America/New_York",
        "profile_capabilities": PROFILE,
        "service": HALL,
        "slot": {"id": "slot_20270925_1500_main_hall", "start": ts(D_EVENT_START),
                 "end": ts(ny(2027, 9, 25, 23)), "duration": "PT8H", "resources": [RESOURCE]},
    },
    "cases": [
        {"case": "expiry published across the transition",
         "when": [
             {"at": ts(D_CREATED), "step": "hold_slot",
              "with": {"slot_id": "slot_20270925_1500_main_hall", "service_id": HALL["id"], "provisional": True},
              "result": {"hold": hold("hold_ph_005", None, D_EXPIRES, slot_id="slot_20270925_1500_main_hall")}},
             {"at": ts(D_CONV), "step": "create_booking",
              "with": {"hold_id": "hold_ph_005", "service_id": HALL["id"],
                       "slot_id": "slot_20270925_1500_main_hall", "buyer": BUYER_A}},
         ],
         "then": {"expires_at": ts(D_EXPIRES), "expires_at_utc": z(D_EXPIRES),
                  "conversion_at": ts(D_CONV), "conversion_at_utc": z(D_CONV),
                  "conversion_succeeds": True, "booking_status": "requires_action"}},
        {"case": "challenge window across the transition",
         "given": {"hold": hold("hold_ph_006", None, ny(2027, 3, 29, 23, 59),
                                slot_id="slot_20270925_1500_main_hall")},
         "when": [{"at": ts(D_CH), "step": "business_challenges", "hold_id": "hold_ph_006"}],
         "then": {"expires_at": ts(D_CH_EXP), "expires_at_utc": z(D_CH_EXP),
                  "naive_wall_clock_answer": ts(ny(2027, 3, 15, 10)),
                  "why": "PT48H after " + z(D_CH) + " is " + z(D_CH_EXP) + ". The wall-clock answer is one hour short of the published window."}},
    ],
    "then": {"compare": "instants only", "expires_at_authoritative": True},
    "wrong_answers": [
        {"behaviour": "platform recomputes expiry as 14 days later at the same wall-clock time (" + ts(NAIVE_EXPIRES) + ")",
         "violates": "11.5.2 (published expires_at is authoritative) and 1.1",
         "why": "The platform tells the buyer the hold lapsed at 12:00, and the business accepts the 12:30 conversion. Two systems disagree on whether the buyer holds the date."},
        {"behaviour": "add the response window on the wall clock",
         "violates": "1.1 and 11.5.5",
         "why": "The holder gets 47 hours instead of the published 48, and a conversion in the last hour is wrongly refused."},
        {"behaviour": "publish max_duration as P14D",
         "violates": "11.5.1",
         "why": "Whether P14D means 336 hours or 14 calendar days is ambiguous across this transition, so two implementations compute different bounds."},
    ],
})

def _instant(t):
    return datetime.fromisoformat(t)


for v in vectors:
    for block in [v] + v.get("cases", []) + v.get("variants", []):
        ats = [_instant(st["at"]) for st in block.get("when", []) if "at" in st]
        assert ats == sorted(ats), (v["id"], block.get("case"))

OUT.mkdir(parents=True, exist_ok=True)
for v in vectors:
    p = OUT / f"{v['id']}.json"
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False) + "\n")
    print("wrote", p.relative_to(OUT.parents[2]))
print(len(vectors), "vectors")
