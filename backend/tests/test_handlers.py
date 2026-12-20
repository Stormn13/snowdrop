from __future__ import annotations

import json

from api_helpers import NOW, call
from fake_store import FakeStore
from handlers.logging import ALLOWED_LOG_FIELDS, LogSink
from engine.model import validate_matching


HOST = "host-1"
BOB = "member-bob"
CARA = "member-cara"
DAN = "member-dan"


def _create_exchange(fake, host=HOST, name="Office Secret Santa"):
    status, payload, _ = call(
        fake,
        "POST",
        "/v1/exchanges",
        {
            "name": name,
            "budgetInr": 1500,
            "shipByDate": "2026-12-24",
            "displayName": "Host Name",
            "city": "Delhi",
        },
        sub=host,
        email=f"{host}@example.com",
    )
    assert status == 201, payload
    return payload["exchange"]["exchangeId"], payload["exchange"]


def _join(fake, exchange_id, sub, display_name, city="Mumbai"):
    status, payload, _ = call(
        fake,
        "POST",
        f"/v1/exchanges/{exchange_id}/join",
        {"displayName": display_name, "city": city},
        sub=sub,
        email=f"{sub}@example.com",
    )
    assert status == 200, payload
    return payload["exchange"]


def _four_member_exchange(fake):
    eid, _ = _create_exchange(fake)
    _join(fake, eid, BOB, "Bob")
    _join(fake, eid, CARA, "Cara")
    _join(fake, eid, DAN, "Dan")
    return eid


def _get_exchange(fake, eid, sub):
    status, payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}", sub=sub)
    assert status == 200, payload
    return payload["exchange"]


def _assignments(fake, eid):
    rows = fake.find_items(f"EX#{eid}", "ASSIGN#")
    return {r["giverSub"]: r["receiverSub"] for r in rows}, rows


