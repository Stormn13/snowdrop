"""Live end-to-end smoke tests for Secret Santa, Sorted.

Drives the deployed API through the full demo sandbox flow and, when credentials
are supplied, the real Cognito-authenticated flow. Uses only the standard library.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

API = (os.environ.get("SMOKE_API_URL") or "").rstrip("/")
REGION = os.environ.get("SMOKE_REGION") or "ap-south-1"
CLIENT_ID = os.environ.get("SMOKE_CLIENT_ID") or ""
DEMO_HOST = "demo:host"
DEMO_MEERA = "demo:meera"
DEMO_ROHAN = "demo:rohan"
DEMO_KABIR = "demo:kabir"
DEMO_PERSONAS = [
    "demo:host",
    "demo:meera",
    "demo:kabir",
    "demo:ananya",
    "demo:rohan",
    "demo:isha",
]

CHECKS = 0
FAILURES: list[str] = []


def check(condition: bool, message: str) -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(message)
        print(f"  FAIL: {message}")
    else:
        print(f"  ok: {message}")


def require(condition: bool, message: str) -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(message)
        raise SystemExit(f"Fatal smoke failure: {message}")


def http(
    method: str,
    path: str,
    body: object | None = None,
    token: str | None = None,
    persona: str | None = None,
    base: str | None = None,
    origin: str | None = None,
) -> tuple[int, dict, dict]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if persona:
        headers["X-Demo-Persona"] = persona
    if origin:
        headers["Origin"] = origin
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        (base or API) + path, data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            raw = response.read().decode("utf-8")
            payload = json.loads(raw) if raw else {}
            return response.status, payload, dict(response.headers)
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8")
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"raw": raw[:300]}
        return error.code, payload, dict(error.headers)


def expect(
    status: int,
    method: str,
    path: str,
    body: object | None = None,
    token: str | None = None,
    persona: str | None = None,
    label: str = "",
    origin: str | None = None,
) -> tuple[dict, dict]:
    code, payload, headers = http(method, path, body, token, persona, origin=origin)
    require(
        code == status,
        f"{label or method + ' ' + path} expected {status}, got {code}: {json.dumps(payload)[:300]}",
    )
    return payload, headers


def demo_flow() -> str:
    print("\n== Demo sandbox flow ==")
    created, headers = expect(
        201,
        "POST",
        "/demo/sessions",
        {},
        label="create demo session",
        origin="http://localhost:5173",
    )
    sid = created["sessionId"]
    print(f"  sessionId: {sid}")
    exchange = created["exchange"]
    base = f"/demo/sessions/{sid}"
    personas = created["personas"]
    check(len(personas) == 6, "six seeded personas")
    check({p["sub"] for p in personas} == set(DEMO_PERSONAS), "expected persona roster")
    check(exchange["mode"] == "demo", "demo mode flag")
    check(exchange["isHost"] is True, "host view returned for session creation")
    check(exchange["analysis"]["feasible"] is True, "sandbox seeded feasible")
    check(exchange["pastYears"] == [
        {"year": 2025, "pairCount": 6},
        {"year": 2024, "pairCount": 6},
    ], "2024+2025 blind history present")
    base_count = exchange["analysis"]["validDrawCount"]
    require(
        isinstance(base_count, int) and base_count > 0,
        "valid draw count is a positive integer",
    )
    check("access-control-allow-origin" in {k.lower() for k in headers}, "CORS header present on demo response")

    # Year toggle changes the math live.
    updated, _ = expect(
        200,
        "PUT",
        f"{base}/rules",
        {"excludedYears": [2024]},
        persona=DEMO_HOST,
        label="toggle 2024 exclusions",
    )
    analysis = updated["exchange"]["analysis"]
    check(analysis["validDrawCount"] < base_count, "2024 toggle reduces valid draws")
    year_rules = [r for r in analysis["ruleDamage"] if r["kind"] == "YEAR"]
    check(
        len(year_rules) == 1
        and year_rules[0]["year"] == 2024
        and year_rules[0]["lostDraws"] == base_count - analysis["validDrawCount"],
        "year rule damage matches count delta",
    )

    # 2-cycle rule: exact constrained count for 6 members.
    banned, _ = expect(
        200,
        "PUT",
        f"{base}/rules",
        {"banTwoCycles": True, "excludedYears": []},
        persona=DEMO_HOST,
        label="toggle banTwoCycles",
    )
    b_analysis = banned["exchange"]["analysis"]
    check(b_analysis["countMode"] == "EXACT_BACKTRACK_2CYCLE", "exact 2-cycle count mode")
    check(b_analysis["upperBound"] is False, "exact count is not flagged upper bound")
    check(b_analysis["feasible"] is True, "feasible with no-mutual-swaps")
    check(b_analysis["validDrawCount"] < base_count, "2-cycle ban reduces valid draws")

    reset, _ = expect(
        200,
        "PUT",
        f"{base}/rules",
        {"banTwoCycles": False, "excludedYears": []},
        persona=DEMO_HOST,
        label="reset rules",
    )
    check(reset["exchange"]["analysis"]["validDrawCount"] == base_count, "resetting rules restores count")

    # Non-host restrictions + privacy.
    err, _ = expect(
        403,
        "PUT",
        f"{base}/rules",
        {"banTwoCycles": True},
        persona=DEMO_MEERA,
        label="non-host rule edit forbidden",
    )
    check(err["error"]["code"] == "FORBIDDEN", "non-host rules error code")

    meera_view, _ = expect(
        200, "GET", base, persona=DEMO_MEERA, label="Meera view"
    )
    meera_text = json.dumps(meera_view)
    meera_ex = meera_view["exchange"]
    check(meera_ex["isHost"] is False, "Meera is not host")
    check(meera_ex["analysis"] is None, "math panel hidden from non-host")
    check("receiverSub" not in meera_text and "ASSIGN#" not in meera_text, "no pair fields in member view")
    check("Mechanical keyboard keycap set" not in meera_text, "other member wishlist hidden from Meera")
    check("Handmade ceramic mug" in meera_text, "Meera sees her own wishlist")

    # Negative demo scope guards.
    err, _ = expect(
        403,
        "PUT",
        f"{base}/rules",
        {"exchangeId": "EX#real"},
        persona=DEMO_HOST,
        label="demo rejects EX# body id",
    )
    check(err["error"]["code"] == "DEMO_SCOPE_VIOLATION", "demo scope violation code (body)")
    code = http(
        "GET", "/demo/sessions/EX%23real", persona=DEMO_HOST
    )[0]
    check(code == 403, "demo rejects EX# in path")
    code = http("GET", "/v1/me")[0]
    check(code == 401, "real mode /v1/me requires JWT")

    # Draw.
    meera_draw_attempt, _ = expect(
        403, "POST", f"{base}/draw", persona=DEMO_MEERA, label="non-host draw forbidden"
    )
    check(meera_draw_attempt["error"]["code"] == "FORBIDDEN", "non-host draw forbidden code")
    draw, _ = expect(
        200, "POST", f"{base}/draw", persona=DEMO_HOST, label="host draw"
    )
    check(draw["audit"]["eventType"] == "DRAW", "draw audit event type")
    check(draw["audit"]["activeCount"] == 6, "draw audit active count")
    check(draw["drawVersion"] == 1, "draw version 1")
    dup, _ = expect(
        409, "POST", f"{base}/draw", persona=DEMO_HOST, label="second draw rejected"
    )
    check(dup["error"]["code"] == "ALREADY_DRAWN", "second draw ALREADY_DRAWN")

    # Host view and audit stay blind.
    host_view, _ = expect(200, "GET", base, persona=DEMO_HOST, label="host view after draw")
    host_text = json.dumps(host_view)
    check(host_view["exchange"]["analysis"] is None, "analysis null after draw")
    check("receiverSub" not in host_text and "ASSIGN#" not in host_text, "no pair fields in host view")
    check("Handmade ceramic mug" not in host_text, "host cannot see Meera's wishlist")

    # Post-draw wishlist marker for privacy check.
    marker = "Smoke Secret Wishlist 4242"
    wish, _ = expect(
        200,
        "PUT",
        f"{base}/wishlist",
        {
            "wishlistItems": [{"title": marker, "priceInr": 700}],
            "shippingNote": "Smoke note 4242",
            "addressLine": "Smoke addr 4242",
        },
        persona=DEMO_KABIR,
        label="Kabir wishlist update",
    )
    check(wish["myWishlist"]["wishlistItems"][0]["title"] == marker, "wishlist saved")

    receiver_names: dict[str, str] = {}
    giver_of_kabir = None
    giver_of_meera = None
    persona_by_sub = {p["sub"]: p for p in personas}
    for sub in DEMO_PERSONAS:
        match_payload, _ = expect(
            200, "GET", f"{base}/my-match", persona=sub, label=f"my-match for {sub}"
        )
        match = match_payload["match"]
        receiver_names[sub] = match["receiverDisplayName"]
        check(
            match["receiverDisplayName"] != persona_by_sub[sub]["displayName"],
            f"{sub} not matched to self",
        )
        text = json.dumps(match_payload)
        if match["receiverDisplayName"] == "Kabir":
            giver_of_kabir = sub
            check(marker in text and "Smoke note 4242" in text, "assigned giver sees Kabir wishlist")
        else:
            check(marker not in text and "Smoke note 4242" not in text, f"{sub} cannot see Kabir wishlist")
        if match["receiverDisplayName"] == "Meera":
            giver_of_meera = sub
            check("Handmade ceramic mug" in text, "assigned giver sees Meera wishlist")
    check(len(set(receiver_names.values())) == 6, "match cards form a bijection")
    require(giver_of_kabir is not None and giver_of_meera is not None, "found assigned givers")

    # Gift-bought toggle.
    bought, _ = expect(
        200,
        "PUT",
        f"{base}/gift-bought",
        {"bought": True},
        persona=DEMO_MEERA,
        label="mark gift bought",
    )
    check(bought == {"giftBought": True, "boughtCount": 1}, "bought count increments")
    unbought, _ = expect(
        200,
        "PUT",
        f"{base}/gift-bought",
        {"bought": False},
        persona=DEMO_MEERA,
        label="unmark gift bought",
    )
    check(unbought["boughtCount"] == 0, "bought count decrements")

    # Dropout repair.
    repaired, _ = expect(
        200,
        "POST",
        f"{base}/dropout",
        {"memberSub": DEMO_ROHAN},
        persona=DEMO_HOST,
        label="dropout repair",
    )
    check(repaired["result"] == "REPAIRED", "repair result")
    check(repaired["drawVersion"] == 2, "repair bumps drawVersion")
    check(repaired["audit"]["eventType"] == "REPAIR", "repair audit event")
    check(repaired["audit"]["activeCount"] == 5, "repair active count 5")
    check(
        repaired["edgesFlipped"] + repaired["unaffectedCount"] == 5,
        "repair metrics sum to active count",
    )
    check("receiverSub" not in json.dumps(repaired), "repair response blind")
    dropped_view, _ = expect(
        403, "GET", base, persona=DEMO_ROHAN, label="dropped persona rejected"
    )
    check(dropped_view["error"]["code"] == "FORBIDDEN", "dropped persona forbidden")

    # Archive.
    archive, _ = expect(
        200,
        "POST",
        f"{base}/archive",
        {"year": 2026},
        persona=DEMO_HOST,
        label="archive demo run",
    )
    check(archive["pairCount"] == 5, "archive pair count 5")
    after_archive, _ = expect(200, "GET", base, persona=DEMO_HOST, label="view after archive")
    check(
        {"year": 2026, "pairCount": 5} in after_archive["exchange"]["pastYears"],
        "2026 history shown as blind counts",
    )
    check("receiverSub" not in json.dumps(archive), "archive response blind")

    # Audit feed.
    audit, _ = expect(
        200,
        "GET",
        f"{base}/audit?limit=20",
        persona=DEMO_HOST,
        label="audit feed",
    )
    event_types = {e["eventType"] for e in audit["events"]}
    check({"DRAW", "REPAIR", "ARCHIVE"} <= event_types, "audit feed has DRAW, REPAIR, ARCHIVE")
    audit_text = json.dumps(audit)
    for forbidden in ("receiverSub", marker, "Smoke note 4242", "receiver", "demo:meera"):
        check(forbidden not in audit_text, f"audit feed hides {forbidden}")
    for event in audit["events"]:
        check(
            set(event.keys())
            <= {
                "eventType",
                "drawVersion",
                "createdAt",
                "activeCount",
                "boughtCount",
                "edgesFlipped",
                "unaffectedCount",
                "droppedCount",
            },
            "audit event has whitelisted keys only",
        )
    return sid


def cognito_auth(action: str, payload: dict) -> dict:
    base = f"https://cognito-idp.{REGION}.amazonaws.com/"
    headers = {
        "Content-Type": "application/x-amz-json-1.1",
        "X-Amz-Target": f"AWSCognitoIdentityProviderService.{action}",
    }
    body = json.dumps({"ClientId": CLIENT_ID, **payload}).encode("utf-8")
    request = urllib.request.Request(base, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8")
        raise RuntimeError(f"Cognito {action} failed ({error.code}): {detail[:300]}")


def sign_in(email: str, password: str) -> str:
    data = cognito_auth(
        "InitiateAuth",
        {
            "AuthFlow": "USER_PASSWORD_AUTH",
            "AuthParameters": {"USERNAME": email, "PASSWORD": password},
        },
    )
    result = data.get("AuthenticationResult") or {}
    token = result.get("IdToken")
    if not token:
        raise RuntimeError(f"Sign-in returned no IdToken for {email}: {data}")
    return token


def real_flow() -> None:
    host_email = os.environ.get("SMOKE_HOST_EMAIL", "")
    if not host_email:
        print("\n== Real mode skipped (no SMOKE_HOST_EMAIL/PASSWORD) ==")
        return
    print("\n== Real mode Cognito JWT flow ==")
    host_token = sign_in(host_email, os.environ["SMOKE_HOST_PASSWORD"])
    f1_token = sign_in(
        os.environ["SMOKE_FRIEND1_EMAIL"], os.environ["SMOKE_FRIEND1_PASSWORD"]
    )
    f2_token = sign_in(
        os.environ["SMOKE_FRIEND2_EMAIL"], os.environ["SMOKE_FRIEND2_PASSWORD"]
    )

    me, _ = expect(200, "GET", "/v1/me", token=host_token, label="real /v1/me")
    check(me["sub"] and me["email"] == host_email, "verified JWT identity returned")
    host_sub = me["sub"]

    created, _ = expect(
        201,
        "POST",
        "/v1/exchanges",
        {
            "name": "Smoke Exchange",
            "budgetInr": 1000,
            "shipByDate": "2026-12-24",
            "displayName": "Smoke Host",
            "city": "Delhi",
        },
        token=host_token,
        label="create real exchange",
    )
    exchange = created["exchange"]
    eid = exchange["exchangeId"]
    check(exchange["isHost"] is True, "creator is host")
    check(exchange["analysis"]["feasible"] is False, "single member is infeasible")

    expect(
        200,
        "POST",
        f"/v1/exchanges/{eid}/join",
        {"displayName": "Smoke Friend 1", "city": "Mumbai"},
        token=f1_token,
        label="friend1 join",
    )
    joined, _ = expect(
        200,
        "POST",
        f"/v1/exchanges/{eid}/join",
        {"displayName": "Smoke Friend 2", "city": "Pune"},
        token=f2_token,
        label="friend2 join",
    )
    check(joined["exchange"]["memberCount"] == 3, "three members joined")

    host_view, _ = expect(
        200, "GET", f"/v1/exchanges/{eid}", token=host_token, label="host exchange view"
    )
    analysis = host_view["exchange"]["analysis"]
    check(analysis["feasible"] is True, "3-member exchange feasible")
    check(analysis["countMode"] == "EXACT_RYSER", "exact Ryser mode")
    check(analysis["validDrawCount"] == 2, "two derangements for 3 members")

    rules_resp, _ = expect(
        200,
        "PUT",
        f"/v1/exchanges/{eid}/rules",
        {"banTwoCycles": False},
        token=host_token,
        label="rules no-op update",
    )
    check(rules_resp["exchange"]["exclusions"] == [], "no exclusions yet")

    marker = "Smoke Secret Wishlist 4242"
    expect(
        200,
        "PUT",
        f"/v1/exchanges/{eid}/wishlist",
        {
            "wishlistItems": [{"title": marker, "priceInr": 450}],
            "shippingNote": "Smoke note 4242",
            "addressLine": "Smoke addr 4242",
        },
        token=f1_token,
        label="friend1 wishlist",
    )

    # Non-host cannot draw.
    err, _ = expect(
        403,
        "POST",
        f"/v1/exchanges/{eid}/draw",
        token=f2_token,
        label="non-host draw forbidden",
    )
    check(err["error"]["code"] == "FORBIDDEN", "non-host real draw forbidden code")
    draw, _ = expect(
        200,
        "POST",
        f"/v1/exchanges/{eid}/draw",
        token=host_token,
        label="host real draw",
    )
    check(draw["drawVersion"] == 1 and draw["audit"]["activeCount"] == 3, "real draw committed")
    dup, _ = expect(
        409,
        "POST",
        f"/v1/exchanges/{eid}/draw",
        token=host_token,
        label="second real draw rejected",
    )
    check(dup["error"]["code"] == "ALREADY_DRAWN", "second real draw ALREADY_DRAWN")

    host_after, _ = expect(
        200, "GET", f"/v1/exchanges/{eid}", token=host_token, label="host view after draw"
    )
    host_text = json.dumps(host_after)
    check("receiverSub" not in host_text and "ASSIGN#" not in host_text, "no pair fields in real host view")
    check(marker not in host_text, "host cannot see friend wishlist")

    seen_receivers: dict[str, str] = {}
    giver_of_f1 = None
    for label, token, own_name in [
        ("host", host_token, "Smoke Host"),
        ("friend1", f1_token, "Smoke Friend 1"),
        ("friend2", f2_token, "Smoke Friend 2"),
    ]:
        payload, _ = expect(
            200, "GET", f"/v1/exchanges/{eid}/my-match", token=token, label=f"real my-match {label}"
        )
        match = payload["match"]
        seen_receivers[label] = match["receiverDisplayName"]
        check(match["receiverDisplayName"] != own_name, f"{label} not matched to self")
        text = json.dumps(payload)
        if match["receiverDisplayName"] == "Smoke Friend 1":
            giver_of_f1 = label
            check(marker in text and "Smoke note 4242" in text, f"{label} (giver) sees friend1 wishlist")
        else:
            check(marker not in text and "Smoke note 4242" not in text, f"{label} cannot see friend1 wishlist")
    check(len(set(seen_receivers.values())) == 3, "real match cards form a bijection")

    bought, _ = expect(
        200,
        "PUT",
        f"/v1/exchanges/{eid}/gift-bought",
        {"bought": True},
        token=f1_token,
        label="real bought toggle on",
    )
    check(bought["boughtCount"] == 1, "real bought count 1")
    unbought, _ = expect(
        200,
        "PUT",
        f"/v1/exchanges/{eid}/gift-bought",
        {"bought": False},
        token=f1_token,
        label="real bought toggle off",
    )
    check(unbought["boughtCount"] == 0, "real bought count 0")

    f2_sub = None
    f2_me = http("GET", "/v1/me", token=f2_token)[1]
    if isinstance(f2_me, dict):
        f2_sub = f2_me.get("sub")
    repaired, _ = expect(
        200,
        "POST",
        f"/v1/exchanges/{eid}/dropout",
        {"memberSub": f2_sub},
        token=host_token,
        label="real dropout repair",
    )
    check(repaired["result"] == "REPAIRED", "real repair result")
    check(repaired["drawVersion"] == 2, "real repair drawVersion 2")
    check(repaired["audit"]["activeCount"] == 2, "real repair active count 2")
    dropped_match, _ = expect(
        403, "GET", f"/v1/exchanges/{eid}/my-match", token=f2_token, label="dropped member match forbidden"
    )
    check(dropped_match["error"]["code"] == "FORBIDDEN", "dropped member forbidden code")

    archive, _ = expect(
        200,
        "POST",
        f"/v1/exchanges/{eid}/archive",
        {"year": 2026},
        token=host_token,
        label="real archive",
    )
    check(archive["pairCount"] == 2, "real archive pair count 2")

    audit, _ = expect(
        200,
        "GET",
        f"/v1/exchanges/{eid}/audit?limit=20",
        token=host_token,
        label="real audit feed",
    )
    types = {e["eventType"] for e in audit["events"]}
    check({"DRAW", "REPAIR", "ARCHIVE"} <= types, "real audit feed has events")
    audit_text = json.dumps(audit)
    for forbidden in ("receiverSub", marker, "Smoke note 4242", host_sub):
        check(forbidden not in audit_text, f"real audit hides {forbidden}")

    rooms, _ = expect(200, "GET", "/v1/me", token=host_token, label="my rooms after create")
    check(any(r["exchangeId"] == eid for r in rooms["rooms"]), "GSI1 my-rooms lists created exchange")
    check(
        any(r["exchangeId"] == eid and r["isHost"] is False for r in http("GET", "/v1/me", token=f1_token)[1]["rooms"]),
        "GSI1 my-rooms lists joined exchange for member",
    )
    code = http("GET", "/v1/me")[0]
    check(code == 401, "real /v1/me still requires JWT")
    print(f"  real exchangeId: {eid}")
    print(f"  giver of friend1: {giver_of_f1}")


def main() -> int:
    if not API:
        print("SMOKE_API_URL is not set.")
        return 2
    print(f"Smoke testing {API} (region {REGION})")
    sid = demo_flow()
    print(f"DEMO_SID={sid}")
    real_flow()
    print(f"\n== Summary: {CHECKS} checks, {len(FAILURES)} failures ==")
    if FAILURES:
        for failure in FAILURES:
            print(f" - {failure}")
        return 1
    print("ALL SMOKE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
