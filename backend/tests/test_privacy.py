from __future__ import annotations

import json

from api_helpers import call
from fake_store import FakeStore
from handlers.logging import ALLOWED_LOG_FIELDS, LogSink, build_log_record
from handlers.router import handle_event
from api_helpers import make_event, NOW


HOST = "priv-host"
MEMBERS = ["priv-host", "priv-bob", "priv-cara", "priv-dan"]
DISPLAY = {
    "priv-host": "Host Person",
    "priv-bob": "Bob Person",
    "priv-cara": "Cara Person",
    "priv-dan": "Dan Person",
}


def test_structured_logger_drops_non_whitelisted_fields():
    record = build_log_record(
        "request",
        {
            "route": "GET /v1/exchanges/{id}",
            "status": 200,
            "latencyMs": 1.5,
            "receiverSub": "victim-sub",
            "giverSub": "giver-sub",
            "wishlistItems": [{"title": "Secret Item"}],
            "shippingNote": "Hidden address",
            "sub": "priv-bob",
            "email": "bob@example.com",
            "pairs": [("a", "b")],
            "displayName": "Bob Person",
            "eventType": "spoofed",
        },
    )
    assert set(record.keys()) <= {"eventType"} | ALLOWED_LOG_FIELDS
    serialized = json.dumps(record)
    for forbidden in (
        "victim-sub",
        "giver-sub",
        "Secret Item",
        "Hidden address",
        "priv-bob",
        "bob@example.com",
        "Bob Person",
        "pairs",
    ):
        assert forbidden not in serialized
    assert record["eventType"] == "request"
    assert record["route"] == "GET /v1/exchanges/{id}"


def _setup_drawn_exchange(fake, sink):
    status, payload, _ = call(
        fake,
        "POST",
        "/v1/exchanges",
        {
            "name": "Private Exchange",
            "budgetInr": 1000,
            "shipByDate": "2026-12-24",
            "displayName": DISPLAY[HOST],
        },
        sub=HOST,
        log_sink=sink,
    )
    assert status == 201
    eid = payload["exchange"]["exchangeId"]
    # Host has a private wishlist too (allowed to see own).
    call(
        fake,
        "PUT",
        f"/v1/exchanges/{eid}/wishlist",
        {"wishlistItems": [{"title": "Host Own Wish"}]},
        sub=HOST,
        log_sink=sink,
    )
    for sub in MEMBERS[1:]:
        status, _, _ = call(
            fake,
            "POST",
            f"/v1/exchanges/{eid}/join",
            {"displayName": DISPLAY[sub], "city": "Mumbai"},
            sub=sub,
            log_sink=sink,
        )
        assert status == 200
    # Give Bob a uniquely identifying wishlist.
    call(
        fake,
        "PUT",
        f"/v1/exchanges/{eid}/wishlist",
        {
            "wishlistItems": [{"title": "Member Secret Item 9000"}],
            "shippingNote": "Private shipping note 9000",
            "addressLine": "Private address 9000",
        },
        sub="priv-bob",
        log_sink=sink,
    )
    status, payload, _ = call(
        fake, "PUT", f"/v1/exchanges/{eid}/rules", {}, sub=HOST, log_sink=sink
    )
    assert status == 200
    status, _, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/draw", sub=HOST, log_sink=sink
    )
    assert status == 200
    return eid