def test_real_exchange_full_flow_draw_privacy_and_repair():
    fake = FakeStore()
    sink = LogSink()

    eid, created = _create_exchange(fake)
    assert created["isHost"] is True
    assert created["analysis"]["feasible"] is False  # single member

    _join(fake, eid, BOB, "Bob", "Mumbai")
    _join(fake, eid, CARA, "Cara", "Pune")
    exchange = _join(fake, eid, DAN, "Dan", "Jaipur")
    assert exchange["memberCount"] == 4

    # Host sees analysis; non-host does not.
    host_view = _get_exchange(fake, eid, HOST)
    analysis = host_view["analysis"]
    assert analysis["feasible"] is True
    assert analysis["countMode"] == "EXACT_RYSER"
    assert analysis["validDrawCount"] == 9  # !4
    assert analysis["forcedPairCount"] == 0
    assert analysis["deadEdgeCount"] == 0
    bob_view = _get_exchange(fake, eid, BOB)
    assert bob_view["isHost"] is False
    assert bob_view["analysis"] is None

    # Rules: add exclusion, verify damage math and candidate ranking.
    status, payload, _ = call(
        fake,
        "PUT",
        f"/v1/exchanges/{eid}/rules",
        {"addExclusions": [{"fromSub": HOST, "toSub": BOB}]},
        sub=HOST,
    )
    assert status == 200, payload
    after_rule = payload["exchange"]
    assert after_rule["exclusions"] == [
        {"fromSub": HOST, "toSub": BOB, "fromName": "Host Name", "toName": "Bob"}
    ]
    rule_damage = after_rule["analysis"]["ruleDamage"]
    assert len(rule_damage) == 1
    assert rule_damage[0]["lostDraws"] == 3
    assert after_rule["analysis"]["validDrawCount"] == 6
    assert all(
        not (c["fromSub"] == HOST and c["toSub"] == BOB)
        for c in after_rule["analysis"]["candidateRules"]
    )
    # Non-host cannot edit rules; invalid year rejected.
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/rules", {"banTwoCycles": True}, sub=BOB
    )
    assert status == 403 and payload["error"]["code"] == "FORBIDDEN"
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/rules", {"excludedYears": [2024]}, sub=HOST
    )
    assert status == 400 and payload["error"]["code"] == "VALIDATION_ERROR"

    # Wishlists are private.
    bob_wishlist = {
        "wishlistItems": [{"title": "Top Secret Book", "priceInr": 500, "link": "https://example.com/book"}],
        "shippingNote": "Desk 4",
        "addressLine": "12 Lane",
        "city": "Mumbai",
    }
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/wishlist", bob_wishlist, sub=BOB
    )
    assert status == 200 and payload["myWishlist"]["wishlistItems"][0]["title"] == "Top Secret Book"
    host_view = _get_exchange(fake, eid, HOST)
    assert "Top Secret Book" not in json.dumps(host_view)
    for member in host_view["members"]:
        assert set(member.keys()) == {"sub", "displayName", "city", "isHost", "status"}

    # Pre-draw my-match/gift-bought behavior.
    status, payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}/my-match", sub=BOB)
    assert status == 404 and payload["error"]["code"] == "NO_ASSIGNMENT"
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/gift-bought", {"bought": True}, sub=BOB
    )
    assert status == 404 and payload["error"]["code"] == "NOT_DRAWN"

    # Only host draws.
    status, payload, _ = call(fake, "POST", f"/v1/exchanges/{eid}/draw", sub=BOB)
    assert status == 403
    status, payload, _ = call(fake, "POST", f"/v1/exchanges/{eid}/draw", sub=HOST)
    assert status == 200, payload
    draw_audit = payload["audit"]
    assert draw_audit["eventType"] == "DRAW"
    assert draw_audit["drawVersion"] == 1
    assert draw_audit["activeCount"] == 4
    assert draw_audit["edgesFlipped"] == 0
    status, payload, _ = call(fake, "POST", f"/v1/exchanges/{eid}/draw", sub=HOST)
    assert status == 409 and payload["error"]["code"] == "ALREADY_DRAWN"
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/rules", {"banTwoCycles": False}, sub=HOST
    )
    assert status == 409 and payload["error"]["code"] == "RULES_LOCKED"

    # Assignments form a valid bijection respecting the exclusion.
    matching, rows = _assignments(fake, eid)
    assert len(rows) == 4
    validate_matching([HOST, BOB, CARA, DAN], {(HOST, BOB)}, matching, False)
    assert matching[HOST] != BOB

    # My-match reveals only the caller's receiver; wishlist only to the assigned giver.
    receiver_names = {}
    for caller_sub, own_name in [(HOST, "Host Name"), (BOB, "Bob"), (CARA, "Cara"), (DAN, "Dan")]:
        status, payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}/my-match", sub=caller_sub)
        assert status == 200, payload
        match = payload["match"]
        assert match["receiverDisplayName"] != own_name
        receiver_names[caller_sub] = match["receiverDisplayName"]
        assert match["giftBought"] is False
        assert match["reassigned"] is False
        if matching[caller_sub] == BOB:
            assert match["wishlistItems"][0]["title"] == "Top Secret Book"
            assert match["shippingNote"] == "Desk 4"
        else:
            assert match["wishlistItems"] == []
    assert len(set(receiver_names.values())) == 4

    # Host exchange view and audit remain blind after the draw.
    host_after = _get_exchange(fake, eid, HOST)
    assert host_after["analysis"] is None
    host_json = json.dumps(host_after)
    assert "Top Secret Book" not in host_json
    assert "receiverSub" not in host_json
    assert "ASSIGN#" not in host_json
    status, audit_payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}/audit", sub=HOST)
    assert status == 200
    assert audit_payload["events"][0]["eventType"] == "DRAW"
    audit_json = json.dumps(audit_payload)
    assert "receiverSub" not in audit_json and "Top Secret Book" not in audit_json
    assert all("sub" not in event for event in audit_payload["events"])

    # Gift-bought toggle and conflict handling.
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/gift-bought", {"bought": True}, sub=CARA
    )
    assert status == 200 and payload == {"giftBought": True, "boughtCount": 1}
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/gift-bought", {"bought": True}, sub=CARA
    )
    assert status == 200 and payload["boughtCount"] == 1  # idempotent
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/gift-bought", {"bought": "yes"}, sub=CARA
    )
    assert status == 400
    fake.fail_next_method = "set_gift_bought_atomic"
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/gift-bought", {"bought": False}, sub=CARA
    )
    assert status == 409 and payload["error"]["code"] == "STALE_STATE"
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/gift-bought", {"bought": False}, sub=CARA
    )
    assert status == 200 and payload["boughtCount"] == 0

    # Archive: writes HIST rows, never pairs in response.
    status, payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/archive", {"year": 2026}, sub=BOB
    )
    assert status == 403
    status, payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/archive", {"year": 2026}, sub=HOST
    )
    assert status == 200 and payload["pairCount"] == 4
    assert "receiverSub" not in json.dumps(payload)
    hist = fake.find_items(f"SERIES#{eid}", "HIST#2026#")
    assert len(hist) == 4
    assert {h["giverSub"]: h["receiverSub"] for h in hist} == matching
    past = _get_exchange(fake, eid, HOST)["pastYears"]
    assert past == [{"year": 2026, "pairCount": 4}]
    status, payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/archive", {"year": "bad"}, sub=HOST
    )
    assert status == 400

    # Dropout repair: locking the giver of the dropped member blocks repair.
    snapshot = _assignments(fake, eid)
    target = BOB
    giver_of_target = next(g for g, r in matching.items() if r == target)
    status, payload, _ = call(
        fake,
        "PUT",
        f"/v1/exchanges/{eid}/gift-bought",
        {"bought": True},
        sub=giver_of_target,
    )
    assert status == 200, payload
    locked_snapshot = _assignments(fake, eid)
    status, payload, _ = call(
        fake,
        "POST",
        f"/v1/exchanges/{eid}/dropout",
        {"memberSub": target},
        sub=HOST,
    )
    assert status == 422 and payload["error"]["code"] == "MANUAL_HOST_RESET_REQUIRED"
    assert isinstance(payload["error"]["details"]["lockedEdgesBlocking"], bool)
    assert _assignments(fake, eid) == locked_snapshot  # nothing mutated
    assert _get_exchange(fake, eid, HOST)["drawVersion"] == 1

    # Unlock and perform the repair.
    status, payload, _ = call(
        fake,
        "PUT",
        f"/v1/exchanges/{eid}/gift-bought",
        {"bought": False},
        sub=giver_of_target,
    )
    assert status == 200
    status, payload, _ = call(
        fake,
        "POST",
        f"/v1/exchanges/{eid}/dropout",
        {"memberSub": target},
        sub=HOST,
    )
    assert status == 200 and payload["result"] == "REPAIRED", payload
    assert payload["drawVersion"] == 2
    assert payload["audit"]["eventType"] == "REPAIR"
    assert payload["audit"]["droppedCount"] == 1
    assert payload["audit"]["activeCount"] == 3
    assert payload["edgesFlipped"] + payload["unaffectedCount"] == 3
    new_matching, new_rows = _assignments(fake, eid)
    assert len(new_rows) == 3
    active_after = [HOST, CARA, DAN]
    validate_matching(active_after, {(HOST, BOB)}, new_matching, False)
    assert "receiverSub" not in json.dumps(payload)
    host_after_drop = _get_exchange(fake, eid, HOST)
    assert host_after_drop["memberCount"] == 3
    assert host_after_drop["drawVersion"] == 2
    dropped_public = [m for m in host_after_drop["members"] if m["sub"] == target]
    assert dropped_public and dropped_public[0]["status"] == "DROPPED"
    status, payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}/my-match", sub=target)
    assert status == 403
    # Host cannot drop themselves.
    status, payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/dropout", {"memberSub": HOST}, sub=HOST
    )
    assert status == 403 and payload["error"]["code"] == "HOST_CANNOT_BE_DROPPED"
    # Audit feed ordering + blind fields.
    status, audit_payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}/audit", sub=CARA, query={"limit": "10"})
    types = [e["eventType"] for e in audit_payload["events"]]
    assert "REPAIR" in types and "DRAW" in types
    assert audit_payload["events"] == sorted(
        audit_payload["events"], key=lambda e: e["createdAt"], reverse=True
    )

    # Request logs were captured and sanitized.
    status, _, _ = call(fake, "GET", "/v1/me", sub=HOST, log_sink=sink)
    assert status == 200
    assert sink.records
    assert all(
        record["eventType"] == "request"
        and set(record.keys()) <= {"eventType"} | ALLOWED_LOG_FIELDS
        for record in sink.records
    )


