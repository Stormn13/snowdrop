from __future__ import annotations

import json
import re
from datetime import timedelta

import pytest

from api_helpers import NOW, call
from fake_store import FakeStore
from handlers.errors import ApiError
from handlers.store import Scope, assert_demo_partition
from engine.model import validate_matching

HOST = "demo:host"
MEERA = "demo:meera"
KABIR = "demo:kabir"
ANANYA = "demo:ananya"
ROHAN = "demo:rohan"
ISHA = "demo:isha"
ALL_PERSONAS = [HOST, MEERA, KABIR, ANANYA, ROHAN, ISHA]


def _create(fake):
    status, payload, _ = call(fake, "POST", "/demo/sessions", {})
    assert status == 201, payload
    return payload


def _assert_only_demo_keys_and_ttl(fake):
    items = fake.all_items()
    assert items
    for item in items:
        pk = item["PK"]
        assert pk.startswith("DEMO#") or pk.startswith("DEMO_SERIES#"), pk
        assert not pk.startswith("EX#")
        assert not pk.startswith("SERIES#")
        assert "ttl" in item
        assert isinstance(item["ttl"], int)
        assert "GSI1PK" not in item


def test_demo_session_creation_seeds_sandbox_under_demo_keys():
    fake = FakeStore()
    payload = _create(fake)
    sid = payload["sessionId"]
    assert re.fullmatch(r"[0-9a-f]{24}", sid)
    assert payload["expiresAt"].endswith("Z")
    assert len(payload["personas"]) == 6
    assert {p["sub"] for p in payload["personas"]} == set(ALL_PERSONAS)
    exchange = payload["exchange"]
    assert exchange["mode"] == "demo"
    assert exchange["isHost"] is True
    assert exchange["analysis"]["feasible"] is True
    assert exchange["analysis"]["countMode"] == "EXACT_RYSER"
    assert exchange["pastYears"] == [
        {"year": 2025, "pairCount": 6},
        {"year": 2024, "pairCount": 6},
    ]
    assert len(exchange["exclusions"]) == 4
    expected_ttl = int(NOW.timestamp()) + 7200
    items = fake.all_items()
    assert len(items) == 23  # meta + 6 members + 4 exclusions + 12 history rows
    assert all(item["ttl"] == expected_ttl for item in items)
    _assert_only_demo_keys_and_ttl(fake)
    # No real-mode keys exist at all.
    assert not any(
        item["PK"].startswith("EX#") or item["PK"].startswith("SERIES#")
        for item in items
    )


def test_demo_rules_year_toggle_math_and_host_only_actions():
    fake = FakeStore()
    payload = _create(fake)
    sid = payload["sessionId"]
    base_count = payload["exchange"]["analysis"]["validDrawCount"]
    assert base_count is not None and base_count > 0

    # Year toggle changes the math via same engine.
    status, updated, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/rules",
        {"excludedYears": [2024]},
        persona=HOST,
    )
    assert status == 200, updated
    analysis_2024 = updated["exchange"]["analysis"]
    assert updated["exchange"]["excludedYears"] == [2024]
    assert analysis_2024["validDrawCount"] < base_count
    year_rules = [r for r in analysis_2024["ruleDamage"] if r["kind"] == "YEAR"]
    assert year_rules and year_rules[0]["year"] == 2024
    assert year_rules[0]["lostDraws"] == base_count - analysis_2024["validDrawCount"]
    assert analysis_2024["yearOptionDamage"][0]["year"] == 2025

    # Toggle banTwoCycles: exact constrained count; smaller than unconstrained.
    status, updated, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/rules",
        {"banTwoCycles": True, "excludedYears": []},
        persona=HOST,
    )
    assert status == 200, updated
    banned = updated["exchange"]["analysis"]
    assert banned["countMode"] == "EXACT_BACKTRACK_2CYCLE"
    assert banned["upperBound"] is False
    assert banned["validDrawCount"] < base_count
    assert banned["feasible"] is True

    # Non-host persona cannot edit rules or draw.
    status, err, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/rules",
        {"banTwoCycles": False},
        persona=MEERA,
    )
    assert status == 403 and err["error"]["code"] == "FORBIDDEN"
    status, err, _ = call(
        fake, "POST", f"/demo/sessions/{sid}/draw", persona=MEERA
    )
    assert status == 403
    _assert_only_demo_keys_and_ttl(fake)


