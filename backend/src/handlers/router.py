from __future__ import annotations

import base64
import json
import os
import time
from datetime import datetime
from urllib.parse import unquote

from . import auth
from .demo import create_demo_session
from .errors import ApiError
from .logging import emit_log
from .store import (
    Scope,
    Store,
    assert_demo_partition,
    member_key,
    meta_key,
)
from .util import is_valid_demo_session_id, is_valid_safe_id, utc_now
from . import workspace

UNEXPECTED_ERROR = {
    "error": {
        "code": "INTERNAL_ERROR",
        "message": "Internal server error.",
        "details": {},
    }
}


def _response(status: int, payload: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload, separators=(",", ":")),
    }


def _parse_body(event: dict) -> dict:
    raw = event.get("body")
    if raw is None:
        return {}
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw).decode("utf-8")
        except Exception:
            raise ApiError(400, "VALIDATION_ERROR", "Request body is not valid base64.")
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = raw.decode("utf-8")
        except Exception:
            raise ApiError(400, "VALIDATION_ERROR", "Request body is not valid UTF-8.")
    if raw in ("", None):
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        raise ApiError(400, "VALIDATION_ERROR", "Request body must be valid JSON.")
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ApiError(400, "VALIDATION_ERROR", "Request body must be a JSON object.")
    return parsed


def _path_and_method(event: dict) -> tuple[str, str]:
    request_context = event.get("requestContext") or {}
    http = request_context.get("http") or {}
    method = str(http.get("method") or event.get("httpMethod") or "GET").upper()
    path = event.get("rawPath") or http.get("path") or event.get("path") or "/"
    if not isinstance(path, str):
        path = "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    return path, method


def _segments(subpath: str) -> list[str]:
    return [unquote(part) for part in subpath.split("/") if part]


def _demo_meta_or_404(store, scope: Scope, now_dt: datetime) -> dict:
    meta = store.get_item(*meta_key(scope))
    if not meta:
        raise ApiError(404, "NOT_FOUND", "Demo session not found.")
    ttl = meta.get("ttl")
    if isinstance(ttl, (int, float)) and int(ttl) < int(now_dt.timestamp()):
        raise ApiError(404, "NOT_FOUND", "Demo session has expired.")
    return meta


