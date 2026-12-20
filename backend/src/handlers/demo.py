from __future__ import annotations

import secrets
from datetime import datetime, timezone

from seed.demo_seed import build_demo_session_items, demo_personas

from .store import DEMO_TTL_SECONDS, Scope
from .util import iso_ts
from .workspace import build_exchange_view


def create_demo_session(store, now_dt: datetime) -> dict:
    session_id = secrets.token_hex(12)
    scope = Scope("demo", session_id)
    now_iso = iso_ts(now_dt)
    expires_epoch = int(now_dt.timestamp()) + DEMO_TTL_SECONDS
    items = build_demo_session_items(session_id, now_iso, expires_epoch)
    store.put_many_atomic(items)
    view = build_exchange_view(store, scope, "demo:host", now_dt)
    expires_at = datetime.fromtimestamp(expires_epoch, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    return {
        "sessionId": session_id,
        "expiresAt": expires_at,
        "personas": demo_personas(),
        "exchange": view,
    }