def test_remove_member_and_my_rooms_and_errors():
    fake = FakeStore()
    eid, _ = _create_exchange(fake)
    _join(fake, eid, BOB, "Bob")
    _join(fake, eid, CARA, "Cara")

    # My rooms via GSI1.
    status, payload, _ = call(fake, "GET", "/v1/me", sub=BOB)
    assert status == 200
    assert [r["exchangeId"] for r in payload["rooms"]] == [eid]
    assert payload["rooms"][0]["isHost"] is False
    assert payload["sub"] == BOB

    # Removal authorization.
    status, payload, _ = call(
        fake, "DELETE", f"/v1/exchanges/{eid}/members/{CARA}", sub=BOB
    )
    assert status == 403
    status, payload, _ = call(
        fake, "DELETE", f"/v1/exchanges/{eid}/members/{HOST}", sub=HOST
    )
    assert status == 403 and payload["error"]["code"] == "HOST_CANNOT_LEAVE"
    status, payload, _ = call(
        fake, "DELETE", f"/v1/exchanges/{eid}/members/{CARA}", sub=HOST
    )
    assert status == 200 and payload == {"ok": True}
    status, payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}", sub=HOST)
    assert payload["exchange"]["memberCount"] == 2
    assert all(m["sub"] != CARA for m in payload["exchange"]["members"])

    # Auth / routing / validation errors.
    status, payload, _ = call(fake, "GET", "/v1/me")
    assert status == 401 and payload["error"]["code"] == "UNAUTHENTICATED"
    status, payload, _ = call(fake, "GET", "/v1/unknown", sub=HOST)
    assert status == 404
    status, payload, _ = call(fake, "GET", "/v1/exchanges/bad#id", sub=HOST)
    assert status == 400
    status, payload, _ = call(
        fake, "POST", "/v1/exchanges", {"name": "X", "budgetInr": -1, "shipByDate": "2026-12-24"}, sub=HOST
    )
    assert status == 400
    status, payload, _ = call(
        fake,
        "POST",
        "/v1/exchanges",
        {"name": "X", "budgetInr": 100, "shipByDate": "2026-12-24"},
        sub=HOST,
    )
    assert status == 201
    status, payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/join", {"displayName": "Bob"}, sub=BOB
    )
    assert status == 409 and payload["error"]["code"] == "ALREADY_MEMBER"

    # Conditional conflict mapping on draw.
    fake.fail_next_method = "draw_atomic"
    status, payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/draw", {"name": "x"}, sub=HOST
    )
    # 2 members < 3 -> impossible draw before transaction; so test draw conflict on a 3-member exchange.
    assert status == 422
    _join(fake, eid, DAN, "Dan")
    fake.fail_next_method = "draw_atomic"
    status, payload, _ = call(fake, "POST", f"/v1/exchanges/{eid}/draw", sub=HOST)
    assert status == 409 and payload["error"]["code"] == "STALE_STATE"