def test_host_endpoints_never_expose_pairs_or_other_wishlists():
    fake = FakeStore()
    sink = LogSink()
    eid = _setup_drawn_exchange(fake, sink)

    # Host GET exchange after draw.
    status, host_view, _ = call(
        fake, "GET", f"/v1/exchanges/{eid}", sub=HOST, log_sink=sink
    )
    assert status == 200
    host_json = json.dumps(host_view)
    assert "Member Secret Item 9000" not in host_json
    assert "Private shipping note 9000" not in host_json
    assert "Private address 9000" not in host_json
    assert "receiverSub" not in host_json
    assert "giverSub" not in host_json
    assert "ASSIGN#" not in host_json
    assert '"matching"' not in host_json
    # Host still sees their own wishlist.
    assert host_view["exchange"]["myWishlist"]["wishlistItems"] == [
        {"title": "Host Own Wish"}
    ]
    # Analysis blind fields only (analysis is None post-draw, but check keys).
    for member in host_view["exchange"]["members"]:
        assert set(member.keys()) == {"sub", "displayName", "city", "isHost", "status"}

    # Member GET exchange also never includes another member's wishlist.
    status, bob_view, _ = call(
        fake, "GET", f"/v1/exchanges/{eid}", sub="priv-bob", log_sink=sink
    )
    assert status == 200
    bob_json = json.dumps(bob_view)
    assert bob_view["exchange"]["analysis"] is None
    assert "Member Secret Item 9000" in bob_json  # Bob's own myWishlist
    assert "Host Own Wish" not in bob_json

    # Audit feed is blind.
    status, audit_payload, _ = call(
        fake, "GET", f"/v1/exchanges/{eid}/audit", sub=HOST, log_sink=sink
    )
    assert status == 200
    audit_json = json.dumps(audit_payload)
    assert "Member Secret Item 9000" not in audit_json
    assert "receiverSub" not in audit_json
    assert "priv-bob" not in audit_json
    for event in audit_payload["events"]:
        assert set(event.keys()) <= {
            "eventType",
            "drawVersion",
            "createdAt",
            "activeCount",
            "boughtCount",
            "edgesFlipped",
            "unaffectedCount",
            "droppedCount",
        }

    # Archive response never exposes pairs; fault response leaves them hidden.
    status, archive_payload, _ = call(
        fake, "POST", f"/v1/exchanges/{eid}/archive", {"year": 2026}, sub=HOST, log_sink=sink
    )
    assert status == 200
    assert "receiverSub" not in json.dumps(archive_payload)

    # Stored audit items themselves contain no subs, names, or wishlist text.
    audit_items = fake.find_items(f"EX#{eid}", "AUDIT#")
    assert audit_items
    allowed_audit_keys = {
        "PK",
        "SK",
        "entity",
        "eventType",
        "drawVersion",
        "createdAt",
        "activeCount",
        "boughtCount",
        "edgesFlipped",
        "unaffectedCount",
        "droppedCount",
        "ttl",
    }
    for item in audit_items:
        assert set(item.keys()) <= allowed_audit_keys
        text = json.dumps(item)
        for sub in MEMBERS:
            assert sub not in text
        for display in DISPLAY.values():
            assert display not in text
        assert "Member Secret Item 9000" not in text
        assert "Private shipping note 9000" not in text

    # Request logs contain none of the sensitive values.
    assert sink.records
    log_text = json.dumps(sink.records)
    for marker in (
        "Member Secret Item 9000",
        "Private shipping note 9000",
        "Private address 9000",
        "priv-bob",
        "priv-cara",
        "priv-dan",
        "Host Person",
        "receiver",
    ):
        assert marker not in log_text
    for record in sink.records:
        assert set(record.keys()) <= {"eventType"} | ALLOWED_LOG_FIELDS


def test_my_match_wishlist_access_is_limited_to_assigned_giver():
    fake = FakeStore()
    sink = LogSink()
    eid = _setup_drawn_exchange(fake, sink)
    rows = fake.find_items(f"EX#{eid}", "ASSIGN#")
    giver_of_bob = next(r["giverSub"] for r in rows if r["receiverSub"] == "priv-bob")

    for sub in MEMBERS:
        status, payload, _ = call(
            fake, "GET", f"/v1/exchanges/{eid}/my-match", sub=sub, log_sink=sink
        )
        assert status == 200
        text = json.dumps(payload)
        if sub == giver_of_bob:
            assert "Member Secret Item 9000" in text
            assert "Private shipping note 9000" in text
        else:
            assert "Member Secret Item 9000" not in text
            assert "Private shipping note 9000" not in text


def test_analysis_counts_are_blind_engine_outputs():
    fake = FakeStore()
    eid_status = call(
        fake,
        "POST",
        "/v1/exchanges",
        {"name": "Blind Math", "budgetInr": 500, "shipByDate": "2026-12-24"},
        sub=HOST,
    )
    assert eid_status[0] == 201
    eid = eid_status[1]["exchange"]["exchangeId"]
    for sub, name in [("p2", "P2"), ("p3", "P3"), ("p4", "P4")]:
        call(fake, "POST", f"/v1/exchanges/{eid}/join", {"displayName": name}, sub=sub)
    status, payload, _ = call(fake, "GET", f"/v1/exchanges/{eid}", sub=HOST)
    assert status == 200
    analysis = payload["exchange"]["analysis"]
    assert analysis["feasible"] is True
    assert isinstance(analysis["forcedPairCount"], int)
    assert isinstance(analysis["deadEdgeCount"], int)
    serialized = json.dumps(analysis)
    assert "forcedPairs" not in serialized and "deadEdges" not in serialized
    assert "receiverSub" not in serialized
    # Candidate/rule references are member labels (rules), not selected pairs.
    for cand in analysis["candidateRules"]:
        assert set(cand.keys()) <= {
            "fromSub",
            "toSub",
            "fromName",
            "toName",
            "lostDraws",
            "structuralScore",
        }