def _dispatch_real(
    store,
    event: dict,
    method: str,
    path: str,
    body: dict,
    query: dict,
    now_dt: datetime,
) -> tuple[int, dict, str, str | None]:
    caller = auth.real_caller(event)
    sub = caller["sub"]

    if path == "/v1/me" and method == "GET":
        return 200, workspace.my_rooms(store, caller, now_dt), "GET /v1/me", None

    if path == "/v1/exchanges" and method == "POST":
        return (
            201,
            {"exchange": workspace.create_exchange(store, caller, body, now_dt)},
            "POST /v1/exchanges",
            None,
        )

    prefix = "/v1/exchanges/"
    if not path.startswith(prefix):
        raise ApiError(404, "NOT_FOUND", "Route not found.")
    rest = path[len(prefix):]
    if not rest:
        raise ApiError(404, "NOT_FOUND", "Route not found.")
    parts = rest.split("/", 1)
    exchange_id = unquote(parts[0])
    if not is_valid_safe_id(exchange_id):
        raise ApiError(400, "VALIDATION_ERROR", "Invalid exchange id.")
    scope = Scope("real", exchange_id)
    subpath = "/" + parts[1] if len(parts) > 1 and parts[1] else ""
    segs = _segments(subpath)

    route = f"{method} /v1/exchanges/{{id}}"
    if not segs:
        if method == "GET":
            return 200, {"exchange": workspace.get_exchange(store, scope, sub, now_dt)}, "GET /v1/exchanges/{id}", exchange_id
        if method == "DELETE":
            raise ApiError(404, "NOT_FOUND", "Route not found.")
    if segs == ["join"] and method == "POST":
        return 200, {"exchange": workspace.join_exchange(store, scope, caller, body, now_dt)}, "POST /v1/exchanges/{id}/join", exchange_id
    if segs == ["wishlist"] and method == "PUT":
        result = workspace.update_wishlist(store, scope, sub, body, now_dt)
        return 200, result, "PUT /v1/exchanges/{id}/wishlist", exchange_id
    if segs == ["rules"] and method == "PUT":
        result = workspace.update_rules(store, scope, sub, body, now_dt)
        return 200, {"exchange": result}, "PUT /v1/exchanges/{id}/rules", exchange_id
    if segs == ["draw"] and method == "POST":
        result = workspace.draw(store, scope, sub, now_dt)
        return 200, result, "POST /v1/exchanges/{id}/draw", exchange_id
    if segs == ["my-match"] and method == "GET":
        result = workspace.my_match(store, scope, sub, now_dt)
        return 200, result, "GET /v1/exchanges/{id}/my-match", exchange_id
    if segs == ["gift-bought"] and method == "PUT":
        result = workspace.set_gift_bought(store, scope, sub, body, now_dt)
        return 200, result, "PUT /v1/exchanges/{id}/gift-bought", exchange_id
    if segs == ["dropout"] and method == "POST":
        result = workspace.dropout(store, scope, sub, body, now_dt)
        return 200, result, "POST /v1/exchanges/{id}/dropout", exchange_id
    if segs == ["archive"] and method == "POST":
        result = workspace.archive(store, scope, sub, body, now_dt)
        return 200, result, "POST /v1/exchanges/{id}/archive", exchange_id
    if segs == ["audit"] and method == "GET":
        result = workspace.audit_feed(store, scope, sub, query.get("limit"), now_dt)
        return 200, result, "GET /v1/exchanges/{id}/audit", exchange_id
    if len(segs) == 2 and segs[0] == "members" and method == "DELETE":
        result = workspace.remove_member(store, scope, sub, segs[1], now_dt)
        return 200, result, "DELETE /v1/exchanges/{id}/members/{sub}", exchange_id
    raise ApiError(404, "NOT_FOUND", "Route not found.")


def _dispatch_demo(
    store,
    event: dict,
    method: str,
    path: str,
    body: dict,
    query: dict,
    now_dt: datetime,
) -> tuple[int, dict, str, str | None]:
    if path == "/demo/sessions" and method == "POST":
        auth.guard_demo_input(body, query)
        result = create_demo_session(store, now_dt)
        return 201, result, "POST /demo/sessions", result["sessionId"]

    prefix = "/demo/sessions/"
    if not path.startswith(prefix):
        raise ApiError(404, "NOT_FOUND", "Route not found.")
    rest = path[len(prefix):]
    if not rest:
        raise ApiError(404, "NOT_FOUND", "Route not found.")
    parts = rest.split("/", 1)
    sid = unquote(parts[0])
    if sid.startswith("EX#") or sid.startswith("SERIES#") or sid.startswith("DEMO_SERIES#"):
        raise ApiError(
            403,
            "DEMO_SCOPE_VIOLATION",
            "Demo endpoints may only access sandbox data.",
        )
    if not is_valid_demo_session_id(sid):
        raise ApiError(400, "VALIDATION_ERROR", "Invalid demo session id.")
    auth.guard_demo_input(body, query)
    scope = Scope("demo", sid)
    # Explicit scope assertion: demo keys may only ever be DEMO# / DEMO_SERIES#.
    assert_demo_partition(scope, scope.partition)
    _demo_meta_or_404(store, scope, now_dt)

    persona = auth.demo_caller(event)
    member = store.get_item(*member_key(scope, persona))
    if member is None:
        raise ApiError(403, "FORBIDDEN", "Unknown demo persona.")
    if member.get("status") != "ACTIVE":
        raise ApiError(403, "FORBIDDEN", "This demo persona is no longer active.")

    subpath = "/" + parts[1] if len(parts) > 1 and parts[1] else ""
    segs = _segments(subpath)

    if not segs and method == "GET":
        return 200, {"exchange": workspace.get_exchange(store, scope, persona, now_dt)}, "GET /demo/sessions/{id}", sid
    if segs == ["wishlist"] and method == "PUT":
        return 200, workspace.update_wishlist(store, scope, persona, body, now_dt), "PUT /demo/sessions/{id}/wishlist", sid
    if segs == ["rules"] and method == "PUT":
        return 200, {"exchange": workspace.update_rules(store, scope, persona, body, now_dt)}, "PUT /demo/sessions/{id}/rules", sid
    if segs == ["draw"] and method == "POST":
        return 200, workspace.draw(store, scope, persona, now_dt), "POST /demo/sessions/{id}/draw", sid
    if segs == ["my-match"] and method == "GET":
        return 200, workspace.my_match(store, scope, persona, now_dt), "GET /demo/sessions/{id}/my-match", sid
    if segs == ["gift-bought"] and method == "PUT":
        return 200, workspace.set_gift_bought(store, scope, persona, body, now_dt), "PUT /demo/sessions/{id}/gift-bought", sid
    if segs == ["dropout"] and method == "POST":
        return 200, workspace.dropout(store, scope, persona, body, now_dt), "POST /demo/sessions/{id}/dropout", sid
    if segs == ["archive"] and method == "POST":
        return 200, workspace.archive(store, scope, persona, body, now_dt), "POST /demo/sessions/{id}/archive", sid
    if segs == ["audit"] and method == "GET":
        return 200, workspace.audit_feed(store, scope, persona, query.get("limit"), now_dt), "GET /demo/sessions/{id}/audit", sid
    raise ApiError(404, "NOT_FOUND", "Route not found.")