def test_demo_full_flow_draw_match_dropout_archive_audit():
    fake = FakeStore()
    payload = _create(fake)
    sid = payload["sessionId"]

    # Draw as host.
    status, draw_payload, _ = call(
        fake, "POST", f"/demo/sessions/{sid}/draw", persona=HOST
    )
    assert status == 200, draw_payload
    assert draw_payload["audit"]["eventType"] == "DRAW"
    assert draw_payload["audit"]["activeCount"] == 6
    status, err, _ = call(fake, "POST", f"/demo/sessions/{sid}/draw", persona=HOST)
    assert status == 409 and err["error"]["code"] == "ALREADY_DRAWN"

    # Draw assignments are real engine output under DEMO# keys.
    assign_rows = fake.find_items(f"DEMO#{sid}", "ASSIGN#")
    assert len(assign_rows) == 6
    matching = {r["giverSub"]: r["receiverSub"] for r in assign_rows}
    validate_matching(ALL_PERSONAS, set(), matching, False)
    assert all("ttl" in r for r in assign_rows)

    # Member view after draw: no pairs, no other wishlists, no analysis.
    status, meera_view, _ = call(
        fake, "GET", f"/demo/sessions/{sid}", persona=MEERA
    )
    assert status == 200
    meera_json = json.dumps(meera_view)
    assert meera_view["exchange"]["isHost"] is False
    assert meera_view["exchange"]["analysis"] is None
    assert "receiverSub" not in meera_json and "ASSIGN#" not in meera_json
    assert "Mechanical keyboard keycap set" not in meera_json  # Kabir's wishlist
    assert "Handmade ceramic mug" in meera_json  # Meera's own myWishlist

    # Wishlist privacy through my-match.
    status, payload_m, _ = call(
        fake, "GET", f"/demo/sessions/{sid}/my-match", persona=MEERA
    )
    assert status == 200
    assert payload_m["match"]["receiverDisplayName"] != "Meera"
    giver_of_meera = next(g for g, r in matching.items() if r == MEERA)
    for persona in ALL_PERSONAS:
        status, match_payload, _ = call(
            fake, "GET", f"/demo/sessions/{sid}/my-match", persona=persona
        )
        assert status == 200
        text = json.dumps(match_payload)
        if persona == giver_of_meera:
            assert "Handmade ceramic mug" in text
        else:
            assert "Handmade ceramic mug" not in text

    # Gift-bought toggle.
    status, bought, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/gift-bought",
        {"bought": True},
        persona=MEERA,
    )
    assert status == 200 and bought == {"giftBought": True, "boughtCount": 1}
    status, unbought, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/gift-bought",
        {"bought": False},
        persona=MEERA,
    )
    assert status == 200 and unbought["boughtCount"] == 0

    # Dropout repair (no locks) via the same engine.
    status, repair_payload, _ = call(
        fake,
        "POST",
        f"/demo/sessions/{sid}/dropout",
        {"memberSub": ROHAN},
        persona=HOST,
    )
    assert status == 200 and repair_payload["result"] == "REPAIRED", repair_payload
    assert repair_payload["drawVersion"] == 2
    assert repair_payload["audit"]["eventType"] == "REPAIR"
    remaining = [p for p in ALL_PERSONAS if p != ROHAN]
    rows = fake.find_items(f"DEMO#{sid}", "ASSIGN#")
    assert len(rows) == 5
    repaired_matching = {r["giverSub"]: r["receiverSub"] for r in rows}
    validate_matching(remaining, set(), repaired_matching, False)
    assert all("ttl" in r for r in rows)

    # Dropped persona can no longer act.
    status, err, _ = call(fake, "GET", f"/demo/sessions/{sid}", persona=ROHAN)
    assert status == 403

    # Archive writes DEMO_SERIES# # HIST rows with TTL; response blind.
    status, archive_payload, _ = call(
        fake,
        "POST",
        f"/demo/sessions/{sid}/archive",
        {"year": 2026},
        persona=HOST,
    )
    assert status == 200 and archive_payload["pairCount"] == 5
    assert "receiverSub" not in json.dumps(archive_payload)
    hist = fake.find_items(f"DEMO_SERIES#{sid}", "HIST#2026#")
    assert len(hist) == 5
    assert all("ttl" in h for h in hist)
    status, view_payload, _ = call(
        fake, "GET", f"/demo/sessions/{sid}", persona=HOST
    )
    assert {"year": 2026, "pairCount": 5} in view_payload["exchange"]["pastYears"]

    # Audit feed is blind and newest-first.
    status, audit_payload, _ = call(
        fake, "GET", f"/demo/sessions/{sid}/audit", persona=HOST, query={"limit": "20"}
    )
    assert status == 200
    event_types = {e["eventType"] for e in audit_payload["events"]}
    assert {"DRAW", "REPAIR", "ARCHIVE"} <= event_types
    audit_text = json.dumps(audit_payload)
    for sub in ALL_PERSONAS:
        assert sub not in audit_text
    assert "Handmade ceramic mug" not in audit_text
    assert "receiverSub" not in audit_text

    # Entire sandbox still lives under DEMO# / DEMO_SERIES# with TTLs.
    _assert_only_demo_keys_and_ttl(fake)