def test_draw_impossible_reports_blind_bottleneck():
    fake = FakeStore()
    eid, _ = _create_exchange(fake)
    _join(fake, eid, BOB, "Bob")
    _join(fake, eid, CARA, "Cara")
    # Make the draw impossible: host cannot gift anyone.
    status, payload, _ = call(
        fake,
        "PUT",
        f"/v1/exchanges/{eid}/rules",
        {
            "addExclusions": [
                {"fromSub": HOST, "toSub": BOB},
                {"fromSub": HOST, "toSub": CARA},
            ]
        },
        sub=HOST,
    )
    assert status == 200
    assert payload["exchange"]["analysis"]["feasible"] is False
    assert payload["exchange"]["analysis"]["bottleneck"]["violatingGivers"] == 1
    assert len(payload["exchange"]["analysis"]["restorableBy"]) == 2
    status, payload, _ = call(fake, "POST", f"/v1/exchanges/{eid}/draw", sub=HOST)
    assert status == 422 and payload["error"]["code"] == "IMPOSSIBLE_DRAW"
    assert payload["error"]["details"]["bottleneck"]["violatingGivers"] == 1
    assert "Bob" not in json.dumps(payload["error"])  # blind counts only


def test_two_cycle_rule_blocks_two_member_repair():
    # Three-member exchange with banTwoCycles: after dropping one member, the
    # remaining two can only swap (2-cycle), so repair must be refused.
    fake = FakeStore()
    eid, _ = _create_exchange(fake)
    _join(fake, eid, BOB, "Bob")
    _join(fake, eid, CARA, "Cara")
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/rules", {"banTwoCycles": True}, sub=HOST
    )
    assert status == 200
    status, payload, _ = call(fake, "POST", f"/v1/exchanges/{eid}/draw", sub=HOST)
    assert status == 200
    before = _assignments(fake, eid)
    status, payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/dropout", {"memberSub": CARA}, sub=HOST
    )
    assert status == 422 and payload["error"]["code"] == "MANUAL_HOST_RESET_REQUIRED"
    assert payload["error"]["details"]["reason"] == "TWO_CYCLE_BLOCKED"
    assert _assignments(fake, eid) == before