def handle_event(
    event: dict,
    store,
    log_fn=None,
    now: datetime | None = None,
) -> dict:
    started = time.perf_counter()
    log = log_fn or emit_log
    now_dt = utc_now(now)
    route = "unknown"
    mode = "unknown"
    scope_id: str | None = None
    method = "?"
    try:
        path, method = _path_and_method(event)
        query = event.get("queryStringParameters") or {}
        if not isinstance(query, dict):
            query = {}
        body = _parse_body(event)

        if path.startswith("/v1"):
            mode = "real"
            status, payload, route, scope_id = _dispatch_real(
                store, event, method, path, body, query, now_dt
            )
        elif path.startswith("/demo"):
            mode = "demo"
            status, payload, route, scope_id = _dispatch_demo(
                store, event, method, path, body, query, now_dt
            )
        else:
            raise ApiError(404, "NOT_FOUND", "Route not found.")

        response = _response(status, payload)
        log(
            "request",
            {
                "route": route,
                "method": method,
                "status": status,
                "latencyMs": round((time.perf_counter() - started) * 1000, 2),
                "mode": mode,
                "scopeId": scope_id,
            },
        )
        return response
    except ApiError as exc:
        log(
            "request",
            {
                "route": route,
                "method": method,
                "status": exc.status,
                "errorCode": exc.code,
                "latencyMs": round((time.perf_counter() - started) * 1000, 2),
                "mode": mode,
                "scopeId": scope_id,
            },
        )
        return _response(exc.status, exc.to_response())
    except Exception as exc:  # noqa: BLE001
        log(
            "request",
            {
                "route": route,
                "method": method,
                "status": 500,
                "errorCode": "INTERNAL_ERROR",
                "errorType": type(exc).__name__,
                "latencyMs": round((time.perf_counter() - started) * 1000, 2),
                "mode": mode,
                "scopeId": scope_id,
            },
        )
        return _response(500, UNEXPECTED_ERROR)


def handler(event: dict, context: object = None) -> dict:
    table_name = os.environ.get("TABLE_NAME", "secret-santa-main")
    store = Store(table_name)
    return handle_event(event, store)