def test_demo_rejects_real_keys_and_bad_identity():
    fake = FakeStore()
    payload = _create(fake)
    sid = payload["sessionId"]

    # Body carrying an EX#/SERIES# identifier -> 403 even with valid persona.
    status, err, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/rules",
        {"exchangeId": "EX#abc"},
        persona=HOST,
    )
    assert status == 403 and err["error"]["code"] == "DEMO_SCOPE_VIOLATION"
    status, err, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/rules",
        {"seriesId": "SERIES#abc"},
        persona=HOST,
    )
    assert status == 403 and err["error"]["code"] == "DEMO_SCOPE_VIOLATION"
    status, err, _ = call(
        fake,
        "PUT",
        f"/demo/sessions/{sid}/rules",
        {"banTwoCycles": True, "notes": "EX#sneaky"},
        persona=HOST,
    )
    assert status == 403 and err["error"]["code"] == "DEMO_SCOPE_VIOLATION"
    status, err, _ = call(
        fake,
        "GET",
        f"/demo/sessions/{sid}/audit",
        query={"exchangeId": "EX#abc"},
        persona=HOST,
    )
    assert status == 403 and err["error"]["code"] == "DEMO_SCOPE_VIOLATION"

    # Path attempting to address a real key -> 403 / invalid session -> 400.
    status, err, _ = call(fake, "GET", "/demo/sessions/EX%23abc", persona=HOST)
    assert status == 403 and err["error"]["code"] == "DEMO_SCOPE_VIOLATION"
    status, err, _ = call(fake, "GET", "/demo/sessions/SERIES%23abc", persona=HOST)
    assert status == 403 and err["error"]["code"] == "DEMO_SCOPE_VIOLATION"
    status, err, _ = call(fake, "GET", "/demo/sessions/not-a-valid-id", persona=HOST)
    assert status == 400 and err["error"]["code"] == "VALIDATION_ERROR"
    status, err, _ = call(
        fake, "GET", "/demo/sessions/000000000000000000000000", persona=HOST
    )
    assert status == 404 and err["error"]["code"] == "NOT_FOUND"

    # Identity header validation.
    status, err, _ = call(fake, "GET", f"/demo/sessions/{sid}")
    assert status == 403
    status, err, _ = call(
        fake, "GET", f"/demo/sessions/{sid}", persona="demo:nobody"
    )
    assert status == 403

    # Store/key guard rejects forged real-mode partitions under demo scope.
    with pytest.raises(ApiError) as exc:
        assert_demo_partition(Scope("demo", sid), "EX#forged")
    assert exc.value.status == 403
    with pytest.raises(ApiError) as exc:
        assert_demo_partition(Scope("demo", sid), "SERIES#forged")
    assert exc.value.status == 403
    demo_scope = Scope("demo", sid)
    with pytest.raises(ApiError) as exc:
        fake.create_exchange_atomic(
            demo_scope,
            {"PK": "EX#forged", "SK": "META"},
            {"PK": "EX#forged", "SK": "MEMBER#demo:host"},
        )
    assert exc.value.status == 403

    # Session expiry (TTL) is enforced at read time.
    later = NOW + timedelta(hours=3)
    status, err, _ = call(
        fake, "GET", f"/demo/sessions/{sid}", persona=HOST, now=later
    )
    assert status == 404 and err["error"]["code"] == "NOT_FOUND"


def test_demo_sessions_are_isolated_from_each_other():
    fake = FakeStore()
    first = _create(fake)
    sid1 = first["sessionId"]
    second = _create(fake)
    sid2 = second["sessionId"]
    assert sid1 != sid2
    status, _, _ = call(
        fake, "POST", f"/demo/sessions/{sid1}/draw", persona=HOST
    )
    assert status == 200
    # Second session is untouched.
    status, view2, _ = call(
        fake, "GET", f"/demo/sessions/{sid2}", persona=KABIR
    )
    assert status == 200
    assert view2["exchange"]["status"] == "OPEN"
    assert fake.find_items(f"DEMO#{sid2}", "ASSIGN#") == []
    assert len(fake.find_items(f"DEMO#{sid1}", "ASSIGN#")) == 6
    # Both sessions write only their own DEMO# partitions.
    for item in fake.all_items():
        assert item["PK"].startswith(f"DEMO#{sid1}") or item["PK"].startswith(
            f"DEMO_SERIES#{sid1}"
        ) or item["PK"].startswith(f"DEMO#{sid2}") or item["PK"].startswith(
            f"DEMO_SERIES#{sid2}"
        )
    _assert_only_demo_keys_and_ttl(fake)


def test_demo_archive_does_not_affect_real_series():
    fake = FakeStore()
    payload = _create(fake)
    sid = payload["sessionId"]
    call(fake, "POST", f"/demo/sessions/{sid}/draw", persona=HOST)
    status, _, _ = call(
        fake,
        "POST",
        f"/demo/sessions/{sid}/archive",
        {"year": 2026},
        persona=HOST,
    )
    assert status == 200
    # Only DEMO_SERIES# history exists; no real SERIES# or EX# items.
    assert fake.find_items("SERIES#") == []
    assert fake.find_items("EX#") == []
    assert len(fake.find_items(f"DEMO_SERIES#{sid}", "HIST#2026#")) == 6
